"""Single forecast/observation interface for station AQI values."""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = Path(__file__).resolve().parent
STATION_TABLE = ROOT / "data" / "india" / "station_table.csv"
CLEAN_DIR = ROOT / "data" / "india" / "clean"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))


def _utc(value) -> pd.Timestamp:
    result = pd.Timestamp(value)
    if result.tzinfo is None:
        result = result.tz_localize("UTC")
    else:
        result = result.tz_convert("UTC")
    return result


@lru_cache(maxsize=64)
def _observed_before(as_of_iso: str, station_ids: tuple[int, ...]) -> dict[int, float]:
    """Read the most recent AQI before cutoff from only the requested station files."""
    as_of = pd.Timestamp(as_of_iso)
    result: dict[int, float] = {}
    for sid in station_ids:
        path = CLEAN_DIR / f"station_id={sid}" / "part-0.parquet"
        if not path.exists():
            continue
        try:
            frame = pd.read_parquet(path, columns=["timestamp", "aqi_pm25"])
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
            frame = frame.loc[(frame.timestamp < as_of) & frame.aqi_pm25.notna()]
            if not frame.empty:
                result[int(sid)] = float(frame.iloc[-1].aqi_pm25)
        except (OSError, ValueError, KeyError):
            continue
    return result


@lru_cache(maxsize=4096)
def _observed_station_before(as_of_iso: str, station_id: int) -> float | None:
    """Cache per-station reads so route target hours reuse the same parquet result."""
    path = CLEAN_DIR / f"station_id={station_id}" / "part-0.parquet"
    if not path.exists():
        return None
    try:
        frame = pd.read_parquet(path, columns=["timestamp", "aqi_pm25"])
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
        frame = frame.loc[(frame.timestamp < pd.Timestamp(as_of_iso)) & frame.aqi_pm25.notna()]
        return float(frame.iloc[-1].aqi_pm25) if not frame.empty else None
    except (OSError, ValueError, KeyError, IndexError):
        return None


_forecast_cache: dict[tuple[int, str], pd.DataFrame | str] = {}


def _forecast_for_station(station_id: int, as_of: pd.Timestamp):
    key = (station_id, as_of.isoformat())
    if key not in _forecast_cache:
        try:
            from predict_india import predict_next_24h
            _forecast_cache[key] = predict_next_24h(station_id, as_of)
        except Exception as exc:
            _forecast_cache[key] = f"Error: {type(exc).__name__}"
    return _forecast_cache[key]


@lru_cache(maxsize=4096)
def _forecast_hour_values(station_id: int, as_of_iso: str) -> dict[str, float]:
    """Index one station forecast once instead of parsing/searching it per route hour."""
    prediction = _forecast_for_station(station_id, pd.Timestamp(as_of_iso))
    if not isinstance(prediction, pd.DataFrame) or not {"timestamp", "aqi"}.issubset(prediction.columns):
        return {}
    timestamps = pd.to_datetime(prediction["timestamp"], utc=True, errors="coerce").dt.round("h")
    values = pd.to_numeric(prediction["aqi"], errors="coerce")
    indexed: dict[str, float] = {}
    for timestamp, value in zip(timestamps, values):
        if pd.notna(timestamp) and pd.notna(value) and np.isfinite(float(value)):
            indexed[timestamp.floor("h").isoformat()] = float(value)
    return indexed


def get_station_aqi(as_of, target_time, station_ids=None) -> dict[int, dict[str, float | str]]:
    """Return station AQI as ``{id: {aqi, source}}`` for one target time.

    Forecast values are used only for hourly target times strictly after
    ``as_of`` and no more than 24 hours later. If a station forecast is absent
    or invalid (or the target falls outside that window), its latest observed
    value before ``as_of`` is returned with source ``observed``.
    """
    cutoff, target = _utc(as_of), _utc(target_time)
    # Inputs are normally hour-aligned; normalize target to the expected hourly target.
    target = target.floor("h")
    if station_ids is None:
        station_ids = tuple(pd.read_csv(STATION_TABLE, usecols=["station_id"]).station_id.dropna().astype(int))
    else:
        station_ids = tuple(sorted({int(sid) for sid in station_ids}))
    cutoff_iso = cutoff.isoformat()
    in_forecast_window = cutoff < target <= cutoff + pd.Timedelta(hours=24)
    values: dict[int, dict[str, float | str]] = {}
    target_iso = target.isoformat()
    for station_id in station_ids:
        observed_value = _observed_station_before(cutoff_iso, station_id)
        if observed_value is None:
            continue
        if in_forecast_window:
            forecast_value = _forecast_hour_values(station_id, cutoff_iso).get(target_iso)
            if forecast_value is not None:
                values[station_id] = {"aqi": forecast_value, "source": "forecast"}
                continue
        values[station_id] = {"aqi": float(observed_value), "source": "observed"}
    return values
