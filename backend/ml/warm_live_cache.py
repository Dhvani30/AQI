"""Warm the local hourly cache from real OpenAQ hourly observations.

Run from the backend directory, for example:
python -m ml.warm_live_cache --cities "Mumbai:19.076,72.8777;Delhi:28.6139,77.2090" --max-stations-per-city 3 --hours 96
"""
from __future__ import annotations

import argparse
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from services import station_cache
from services.openaq_cache_refresh import (  # noqa: E402
    OPENAQ,
    PARAMETER_ALIASES,
    RefreshFailure,
    _aqi_function,
    _sensor_parameter,
    _utc_from_item,
)

STATION_TABLE = ROOT / "data" / "india" / "station_table.csv"
ENV_PATH = BACKEND / ".env"


class StopForRateLimit(RuntimeError):
    pass


def parse_cities(raw: str) -> list[tuple[str, float, float]]:
    cities = []
    for part in raw.split(";"):
        if not part.strip():
            continue
        try:
            name, coordinates = part.split(":", 1)
            latitude, longitude = coordinates.split(",", 1)
            lat, lon = float(latitude), float(longitude)
        except (ValueError, TypeError):
            raise argparse.ArgumentTypeError(f"Invalid city entry: {part!r}") from None
        if not name.strip() or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise argparse.ArgumentTypeError(f"Invalid city entry: {part!r}")
        cities.append((name.strip(), lat, lon))
    if not cities:
        raise argparse.ArgumentTypeError("Provide at least one city")
    return cities


def _api_key() -> str:
    env = dotenv_values(ENV_PATH)
    key = env.get("OPENAQ_API_KEY") or os.environ.get("OPENAQ_API_KEY")
    if not key:
        raise RuntimeError("OPENAQ_API_KEY is not configured")
    return str(key)


def _request_json(client: httpx.Client, path: str, params: dict) -> dict:
    for attempt in range(3):
        try:
            station_cache.reserve_api_request(max_wait_seconds=60)
        except station_cache.RateLimitReached as exc:
            raise StopForRateLimit(str(exc)) from None
        try:
            response = client.get(f"{OPENAQ}{path}", params=params, timeout=10.0)
        except httpx.HTTPError as exc:
            raise RefreshFailure("api_error", f"OpenAQ request failed ({type(exc).__name__})") from None
        if response.status_code == 429 or 500 <= response.status_code <= 599:
            if attempt < 2:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(4.0, max(0.25, float(retry_after))) if retry_after else 2**attempt
                except ValueError:
                    delay = 2**attempt
                time.sleep(delay)
                continue
            raise RefreshFailure("rate_limited" if response.status_code == 429 else "api_error",
                                 f"OpenAQ returned HTTP {response.status_code}")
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


def _name_from_latest(item: dict) -> str | None:
    parameter = item.get("parameter") or {}
    name = str(parameter.get("name", "")).strip().casefold().replace("_", "")
    return PARAMETER_ALIASES.get(name)


def _latest_timestamp(item: dict) -> pd.Timestamp | None:
    # The location latest resource can use either the measurement datetime or
    # the hourly period structure used by the hours resource.
    return _utc_from_item(item)


def _probe_newest_pm25(client: httpx.Client, station_id: int) -> pd.Timestamp | None:
    payload = _request_json(client, f"/locations/{station_id}/latest", {"limit": 1000, "page": 1})
    newest = None
    for item in payload.get("results", []):
        if _name_from_latest(item) != "pm25":
            continue
        timestamp = _latest_timestamp(item)
        value = item.get("value")
        if timestamp is None:
            continue
        try:
            valid = math.isfinite(float(value))
        except (TypeError, ValueError):
            valid = False
        if valid and (newest is None or timestamp > newest):
            newest = timestamp
    return newest


def _bounded_add(store: dict, hour: pd.Timestamp, parameter: str, value: float) -> None:
    row = store.setdefault(hour, {"pm25_sum": 0.0, "pm25_n": 0,
                                  "temperature_sum": 0.0, "temperature_n": 0,
                                  "humidity_sum": 0.0, "humidity_n": 0})
    row[f"{parameter}_sum"] += value
    row[f"{parameter}_n"] += 1
    while len(store) > 96:
        del store[min(store)]


def _fetch_sensor_hours(client: httpx.Client, sensor_id: int, parameter: str,
                        start: pd.Timestamp, end: pd.Timestamp, rows: dict) -> None:
    page = 1
    while True:
        payload = _request_json(client, f"/sensors/{sensor_id}/hours", {
            "datetime_from": start.isoformat(), "datetime_to": end.isoformat(),
            "limit": 96, "page": page,
        })
        results = payload.get("results") or []
        for item in results:
            timestamp = _utc_from_item(item)
            try:
                value = float(item.get("value"))
            except (TypeError, ValueError):
                continue
            if timestamp is not None and start <= timestamp <= end and math.isfinite(value):
                _bounded_add(rows, timestamp, parameter, value)
        meta = payload.get("meta") or {}
        found = meta.get("found")
        try:
            found = int(found)
        except (TypeError, ValueError):
            found = None
        if not results or len(results) < 96 or (found is not None and page * 96 >= found):
            break
        page += 1


def _records(rows: dict) -> list[dict]:
    to_aqi = _aqi_function()
    records = []
    for hour in sorted(rows):
        source = rows[hour]
        values = {}
        for parameter in ("pm25", "temperature", "humidity"):
            count = source[f"{parameter}_n"]
            values[parameter] = source[f"{parameter}_sum"] / count if count else None
        # Keep the output strictly to actual PM2.5 observation hours. Missing
        # weather readings stay NULL; no hours or values are synthesized.
        if values["pm25"] is None:
            continue
        try:
            aqi = to_aqi(float(values["pm25"]))
            values["aqi_pm25"] = float(aqi) if aqi is not None and math.isfinite(float(aqi)) else None
        except (TypeError, ValueError, OverflowError):
            values["aqi_pm25"] = None
        values["hour_utc"] = hour
        records.append(values)
    return records


def _refresh_one(station: dict, hours: int) -> dict:
    station_id = int(station["station_id"])
    station_cache.begin_refresh(station_id)
    now = pd.Timestamp.now(tz="UTC").floor("h")
    try:
        headers = {"X-API-Key": _api_key()}
        with httpx.Client(headers=headers, timeout=10.0) as client:
            # This is the one paced freshness probe; it checks the latest real
            # PM2.5 observation before requesting historical hourly pages.
            newest_probe = _probe_newest_pm25(client, station_id)
            if newest_probe is None:
                station_cache.finish_refresh(station_id, "failed", "no latest PM2.5 measurement")
                return {**station, "newest_hour": None, "lag_h": None,
                        "complete24": 0, "status": "failed: no latest PM2.5 measurement"}
            lag_h = max(0.0, (now - newest_probe).total_seconds() / 3600)
            if lag_h > 48:
                station_cache.finish_refresh(station_id, "skipped", "live lag >48h",
                                             newest_probe.isoformat(), 0)
                return {**station, "newest_hour": newest_probe.isoformat(),
                        "lag_h": lag_h, "complete24": 0, "status": "skipped"}

            sensors_payload = _request_json(client, f"/locations/{station_id}/sensors",
                                            {"limit": 1000, "page": 1})
            sensors: dict[str, list[int]] = {"pm25": [], "temperature": [], "humidity": []}
            for sensor in sensors_payload.get("results", []):
                parameter = _sensor_parameter(sensor)
                if parameter in sensors and sensor.get("id") is not None:
                    sensors[parameter].append(int(sensor["id"]))
            if not sensors["pm25"]:
                station_cache.finish_refresh(station_id, "failed", "no PM2.5 sensor is registered")
                return {**station, "newest_hour": newest_probe.isoformat(),
                        "lag_h": lag_h, "complete24": 0, "status": "failed: no PM2.5 sensor"}

            start = now - pd.Timedelta(hours=hours - 1)
            hourly_rows: dict[pd.Timestamp, dict] = {}
            for parameter, sensor_ids in sensors.items():
                for sensor_id in sensor_ids:
                    _fetch_sensor_hours(client, sensor_id, parameter, start, now, hourly_rows)
            records = _records(hourly_rows)
            station_cache.upsert_hours(station_id, records, datetime.now(timezone.utc))
            window = station_cache.get_latest_complete_window(station_id, now, lookback_hours=72)
            newest = window.get("newest_hour")
            newest_text = None if newest is None else pd.Timestamp(newest).isoformat()
            complete24 = int(window.get("complete_hours_24", 0))
            station_cache.finish_refresh(station_id, "ok", None, newest_text, complete24)
            final_lag = None if newest is None else max(0.0, (now - pd.Timestamp(newest)).total_seconds() / 3600)
            return {**station, "newest_hour": newest_text, "lag_h": final_lag,
                    "complete24": complete24, "status": "ok"}
    except StopForRateLimit as exc:
        station_cache.finish_refresh(station_id, "skipped", str(exc))
        raise
    except RefreshFailure as exc:
        station_cache.finish_refresh(station_id, "failed", f"{exc.code}: {exc}")
        return {**station, "newest_hour": None, "lag_h": None,
                "complete24": 0, "status": f"failed: {exc.code}"}
    except Exception as exc:
        station_cache.finish_refresh(station_id, "failed", f"refresh_error: {type(exc).__name__}")
        return {**station, "newest_hour": None, "lag_h": None,
                "complete24": 0, "status": f"failed: {type(exc).__name__}"}


def nearest_stations(cities: list[tuple[str, float, float]], limit: int) -> list[dict]:
    from services.openaq_cache_refresh import _distance_km

    table = pd.read_csv(STATION_TABLE)
    for column in ("station_id", "latitude", "longitude"):
        table[column] = pd.to_numeric(table[column], errors="coerce")
    table = table.dropna(subset=["station_id", "latitude", "longitude"]).copy()
    selected = []
    for city, lat, lon in cities:
        distances = _distance_km(lat, lon, table["latitude"].to_numpy(), table["longitude"].to_numpy())
        candidates = table.assign(distance_km=distances).query("distance_km <= 50").nsmallest(limit, "distance_km")
        for row in candidates.itertuples(index=False):
            selected.append({"city": city, "station_id": int(row.station_id),
                             "name": str(getattr(row, "station_name", row.station_id)),
                             "distance_km": float(row.distance_km)})
    # A station shared by overlapping city radii is refreshed only once; retain
    # its closest city assignment for a stable summary line.
    unique = {}
    for row in selected:
        sid = row["station_id"]
        if sid not in unique or row["distance_km"] < unique[sid]["distance_km"]:
            unique[sid] = row
    return sorted(unique.values(), key=lambda item: (item["city"], item["distance_km"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cities", required=True, type=parse_cities, help="Name:latitude,longitude;...")
    parser.add_argument("--max-stations-per-city", type=int, default=3)
    parser.add_argument("--hours", type=int, default=96, help="Lookback hours, maximum 96")
    args = parser.parse_args(argv)
    if args.max_stations_per_city < 1:
        parser.error("--max-stations-per-city must be at least 1")
    if not 1 <= args.hours <= 96:
        parser.error("--hours must be between 1 and 96 to bound memory")

    stations = nearest_stations(args.cities, args.max_stations_per_city)
    if not stations:
        print("No stations found within 50 km of the requested cities.")
        return 0
    print(f"Selected {len(stations)} unique stations; refreshing sequentially.", flush=True)
    for index, station in enumerate(stations, start=1):
        try:
            result = _refresh_one(station, args.hours)
        except StopForRateLimit as exc:
            print(f"{station['station_id']} {station['name']} {station['distance_km']:.1f} "
                  f"newest_hour=— lag_h=— complete24=0 status=stopped: {exc}", flush=True)
            print(f"Stopped cleanly at station {index}/{len(stations)} due to the shared OpenAQ request limit.", flush=True)
            return 0
        lag = "—" if result.get("lag_h") is None else f"{result['lag_h']:.1f}"
        newest = result.get("newest_hour") or "—"
        print(f"{station['station_id']} {station['name']} {station['distance_km']:.1f}km "
              f"newest_hour={newest} lag_h={lag} complete24={result.get('complete24', 0)} "
              f"status={result['status']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
