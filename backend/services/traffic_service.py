import asyncio
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env")

_URL = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json"
_CACHE_SECONDS = 300
_cache: dict[tuple[float, float], tuple[float, dict]] = {}
_cache_lock = asyncio.Lock()


def _points(lat: float, lon: float) -> list[tuple[float, float]]:
    """Center and six points on an approximately 800 m ring."""
    points = [(lat, lon)]
    radius_m = 800
    lat_radius = radius_m / 111_320
    lon_radius = radius_m / (111_320 * max(0.01, math.cos(math.radians(lat))))
    for angle in range(0, 360, 60):
        radians = math.radians(angle)
        points.append((lat + lat_radius * math.cos(radians), lon + lon_radius * math.sin(radians)))
    return points


def _main_road(segment: dict) -> bool:
    frc = segment.get("frc")
    if frc is not None and str(frc).strip():
        return str(frc).strip().upper() in {"FRC0", "FRC1", "FRC2", "FRC3"}
    try:
        return float(segment.get("freeFlowSpeed")) >= 25
    except (TypeError, ValueError):
        return False


def _has_valid_speeds(segment: dict) -> bool:
    try:
        current = float(segment["currentSpeed"])
        free_flow = float(segment["freeFlowSpeed"])
    except (KeyError, TypeError, ValueError):
        return False
    return math.isfinite(current) and math.isfinite(free_flow) and current >= 0 and free_flow > 0


def _aggregate(segments: list[dict]) -> dict:
    valid_segments = [segment for segment in segments if _has_valid_speeds(segment)]
    main_roads = [segment for segment in valid_segments if _main_road(segment)]
    using_local_roads = len(main_roads) < 2
    used = valid_segments if using_local_roads else main_roads
    if not used:
        return {
            "status": "unavailable", "reason": "no usable road-speed data nearby", "label": None,
            "slowdown_pct": None, "segments_used": len(used), "average_current_speed": None,
            "confidence": None, "current_speed": None, "free_flow_speed": None,
            "traffic_index": None, "road_closed": None, "jam_factor": None, "speed_limit": None,
        }
    current_total = sum(float(s["currentSpeed"]) for s in used)
    free_total = sum(float(s["freeFlowSpeed"]) for s in used)
    slowdown = max(0.0, 1 - current_total / free_total) * 100
    label = "Light" if slowdown < 15 else "Moderate" if slowdown <= 35 else "Heavy"
    current_avg = current_total / len(used)
    free_avg = free_total / len(used)
    jam_values = [float(s["jamFactor"]) for s in used if s.get("jamFactor") is not None]
    limit_values = [float(s["speedLimit"]) for s in used if s.get("speedLimit") is not None]
    return {
        "status": "ok",
        "reason": "Using local roads because fewer than two major roads were available." if using_local_roads else None,
        "label": label,
        "slowdown_pct": round(slowdown, 1), "segments_used": len(used),
        "average_current_speed": round(current_avg, 1),
        "confidence": "low" if using_local_roads else "high" if len(used) >= 4 else "medium",
        # Keep legacy response keys for existing API clients.
        "current_speed": round(current_avg, 1), "free_flow_speed": round(free_avg, 1),
        "traffic_index": round(slowdown, 2),
        "road_closed": any(s.get("roadClosed") is True for s in used),
        "jam_factor": round(sum(jam_values) / len(jam_values), 1) if jam_values else None,
        "speed_limit": round(sum(limit_values) / len(limit_values), 1) if limit_values else None,
    }


def _estimate_traffic(longitude: float, reason: str) -> dict:
    # Approximate local solar time from longitude without an external timezone lookup.
    local_time = datetime.now(timezone.utc) + timedelta(minutes=longitude * 4)
    hour = local_time.hour
    weekday = local_time.weekday() < 5
    if weekday and (7 <= hour < 10 or 16 <= hour < 20):
        label, index = "Heavy", 65.0
    elif 6 <= hour < 22:
        label, index = "Moderate", 35.0
    else:
        label, index = "Light", 10.0
    return {
        "status": "ok", "is_estimate": True,
        "reason": f"{reason} Showing a low-confidence time-of-day estimate.",
        "label": label, "slowdown_pct": index, "segments_used": 0,
        "average_current_speed": None, "confidence": "low",
        "current_speed": None, "free_flow_speed": None,
        "traffic_index": index, "road_closed": None, "jam_factor": None, "speed_limit": None,
    }


async def get_traffic_data(lat: float, lon: float):
    cache_key = (round(lat, 3), round(lon, 3))
    now = time.monotonic()
    async with _cache_lock:
        cached = _cache.get(cache_key)
        if cached and now - cached[0] < _CACHE_SECONDS:
            return dict(cached[1])

    key = os.getenv("TOMTOM_API_KEY")
    if not key:
        result = _estimate_traffic(lon, "TomTom traffic is not configured.")
    else:
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
            async def fetch(point):
                response = await client.get(
                    _URL,
                    params={"point": f"{point[0]},{point[1]}", "key": key},
                )
                response.raise_for_status()
                payload = response.json()
                segment = payload.get("flowSegmentData") or {}
                return segment if segment else None

            responses = await asyncio.gather(*(fetch(point) for point in _points(lat, lon)), return_exceptions=True)
        segments = [r for r in responses if isinstance(r, dict)]
        if not segments and any(isinstance(r, Exception) for r in responses):
            error = next(r for r in responses if isinstance(r, Exception))
            if isinstance(error, httpx.TimeoutException):
                reason = "TomTom traffic timed out."
            elif isinstance(error, httpx.HTTPStatusError) and error.response is not None:
                reason = f"TomTom traffic returned HTTP {error.response.status_code}."
            else:
                reason = "TomTom traffic could not be reached."
            result = _estimate_traffic(lon, reason)
        else:
            result = _aggregate(segments)
            if result["status"] == "unavailable":
                result = _estimate_traffic(lon, "No usable road-speed readings were returned nearby.")
    async with _cache_lock:
        _cache[cache_key] = (time.monotonic(), result)
    return dict(result)
