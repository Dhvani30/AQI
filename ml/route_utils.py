"""Coordinate validation and distance-based route segmentation helpers."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

EARTH_RADIUS_M = 6_371_008.8


def validate_coordinate(point: Sequence[float], label: str = "coordinate") -> tuple[float, float]:
    """Return a validated (latitude, longitude) pair."""
    if isinstance(point, (str, bytes)) or len(point) != 2:
        raise ValueError(f"{label} must be a (latitude, longitude) pair")
    try:
        lat, lon = float(point[0]), float(point[1])
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} latitude and longitude must be numeric") from exc
    if not math.isfinite(lat) or not -90 <= lat <= 90:
        raise ValueError(f"{label} latitude must be between -90 and 90 degrees")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError(f"{label} longitude must be between -180 and 180 degrees")
    return lat, lon


def haversine_m(start: Sequence[float], end: Sequence[float]) -> float:
    """Great-circle distance between (lat, lon) points, in metres."""
    lat1, lon1 = map(math.radians, start)
    lat2, lon2 = map(math.radians, end)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(min(1.0, max(0.0, a))))


def _interpolate(a: tuple[float, float], b: tuple[float, float], fraction: float) -> tuple[float, float]:
    """Interpolate closely spaced coordinates; segment lengths use haversine."""
    return a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction


def _point_at_distance(points: list[tuple[float, float]], cumulative: list[float], distance: float) -> tuple[float, float]:
    if distance <= 0:
        return points[0]
    if distance >= cumulative[-1]:
        return points[-1]
    for i in range(1, len(cumulative)):
        if cumulative[i] >= distance:
            span = cumulative[i] - cumulative[i - 1]
            fraction = (distance - cumulative[i - 1]) / span if span else 0.0
            return _interpolate(points[i - 1], points[i], fraction)
    return points[-1]


def _time_at_distance(profile: Sequence[Mapping[str, float]], distance_m: float, geom_total_m: float,
                      duration_s: float) -> float:
    """Interpolate API progress/annotation times, with average speed fallback."""
    if not profile or geom_total_m <= 0:
        return duration_s * distance_m / geom_total_m if geom_total_m > 0 else 0.0
    ordered = sorted(profile, key=lambda item: float(item["distance_m"]))
    if float(ordered[0]["distance_m"]) > 0:
        ordered.insert(0, {"distance_m": 0.0, "duration_s": 0.0})
    if float(ordered[-1]["distance_m"]) < geom_total_m:
        ordered.append({"distance_m": geom_total_m, "duration_s": duration_s})
    for left, right in zip(ordered, ordered[1:]):
        d0, d1 = float(left["distance_m"]), float(right["distance_m"])
        if distance_m <= d1:
            ratio = (distance_m - d0) / (d1 - d0) if d1 > d0 else 0.0
            return float(left["duration_s"]) + ratio * (float(right["duration_s"]) - float(left["duration_s"]))
    return duration_s


def split_route(route: Mapping[str, Any], segment_m: float = 500) -> list[dict[str, Any]]:
    """Split route geometry into approximately ``segment_m`` metre sections.

    Haversine distances are measured along the supplied geometry. If the route
    includes a provider time profile, its cumulative per-point times are used;
    otherwise each segment receives the route-wide average speed estimate.
    Each result includes cumulative elapsed time and an expected arrival time
    when ``depart_at`` is present on the route.
    """
    try:
        target = float(segment_m)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("segment_m must be a positive finite number") from exc
    if not math.isfinite(target) or target <= 0:
        raise ValueError("segment_m must be a positive finite number")
    raw_geometry = route.get("geometry")
    if not isinstance(raw_geometry, Sequence) or isinstance(raw_geometry, (str, bytes)) or len(raw_geometry) < 2:
        raise ValueError("route.geometry must contain at least two (latitude, longitude) points")
    points = [validate_coordinate(point, f"geometry point {i}") for i, point in enumerate(raw_geometry)]
    cumulative = [0.0]
    for a, b in zip(points, points[1:]):
        cumulative.append(cumulative[-1] + haversine_m(a, b))
    total_geom = cumulative[-1]
    duration = float(route.get("total_duration_s", route.get("duration_s", 0.0)))
    if not math.isfinite(duration) or duration < 0:
        raise ValueError("route duration must be a non-negative finite number")
    profile = route.get("_time_profile", [])
    departure = route.get("depart_at")
    depart_dt = _parse_datetime(departure) if departure else None
    result = []
    start_d = 0.0
    segment_id = 1
    while start_d < total_geom:
        end_d = min(start_d + target, total_geom)
        start = _point_at_distance(points, cumulative, start_d)
        end = _point_at_distance(points, cumulative, end_d)
        start_time = _time_at_distance(profile, start_d, total_geom, duration)
        end_time = _time_at_distance(profile, end_d, total_geom, duration)
        segment_time = max(0.0, end_time - start_time)
        cumulative_time = end_time
        midpoint = _point_at_distance(points, cumulative, (start_d + end_d) / 2)
        entry = {
            "segment_id": segment_id,
            "start": start,
            "end": end,
            "midpoint": midpoint,
            "length_m": end_d - start_d,
            "estimated_travel_time_s": segment_time,
            "cumulative_time_s": cumulative_time,
            "expected_arrival_at": (depart_dt + _seconds_delta(cumulative_time)).isoformat() if depart_dt else None,
        }
        result.append(entry)
        segment_id += 1
        start_d = end_d
    return result


def _seconds_delta(seconds: float):
    from datetime import timedelta
    return timedelta(seconds=seconds)


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
