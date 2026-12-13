import asyncio
from contextlib import closing
import logging
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

from services.storage_paths import LIVE_CACHE_DIR

TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY")
TOMTOM_FLOW_URL = "https://api.tomtom.com/traffic/services/4/flowSegmentData/relative0/10/json"
CACHE_SECONDS = 300
HISTORY_DAYS = 90
HISTORY_DB_PATH = LIVE_CACHE_DIR / "traffic.sqlite"
_cache: dict[str, tuple[float, dict]] = {}
_inflight: dict[str, asyncio.Task] = {}
_history_lock = threading.Lock()
_logger = logging.getLogger(__name__)


def _label(index: float) -> str:
    if index < 15:
        return "Light"
    if index <= 35:
        return "Moderate"
    return "Heavy"


def _points(lat: float, lon: float) -> list[tuple[float, float]]:
    offset = 0.003
    return [
        (lat, lon),
        (lat + offset, lon),
        (lat - offset, lon),
        (lat, lon + offset),
        (lat, lon - offset),
        (lat + offset, lon + offset),
        (lat - offset, lon - offset),
    ]


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat_delta = math.radians(lat2 - lat1)
    lon_delta = math.radians(lon2 - lon1)
    value = (
        math.sin(lat_delta / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(lon_delta / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(value))


def _save_observation(lat: float, lon: float, index: float, observed_at: datetime) -> None:
    cutoff = (observed_at - timedelta(days=HISTORY_DAYS)).isoformat()
    with _history_lock:
        HISTORY_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(HISTORY_DB_PATH)) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tomtom_traffic_observations (
                    observed_at TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    traffic_index REAL NOT NULL
                )
                """
            )
            connection.execute(
                "INSERT INTO tomtom_traffic_observations VALUES (?, ?, ?, ?)",
                (observed_at.isoformat(), lat, lon, index),
            )
            connection.execute(
                "DELETE FROM tomtom_traffic_observations WHERE observed_at < ?",
                (cutoff,),
            )


def _historical_estimate(lat: float, lon: float, now: datetime) -> dict | None:
    cutoff = (now - timedelta(days=HISTORY_DAYS)).isoformat()
    with _history_lock:
        if not HISTORY_DB_PATH.exists():
            return None
        try:
            with closing(sqlite3.connect(HISTORY_DB_PATH)) as connection:
                rows = connection.execute(
                    """
                    SELECT observed_at, latitude, longitude, traffic_index
                    FROM tomtom_traffic_observations
                    WHERE observed_at >= ?
                    """,
                    (cutoff,),
                ).fetchall()
        except (sqlite3.Error, OSError):
            _logger.warning("Could not read saved TomTom traffic history", exc_info=True)
            return None

    target_local = now + timedelta(minutes=lon * 4)
    target_weekend = target_local.weekday() >= 5
    weighted_total = 0.0
    weight_total = 0.0
    sample_dates = set()
    sample_count = 0

    for observed_at, sample_lat, sample_lon, traffic_index in rows:
        try:
            timestamp = datetime.fromisoformat(observed_at)
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            timestamp = timestamp.astimezone(timezone.utc)
            sample_local = timestamp + timedelta(minutes=sample_lon * 4)
            if (sample_local.weekday() >= 5) != target_weekend:
                continue
            distance = _distance_km(lat, lon, sample_lat, sample_lon)
            hour_delta = abs(sample_local.hour + sample_local.minute / 60 - (target_local.hour + target_local.minute / 60))
            hour_delta = min(hour_delta, 24 - hour_delta)
            if distance > 15 or hour_delta > 6:
                continue
            age_days = max(0.0, (now - timestamp).total_seconds() / 86400)
            weight = math.exp(-distance / 4) * math.exp(-hour_delta / 3) * math.exp(-age_days / 45)
            weighted_total += float(traffic_index) * weight
            weight_total += weight
            sample_dates.add(sample_local.date())
            sample_count += 1
        except (TypeError, ValueError, OverflowError):
            _logger.debug("Skipping invalid saved TomTom traffic observation")

    if not weight_total:
        return None

    index = weighted_total / weight_total
    confidence = "high" if sample_count >= 20 and len(sample_dates) >= 5 else (
        "medium" if sample_count >= 5 and len(sample_dates) >= 2 else "low"
    )
    return {
        "status": "ok",
        "index": round(index, 1),
        "label": _label(index),
        "traffic_index": round(index, 1),
        "slowdown_pct": None,
        "slowed_road_segments": 0,
        "segments_used": 0,
        "average_current_speed_kmh": None,
        "average_free_flow_speed_kmh": None,
        "average_current_speed": None,
        "current_speed": None,
        "free_flow_speed": None,
        "road_closed": None,
        "jam_factor": None,
        "speed_limit": None,
        "source": "historical_tomtom_model",
        "confidence": confidence,
        "training_samples": sample_count,
        "is_estimate": True,
        "reason": None,
    }


def _estimate_traffic(lat: float, lon: float) -> dict:
    now = datetime.now(timezone.utc)
    historical = _historical_estimate(lat, lon, now)
    if historical:
        return historical

    local_time = now + timedelta(minutes=lon * 4)
    hour = local_time.hour
    weekday = local_time.weekday() < 5
    if weekday and (7 <= hour <= 9 or 16 <= hour <= 19):
        index = 65.0
    elif 10 <= hour <= 15:
        index = 35.0
    else:
        index = 10.0
    return {
        "status": "ok",
        "index": index,
        "label": _label(index),
        "traffic_index": index,
        "slowdown_pct": None,
        "slowed_road_segments": 0,
        "segments_used": 0,
        "average_current_speed_kmh": None,
        "average_free_flow_speed_kmh": None,
        "average_current_speed": None,
        "current_speed": None,
        "free_flow_speed": None,
        "road_closed": None,
        "jam_factor": None,
        "speed_limit": None,
        "source": "time_of_day_fallback",
        "confidence": "low",
        "training_samples": 0,
        "is_estimate": True,
        "reason": None,
    }


def _flow_data(payload: dict) -> dict | None:
    if not isinstance(payload, dict):
        return None
    segment = payload.get("flowSegmentData")
    if not isinstance(segment, dict):
        return None
    current = segment.get("currentSpeed")
    free_flow = segment.get("freeFlowSpeed")
    if not isinstance(current, (int, float)) or not isinstance(free_flow, (int, float)) or free_flow <= 0:
        return None
    return {
        "current": float(current),
        "free_flow": float(free_flow),
        "ratio": max(0.0, min(1.0, float(current) / float(free_flow))),
    }


def _aggregate(segments: list[dict]) -> dict:
    if not segments:
        raise ValueError("TomTom returned no usable traffic flow segments")
    avg_ratio = sum(segment["ratio"] for segment in segments) / len(segments)
    index = (1 - avg_ratio) * 100
    average_current = round(
        sum(segment["current"] for segment in segments) / len(segments), 1
    )
    average_free_flow = round(
        sum(segment["free_flow"] for segment in segments) / len(segments), 1
    )
    return {
        "status": "ok",
        "index": round(index, 1),
        "label": _label(index),
        "traffic_index": round(index, 1),
        "slowdown_pct": round(index, 1),
        "slowed_road_segments": sum(segment["ratio"] < 0.7 for segment in segments),
        "segments_used": len(segments),
        "average_current_speed_kmh": average_current,
        "average_free_flow_speed_kmh": average_free_flow,
        "average_current_speed": average_current,
        "current_speed": average_current,
        "free_flow_speed": average_free_flow,
        "road_closed": None,
        "jam_factor": None,
        "speed_limit": None,
        "source": "tomtom",
        "confidence": "high" if len(segments) >= 5 else "medium",
        "training_samples": None,
        "is_estimate": False,
        "reason": None,
    }


async def _fetch_traffic_data(lat: float, lon: float, key: str) -> dict:
    api_key = TOMTOM_API_KEY or os.getenv("TOMTOM_API_KEY")
    if api_key:
        params = {"key": api_key}
        timeout = httpx.Timeout(8.0, connect=3.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            async def fetch(point: tuple[float, float]) -> dict | None:
                point_lat, point_lon = point
                try:
                    response = await client.get(
                        TOMTOM_FLOW_URL,
                        params={**params, "point": f"{point_lat},{point_lon}"},
                    )
                    response.raise_for_status()
                    return _flow_data(response.json())
                except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                    return None

            results = await asyncio.gather(*(fetch(point) for point in _points(lat, lon)))
        segments = [result for result in results if result]
        if segments:
            result = _aggregate(segments)
            try:
                _save_observation(lat, lon, result["index"], datetime.now(timezone.utc))
            except (sqlite3.Error, OSError):
                _logger.warning("Could not save TomTom traffic history", exc_info=True)
            _cache[key] = (time.monotonic(), result)
            return result

    result = _estimate_traffic(lat, lon)
    _cache[key] = (time.monotonic(), result)
    return result


async def get_traffic_data(lat: float, lon: float) -> dict:
    key = f"{round(lat, 3)}:{round(lon, 3)}"
    now_monotonic = time.monotonic()
    cached = _cache.get(key)
    if cached and now_monotonic - cached[0] < CACHE_SECONDS:
        return dict(cached[1])

    task = _inflight.get(key)
    if task is None:
        task = asyncio.create_task(_fetch_traffic_data(lat, lon, key))
        _inflight[key] = task

        def clear_inflight(completed: asyncio.Task) -> None:
            if _inflight.get(key) is completed:
                _inflight.pop(key, None)

        task.add_done_callback(clear_inflight)
    return dict(await asyncio.shield(task))
