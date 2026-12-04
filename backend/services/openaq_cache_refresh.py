"""OpenAQ hourly refresh shared by the CLI and live forecast requests."""
from __future__ import annotations

import importlib.util
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from dotenv import dotenv_values

from services import station_cache

ROOT = Path(__file__).resolve().parents[2]
STATION_TABLE = ROOT / "data" / "india" / "station_table.csv"
ENV_PATH = ROOT / "backend" / ".env"
OPENAQ = "https://api.openaq.org/v3"
FIXED_PLACES = [
    ("Mumbai", 19.076, 72.878), ("Delhi", 28.61, 77.21),
    ("Chennai", 13.08, 80.27), ("Bengaluru", 12.97, 77.59),
    ("Kolkata", 22.57, 88.36), ("Hyderabad", 17.39, 78.48),
    ("Pune", 18.52, 73.86),
]
PARAMETER_ALIASES = {
    "pm2.5": "pm25", "pm25": "pm25", "pm_2_5": "pm25",
    "temperature": "temperature", "relativehumidity": "humidity",
    "relative humidity": "humidity", "humidity": "humidity",
}
_aqi_fn = None
_aqi_lock = threading.Lock()
_stop_refresh = threading.Event()


class RefreshFailure(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _api_key() -> str:
    env = dotenv_values(ENV_PATH)
    key = env.get("OPENAQ_API_KEY") or os.environ.get("OPENAQ_API_KEY")
    if not key:
        raise RefreshFailure("api_error", "OpenAQ API key is not configured")
    return str(key)


def _aqi_function():
    global _aqi_fn
    if _aqi_fn is None:
        with _aqi_lock:
            if _aqi_fn is None:
                path = ROOT / "ml" / "01_add_aqi_pm25.py"
                spec = importlib.util.spec_from_file_location("india_cache_aqi", path)
                module = importlib.util.module_from_spec(spec)
                if spec is None or spec.loader is None:
                    raise RuntimeError("AQI conversion module is unavailable")
                spec.loader.exec_module(module)
                _aqi_fn = module.pm25_to_aqi
    return _aqi_fn


def _request_json(client: httpx.Client, path: str, params: dict | None,
                  deadline: float | None = None) -> dict:
    for attempt in range(3):
        if _stop_refresh.is_set():
            raise RefreshFailure("rate_limited", "Refresh stopped after the OpenAQ request cap was reached")
        remaining = None if deadline is None else deadline - time.monotonic()
        if remaining is not None and remaining <= 0:
            raise RefreshFailure("api_timeout", "On-demand refresh budget expired")
        try:
            station_cache.reserve_api_request(remaining)
        except station_cache.RateLimitReached as exc:
            _stop_refresh.set()
            raise RefreshFailure("rate_limited", str(exc)) from None
        timeout = 10.0 if remaining is None else min(10.0, max(0.1, remaining))
        try:
            response = client.get(f"{OPENAQ}{path}", params=params, timeout=timeout)
        except httpx.TimeoutException:
            raise RefreshFailure("api_timeout", "OpenAQ request timed out") from None
        except httpx.HTTPError:
            raise RefreshFailure("api_error", "OpenAQ request failed") from None
        if response.status_code == 429 or 500 <= response.status_code <= 599:
            if attempt < 2:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(4.0, max(0.25, float(retry_after))) if retry_after else (1.0 * (2 ** attempt))
                except ValueError:
                    delay = 1.0 * (2 ** attempt)
                if deadline is not None and time.monotonic() + delay >= deadline:
                    raise RefreshFailure("api_timeout", "Retry would exceed on-demand refresh budget")
                time.sleep(delay)
                continue
            code = "rate_limited" if response.status_code == 429 else "api_error"
            if code == "rate_limited":
                _stop_refresh.set()
            raise RefreshFailure(code, f"OpenAQ returned HTTP {response.status_code}")
        if response.status_code >= 400:
            raise RefreshFailure("api_error", f"OpenAQ returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            raise RefreshFailure("api_error", "OpenAQ returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise RefreshFailure("api_error", "OpenAQ returned an invalid response")
        return payload
    raise RefreshFailure("api_error", "OpenAQ retry limit reached")


def _utc_from_item(item: dict) -> pd.Timestamp | None:
    period = item.get("period") or {}
    dt_from = period.get("datetimeFrom") or period.get("datetime_from") or {}
    value = dt_from.get("utc") if isinstance(dt_from, dict) else dt_from
    if value is None:
        value = item.get("datetime") or item.get("date")
        if isinstance(value, dict):
            value = value.get("utc") or value.get("local")
    if value is None:
        return None
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    else:
        timestamp = timestamp.tz_convert("UTC")
    return timestamp.floor("h")


def _sensor_parameter(sensor: dict) -> str | None:
    parameter = sensor.get("parameter") or {}
    name = str(parameter.get("name", "")).strip().casefold().replace("_", "")
    return PARAMETER_ALIASES.get(name)


def _collect_station(station_id: int, deadline: float | None = None) -> list[dict]:
    key = _api_key()
    headers = {"X-API-Key": key}
    end = pd.Timestamp.now(tz="UTC").floor("h")
    start = end - pd.Timedelta(hours=47)
    with httpx.Client(headers=headers, timeout=10.0) as client:
        sensor_payload = _request_json(client, f"/locations/{int(station_id)}/sensors",
                                       {"limit": 1000, "page": 1}, deadline)
        sensors: dict[str, list[int]] = {"pm25": [], "temperature": [], "humidity": []}
        for sensor in sensor_payload.get("results", []):
            name = _sensor_parameter(sensor)
            if name and sensor.get("id") is not None:
                sensors[name].append(int(sensor["id"]))
        if not sensors["pm25"]:
            raise RefreshFailure("gaps", "No PM2.5 sensor is registered for this station")

        aggregate: dict[tuple[pd.Timestamp, str], list[float]] = {}
        for parameter, sensor_ids in sensors.items():
            for sensor_id in sensor_ids:
                if deadline is not None and time.monotonic() >= deadline:
                    raise RefreshFailure("api_timeout", "On-demand refresh budget expired")
                payload = _request_json(client, f"/sensors/{sensor_id}/hours", {
                    "datetime_from": start.isoformat(), "datetime_to": end.isoformat(),
                    "limit": 1000, "page": 1,
                }, deadline)
                for item in payload.get("results", []):
                    timestamp = _utc_from_item(item)
                    try:
                        value = float(item.get("value"))
                    except (TypeError, ValueError):
                        continue
                    if timestamp is None or not np.isfinite(value) or not (start <= timestamp <= end):
                        continue
                    slot = aggregate.setdefault((timestamp, parameter), [0.0, 0.0])
                    slot[0] += value
                    slot[1] += 1

    timestamps = sorted({hour for hour, _ in aggregate})
    records = []
    to_aqi = _aqi_function()
    for hour in timestamps:
        row = {"hour_utc": hour, "pm25": None, "temperature": None, "humidity": None, "aqi_pm25": None}
        for parameter in sensors:
            item = aggregate.get((hour, parameter))
            if item:
                row[parameter] = item[0] / item[1]
        if row["pm25"] is not None:
            try:
                converted = to_aqi(float(row["pm25"]))
                row["aqi_pm25"] = None if converted is None or not np.isfinite(float(converted)) else float(converted)
            except (TypeError, ValueError, OverflowError):
                row["aqi_pm25"] = None
        records.append(row)
    if not any(record["pm25"] is not None for record in records):
        raise RefreshFailure("gaps", "OpenAQ returned no recent PM2.5 hourly observations")
    return records


def refresh_station(station_id: int, deadline: float | None = None) -> dict:
    station_id = int(station_id)
    station_cache.begin_refresh(station_id)
    try:
        records = _collect_station(station_id, deadline)
        fetched_at = datetime.now(timezone.utc)
        station_cache.upsert_hours(station_id, records, fetched_at)
        window = station_cache.get_station_window(station_id)
        newest = window["newest_hour"]
        newest_text = None if newest is None else newest.isoformat()
        station_cache.finish_refresh(station_id, "ok", None, newest_text, window["complete_hours_24"])
        return {"station_id": station_id, "status": "ok", "rows_upserted": len(records),
                "newest_hour": newest_text, "complete_hours_24": window["complete_hours_24"],
                "fresh_complete": bool(window["is_complete"] and newest is not None and
                    pd.Timestamp.now(tz="UTC").floor("h") - newest <= pd.Timedelta(hours=3))}
    except RefreshFailure as exc:
        station_cache.finish_refresh(station_id, "failed", f"{exc.code}: {exc}")
        return {"station_id": station_id, "status": "failed", "reason_code": exc.code, "reason": str(exc)}
    except Exception as exc:
        station_cache.finish_refresh(station_id, "failed", f"refresh_error: {type(exc).__name__}")
        return {"station_id": station_id, "status": "failed", "reason_code": "refresh_error",
                "reason": type(exc).__name__}


def _distance_km(lat: float, lon: float, station_lats: np.ndarray, station_lons: np.ndarray) -> np.ndarray:
    from spatial import haversine_km
    return np.asarray(haversine_km(lat, lon, station_lats, station_lons), dtype=float)


def active_station_rows(limit: int = 80) -> list[dict]:
    stations = pd.read_csv(STATION_TABLE)
    stations["station_id"] = pd.to_numeric(stations["station_id"], errors="coerce")
    stations["latitude"] = pd.to_numeric(stations["latitude"], errors="coerce")
    stations["longitude"] = pd.to_numeric(stations["longitude"], errors="coerce")
    stations = stations.dropna(subset=["station_id", "latitude", "longitude"]).copy()
    stations["station_id"] = stations["station_id"].astype(int)
    chosen: dict[int, dict] = {}
    for name, lat, lon in FIXED_PLACES:
        distance = _distance_km(lat, lon, stations["latitude"].to_numpy(), stations["longitude"].to_numpy())
        order = np.argsort(distance, kind="stable")[:10]
        for index in order:
            row = stations.iloc[int(index)]
            chosen.setdefault(int(row.station_id), {"station_id": int(row.station_id), "name": str(row.station_name), "places": []})["places"].append(name)
    for place in station_cache.get_recent_places(limit=100):
        distance = _distance_km(float(place["latitude"]), float(place["longitude"]),
                                stations["latitude"].to_numpy(), stations["longitude"].to_numpy())
        for index in np.argsort(distance, kind="stable")[:10]:
            row = stations.iloc[int(index)]
            if int(row.station_id) not in chosen and len(chosen) >= min(80, limit):
                continue
            chosen.setdefault(int(row.station_id), {"station_id": int(row.station_id), "name": str(row.station_name), "places": []})["places"].append(str(place["name"]))
    return list(chosen.values())[:min(80, int(limit))]


def refresh_active_stations(max_workers: int = 4, progress_callback=None) -> dict:
    _stop_refresh.clear()
    rows = active_station_rows(80)
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(refresh_station, row["station_id"]): row for row in rows}
        try:
            for future in as_completed(futures):
                result = future.result()
                result["name"] = futures[future]["name"]
                result["places"] = sorted(set(futures[future]["places"]))
                results.append(result)
                if progress_callback is not None:
                    progress_callback(len(results), len(rows), result)
        except station_cache.RateLimitReached:
            # A rate-limit stop is recorded by the individual request result.
            pass
    return {
        "active_stations": len(rows),
        "stations_refreshed": sum(item["status"] == "ok" for item in results),
        "stations_with_fresh_complete_24h": sum(bool(item.get("fresh_complete")) for item in results),
        "failed": [item for item in results if item["status"] != "ok"],
        "stations": sorted(results, key=lambda item: item["station_id"]),
    }


def refresh_station_on_demand(station_id: int, deadline: float) -> dict:
    _stop_refresh.clear()
    return refresh_station(station_id, deadline=deadline)


def main(argv: list[str] | None = None) -> int:
    """Run the bounded city-based cache warmer CLI.

    The `python -m ml.warm_live_cache` entry point delegates here so the
    refresher remains available as the canonical service module too.
    """
    from ml.warm_live_cache import main as warm_cache_main
    return warm_cache_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
