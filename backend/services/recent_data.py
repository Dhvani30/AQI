"""Archive/live hourly observation provider for India forecast windows."""
from __future__ import annotations

import importlib.util
import os
import threading
import time
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "data" / "india" / "clean"
ENV_PATH = ROOT / "backend" / ".env"
OPENAQ = "https://api.openaq.org/v3"
POLLUTANTS = ("pm25", "pm10", "no2", "o3", "co")
TRANSIENT = {408, 425, 429, 500, 502, 503, 504}
_cache: dict[tuple[str, int, str], tuple[float, dict]] = {}
_cache_lock = threading.Lock()
_sensor_cache: dict[int, tuple[float, dict[str, list[int]]]] = {}
_sensor_lock = threading.Lock()


@lru_cache(maxsize=1)
def _aqi_function():
    path = ROOT / "ml" / "01_add_aqi_pm25.py"
    spec = importlib.util.spec_from_file_location("india_epa_aqi_backend", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module.pm25_to_aqi


def _utc(value) -> pd.Timestamp:
    result = pd.Timestamp(value)
    return result.tz_localize("UTC") if result.tzinfo is None else result.tz_convert("UTC")


def _as_result(frame: pd.DataFrame, station_id: int, mode: str, reason: str | None = None) -> dict:
    if reason:
        return {"status": "insufficient_data", "reason": reason, "station_id": station_id,
                "mode": mode, "window": None, "latest_observed": None}
    return {"status": "ok", "reason": None, "station_id": station_id, "mode": mode,
            "window": frame, "latest_observed": frame.iloc[-1].to_dict()}


def _validate_window(frame: pd.DataFrame, station_id: int, as_of: pd.Timestamp, mode: str) -> dict:
    end = as_of.floor("h")
    valid_observations = frame.loc[frame["pm25"].notna(), "timestamp"] if "pm25" in frame else pd.Series(dtype="datetime64[ns, UTC]")
    if len(valid_observations):
        newest_observation = pd.Timestamp(valid_observations.max())
        age = end - newest_observation
        if age > pd.Timedelta(hours=6):
            return _as_result(frame, station_id, mode,
                              f"Newest observation is {age.total_seconds()/3600:.1f} hours old; maximum allowed is 6 hours.")
    grid = pd.date_range(end=end, periods=24, freq="h", tz="UTC")
    window = frame.drop_duplicates("timestamp", keep="last").set_index("timestamp").sort_index().reindex(grid)
    window.index.name = "timestamp"
    if len(window) != 24 or window.index.has_duplicates:
        return _as_result(frame, station_id, mode, "Expected 24 hourly observations, but the input window is incomplete.")
    if window["pm25"].isna().any():
        missing = window.index[window["pm25"].isna()]
        preview = ", ".join(ts.isoformat() for ts in missing[:4])
        return _as_result(frame, station_id, mode, f"PM2.5 has missing hourly values in the last 24 hours: {preview}.")
    window = window.reset_index()
    window["aqi_pm25"] = pd.to_numeric(window["pm25"], errors="coerce").map(_aqi_function()).astype("float32")
    if window["aqi_pm25"].isna().any():
        return _as_result(frame, station_id, mode, "PM2.5 values could not be converted to AQI for the full window.")
    return _as_result(window, station_id, mode)


def _archive_window(station_id: int, as_of: pd.Timestamp) -> dict:
    path = ARCHIVE / f"station_id={station_id}" / "part-0.parquet"
    if not path.exists():
        return _as_result(pd.DataFrame(), station_id, "archive", "No archive data exists for this station.")
    import pyarrow.parquet as pq
    available = set(pq.ParquetFile(path).schema_arrow.names)
    wanted = [c for c in ("timestamp", *POLLUTANTS, "temperature", "humidity") if c in available]
    frame = pd.read_parquet(path, columns=wanted)
    if "timestamp" not in frame:
        return _as_result(frame, station_id, "archive", "Archive station file has no timestamp column.")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce").dt.floor("h")
    frame = frame.loc[frame["timestamp"] <= as_of.floor("h")].dropna(subset=["timestamp"]).sort_values("timestamp")
    if "pm25" not in frame:
        return _as_result(frame, station_id, "archive", "Archive station file has no PM2.5 measurements.")
    for column in (*POLLUTANTS, "temperature", "humidity"):
        if column not in frame:
            frame[column] = np.nan
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return _validate_window(frame, station_id, as_of, "archive")


def _api_key() -> str:
    values = dotenv_values(ENV_PATH)
    key = values.get("OPENAQ_API_KEY") or os.environ.get("OPENAQ_API_KEY")
    if not key:
        raise RuntimeError("OpenAQ API key is not configured")
    return str(key)


def _request(client: httpx.Client, path: str, params: dict | None = None) -> dict:
    for attempt in range(5):
        try:
            response = client.get(f"{OPENAQ}{path}", params=params)
            if response.status_code in TRANSIENT and attempt < 4:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(30.0, max(0.5, float(retry_after))) if retry_after else 2.0 ** attempt
                except ValueError:
                    delay = 2.0 ** attempt
                time.sleep(delay)
                continue
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise RuntimeError("OpenAQ returned an invalid response")
            return payload
        except httpx.HTTPError:
            if attempt >= 4:
                raise
            time.sleep(min(16.0, 2.0 ** attempt))
    raise RuntimeError("OpenAQ retry limit reached")


def _sensors_for_location(client: httpx.Client, location_id: int) -> dict[str, list[int]]:
    now = time.monotonic()
    with _sensor_lock:
        cached = _sensor_cache.get(location_id)
        if cached and now - cached[0] < 30 * 60:
            return cached[1]
    payload = _request(client, f"/locations/{location_id}/sensors", {"limit": 1000, "page": 1})
    mapping = {"pm25": [], "temperature": [], "humidity": []}
    aliases = {"pm2.5": "pm25", "pm25": "pm25", "temperature": "temperature",
               "relativehumidity": "humidity", "relative humidity": "humidity", "humidity": "humidity"}
    for item in payload.get("results", []):
        parameter = item.get("parameter") or {}
        name = str(parameter.get("name", "")).strip().casefold().replace("_", "")
        key = aliases.get(name)
        sensor_id = item.get("id")
        if key and sensor_id is not None:
            mapping[key].append(int(sensor_id))
    with _sensor_lock:
        _sensor_cache[location_id] = (now, mapping)
    return mapping


def _sensor_hours(client: httpx.Client, sensor_id: int, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    payload = _request(client, f"/sensors/{sensor_id}/hours", {
        "datetime_from": start.isoformat(), "datetime_to": end.isoformat(), "limit": 1000, "page": 1,
    })
    return payload.get("results", [])


def _record_hour(item: dict):
    period = item.get("period") or {}
    dt_from = period.get("datetimeFrom") or period.get("datetime_from") or {}
    timestamp = dt_from.get("utc") if isinstance(dt_from, dict) else dt_from
    if timestamp is None:
        timestamp = item.get("datetime") or item.get("date")
        if isinstance(timestamp, dict):
            timestamp = timestamp.get("utc") or timestamp.get("local")
    if timestamp is None:
        return None
    return _utc(timestamp).floor("h")


def _live_window(station_id: int, as_of: pd.Timestamp) -> dict:
    try:
        api_key = _api_key()
        headers = {"X-API-Key": api_key}
        end = as_of.floor("h")
        start = end - pd.Timedelta(hours=35)
        sums: dict[tuple[pd.Timestamp, str], list[float]] = {}
        with httpx.Client(headers=headers, timeout=httpx.Timeout(15.0)) as client:
            sensor_map = _sensors_for_location(client, station_id)
            for parameter, sensor_ids in sensor_map.items():
                for sensor_id in sensor_ids:
                    for item in _sensor_hours(client, sensor_id, start, end):
                        timestamp = _record_hour(item)
                        try:
                            value = float(item.get("value"))
                        except (TypeError, ValueError):
                            continue
                        if timestamp is None or not np.isfinite(value) or not (start <= timestamp <= end):
                            continue
                        aggregate = sums.setdefault((timestamp, parameter), [0.0, 0.0])
                        aggregate[0] += value
                        aggregate[1] += 1
        records = []
        timestamps = sorted({t for t, _ in sums})
        for timestamp in timestamps:
            row = {"timestamp": timestamp, **{col: np.nan for col in (*POLLUTANTS, "temperature", "humidity")}}
            for (time_key, parameter), (total, count) in sums.items():
                if time_key == timestamp:
                    row[parameter] = total / count
            records.append(row)
        frame = pd.DataFrame(records)
        if frame.empty:
            return _as_result(frame, station_id, "live", "OpenAQ returned no recent hourly measurements.")
        return _validate_window(frame, station_id, as_of, "live")
    except (httpx.HTTPError, RuntimeError, KeyError, TypeError, ValueError) as exc:
        # Deliberately omit URL/header/exception text; it may contain sensitive request details.
        return _as_result(pd.DataFrame(), station_id, "live", f"Live observations are unavailable ({type(exc).__name__}).")


def get_recent_window(station_id: int, as_of, mode: str = "archive") -> dict:
    """Return exact 24-hour observations, without filling or interpolation.

    The station cache is valid for 30 minutes per source, station, and as-of.
    ``mode`` must be ``archive`` (clean parquet) or ``live`` (OpenAQ v3).
    """
    if mode not in {"archive", "live"}:
        raise ValueError("mode must be 'archive' or 'live'")
    cutoff = _utc(as_of)
    cache_key = (mode, int(station_id), cutoff.floor("h").isoformat())
    now = time.monotonic()
    with _cache_lock:
        cached = _cache.get(cache_key)
        if cached and now - cached[0] < 30 * 60:
            return cached[1]
    result = _archive_window(int(station_id), cutoff) if mode == "archive" else _live_window(int(station_id), cutoff)
    with _cache_lock:
        _cache[cache_key] = (now, result)
    return result

