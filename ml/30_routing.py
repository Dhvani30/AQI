"""Fetch traffic-aware TomTom routes with an OSRM fallback."""
from __future__ import annotations

import json
import logging
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import quote

import httpx
from dotenv import dotenv_values

from route_utils import haversine_m, split_route, validate_coordinate

ROOT = Path(__file__).resolve().parents[1]
BACKEND_ENV = ROOT / "backend" / ".env"
TOMTOM_ENDPOINT = "https://api.tomtom.com/routing/1/calculateRoute"
OSRM_ENDPOINT = os.environ.get("OSRM_ENDPOINT", "https://router.project-osrm.org/route/v1")
TIMEOUT_S = 20.0
TRAVEL_MODES = {"car", "truck", "motorcycle", "pedestrian", "walking", "bicycle", "cycling"}
TOMTOM_TRAVEL_MODES = {"walking": "pedestrian", "cycling": "bicycle"}
_logger = logging.getLogger(__name__)
_PROVIDER_ERRORS = (
    httpx.HTTPError,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    OverflowError,
    RuntimeError,
    json.JSONDecodeError,
)


def _depart_text(depart_at: Any) -> str:
    if depart_at is None:
        return "now"
    value = depart_at if isinstance(depart_at, datetime) else None
    if value is None:
        text = str(depart_at).strip()
        if text.lower() == "now":
            return "now"
        try:
            value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("depart_at must be 'now' or an ISO-8601 datetime") from exc
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat(timespec="seconds")


def _effective_departure(depart_text: str) -> str:
    if depart_text == "now":
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return depart_text


def _tomtom_key() -> str | None:
    override = os.environ.get("TOMTOM_API_KEY")
    if override is not None:
        return override.strip() or None
    values = dotenv_values(BACKEND_ENV) if BACKEND_ENV.exists() else {}
    value = values.get("TOMTOM_API_KEY")
    return str(value).strip() if value and str(value).strip() else None


def _cumulative(points: list[tuple[float, float]]) -> list[float]:
    result = [0.0]
    for start, end in zip(points, points[1:]):
        result.append(result[-1] + haversine_m(start, end))
    return result


def _traffic_delay_seconds(summary: dict[str, Any], travel_time_s: float) -> float | None:
    delay = summary.get("trafficDelayInSeconds")
    if delay is None:
        no_traffic_time = summary.get("noTrafficTravelTimeInSeconds")
        if no_traffic_time is None:
            return None
        try:
            delay = travel_time_s - float(no_traffic_time)
        except (TypeError, ValueError, OverflowError):
            return None

    try:
        delay_s = float(delay)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(delay_s):
        return None
    return round(max(0.0, delay_s), 1)


def _tomtom(
    origin: tuple[float, float],
    destination: tuple[float, float],
    depart_text: str,
    travel_mode: str,
    route_count: int,
    api_key: str,
) -> list[dict]:
    locations = f"{origin[0]:.7f},{origin[1]:.7f}:{destination[0]:.7f},{destination[1]:.7f}"
    url = f"{TOMTOM_ENDPOINT}/{quote(locations, safe=':,.')}/json"
    departure = _effective_departure(depart_text)
    params = {
        "key": api_key,
        "traffic": "true",
        "routeType": "fastest",
        "travelMode": travel_mode,
        "maxAlternatives": route_count - 1,
        "departAt": departure,
    }
    response = httpx.get(url, params=params, timeout=TIMEOUT_S)
    response.raise_for_status()
    payload = response.json()
    routes = []
    for index, item in enumerate(payload.get("routes", [])[:route_count], start=1):
        summary = item.get("summary", {})
        legs = item.get("legs", [])
        points = [
            validate_coordinate(
                (point["latitude"], point["longitude"]),
                "TomTom route geometry point",
            )
            for leg in legs
            for point in leg.get("points", [])
        ]
        if len(points) < 2:
            continue
        distance = float(summary.get("lengthInMeters", 0))
        duration = float(summary.get("travelTimeInSeconds", 0))
        no_traffic_duration = summary.get("noTrafficTravelTimeInSeconds")
        try:
            no_traffic_duration = float(no_traffic_duration) if no_traffic_duration is not None else None
        except (TypeError, ValueError, OverflowError):
            no_traffic_duration = None
        if distance <= 0 or duration <= 0:
            continue
        cumulative = _cumulative(points)
        routes.append({
            "route_id": f"tomtom-{index}",
            "provider": "tomtom",
            "total_distance_m": distance,
            "total_duration_s": duration,
            "traffic_delay_s": _traffic_delay_seconds(summary, duration),
            "no_traffic_duration_s": no_traffic_duration,
            "geometry": points,
            "depart_at": departure,
            "traffic_aware": True,
            "_time_profile": [
                {"distance_m": 0.0, "duration_s": 0.0},
                {"distance_m": cumulative[-1], "duration_s": duration},
            ],
        })
    if not routes:
        raise RuntimeError("TomTom returned no usable route geometry")
    return routes


def _osrm(
    origin: tuple[float, float],
    destination: tuple[float, float],
    depart_text: str,
    travel_mode: str,
    route_count: int,
) -> list[dict]:
    profiles = {
        "car": "driving",
        "truck": "driving",
        "motorcycle": "driving",
        "pedestrian": "walking",
        "walking": "walking",
        "bicycle": "cycling",
        "cycling": "cycling",
    }
    profile = profiles[travel_mode]
    coordinates = f"{origin[1]:.7f},{origin[0]:.7f};{destination[1]:.7f},{destination[0]:.7f}"
    url = f"{OSRM_ENDPOINT}/{profile}/{coordinates}"
    params = {
        "alternatives": route_count - 1,
        "steps": "false",
        "geometries": "geojson",
        "overview": "full",
        "annotations": "duration,distance",
    }
    response = httpx.get(
        url,
        params=params,
        timeout=TIMEOUT_S,
        headers={"User-Agent": "AQI-route-estimator/1.0"},
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != "Ok":
        raise RuntimeError("OSRM returned no route")

    routes = []
    departure = _effective_departure(depart_text)
    for index, item in enumerate(payload.get("routes", [])[:route_count], start=1):
        geometry = [
            validate_coordinate((point[1], point[0]), "OSRM route geometry point")
            for point in item.get("geometry", {}).get("coordinates", [])
        ]
        if len(geometry) < 2:
            continue
        distance = float(item.get("distance", 0))
        duration = float(item.get("duration", 0))
        if distance <= 0 or duration <= 0:
            continue

        cumulative = _cumulative(geometry)
        edge_durations = [
            seconds
            for leg in item.get("legs", [])
            for seconds in leg.get("annotation", {}).get("duration", [])
        ]
        time_profile = [{"distance_m": 0.0, "duration_s": 0.0}]
        if len(edge_durations) == len(geometry) - 1:
            elapsed = 0.0
            for edge, seconds in enumerate(edge_durations, start=1):
                elapsed += float(seconds)
                time_profile.append({"distance_m": cumulative[edge], "duration_s": elapsed})
        else:
            time_profile.append({"distance_m": cumulative[-1], "duration_s": duration})

        routes.append({
            "route_id": f"osrm-{index}",
            "provider": "osrm",
            "total_distance_m": distance,
            "total_duration_s": duration,
            "traffic_delay_s": None,
            "no_traffic_duration_s": duration,
            "geometry": geometry,
            "depart_at": departure,
            "traffic_aware": False,
            "_time_profile": time_profile,
        })
    if not routes:
        raise RuntimeError("OSRM returned no usable route geometry")
    return routes


def get_routes(
    origin: Sequence[float],
    destination: Sequence[float],
    depart_at: Any,
    travel_mode: str = "car",
    max_alternatives: int = 3,
) -> list[dict[str, Any]]:
    """Prefer traffic-aware TomTom routes and fall back to OSRM for lat/lon coordinates."""
    start = validate_coordinate(origin, "origin")
    end = validate_coordinate(destination, "destination")
    if isinstance(max_alternatives, bool) or not isinstance(max_alternatives, int) or not 1 <= max_alternatives <= 3:
        raise ValueError("max_alternatives must be an integer from 1 to 3")
    if not isinstance(travel_mode, str) or travel_mode.strip().lower() not in TRAVEL_MODES:
        raise ValueError(f"travel_mode must be one of: {', '.join(sorted(TRAVEL_MODES))}")
    mode = travel_mode.strip().lower()
    departure = _depart_text(depart_at)
    api_key = _tomtom_key()
    if api_key:
        try:
            return _tomtom(
                start,
                end,
                departure,
                TOMTOM_TRAVEL_MODES.get(mode, mode),
                max_alternatives,
                api_key,
            )[:max_alternatives]
        except _PROVIDER_ERRORS as exc:
            _logger.warning("TomTom routing failed (%s); trying OSRM fallback", type(exc).__name__)
    else:
        _logger.info("TomTom routing key is not configured; using OSRM fallback")

    try:
        return _osrm(start, end, departure, mode, max_alternatives)[:max_alternatives]
    except _PROVIDER_ERRORS as exc:
        _logger.warning("OSRM routing failed (%s)", type(exc).__name__)
        message = "TomTom and OSRM routing providers are unavailable" if api_key else "OSRM routing provider is unavailable"
        raise RuntimeError(message) from None


def _demo_pairs():
    return [
        {"name": "Bandra to Andheri", "origin": (19.0544, 72.8402), "destination": (19.1197, 72.8464)},
        {"name": "Colaba to Powai", "origin": (18.9067, 72.8147), "destination": (19.1176, 72.9060)},
        {"name": "Borivali to Sion", "origin": (19.2307, 72.8567), "destination": (19.0434, 72.8619)},
        {"name": "Mumbai to Pune", "origin": (18.9220, 72.8347), "destination": (18.5204, 73.8567)},
    ]


def _run_examples():
    departure = datetime.now(timezone.utc).replace(microsecond=0)
    example = None
    summaries = []
    for pair in _demo_pairs():
        routes = get_routes(pair["origin"], pair["destination"], departure, max_alternatives=3)
        route_summaries = []
        for route in routes:
            segments = split_route(route, segment_m=500)
            info = {
                "route_id": route["route_id"],
                "provider": route["provider"],
                "distance_m": round(route["total_distance_m"], 1),
                "duration_s": round(route["total_duration_s"], 1),
                "segment_count": len(segments),
            }
            route_summaries.append(info)
            if example is None:
                example = {
                    "pair": pair["name"],
                    "origin": pair["origin"],
                    "destination": pair["destination"],
                    "route": route,
                    "segments": segments,
                }
        summaries.append({"pair": pair["name"], "routes": route_summaries})
        print(f"{pair['name']}: {len(routes)} TomTom route(s)", flush=True)
        for info in route_summaries:
            print(
                f"  {info['route_id']} distance={info['distance_m']:.0f} m "
                f"duration={info['duration_s']:.0f} s segments={info['segment_count']}",
                flush=True,
            )
    output = ROOT / "ml" / "outputs" / "route_example.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(example, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved example to {output}", flush=True)
    return summaries


def _write_notes(results):
    rows = []
    for item in results:
        details = "; ".join(
            f"{route['route_id']}: {route['distance_m']:.0f} m, "
            f"{route['duration_s']:.0f} s, {route['segment_count']} segments"
            for route in item["routes"]
        )
        rows.append(f"| {item['pair']} | {details} |")
    text = f"""# Routing notes

## Provider and behavior

`ml/30_routing.py` prefers TomTom's traffic-aware Routing API and falls back to the public OSRM demo when TomTom is not configured or unavailable. OSRM routes are estimates without live traffic. The provider is included on every returned route. The function does not geocode place names; callers provide `(latitude, longitude)`. Coordinates, travel mode, and alternative count are validated before network calls. If both providers fail, a concise error is raised without exposing the request URL or secret.

## Segments

`ml/route_utils.py` splits geometry into approximately 500 m segments using haversine distance along the path. It interpolates cumulative time from the route's total TomTom duration. Each segment has start/end/midpoint, length, estimated time, cumulative time, and expected arrival timestamp. Coordinates are represented as `(latitude, longitude)`.

## Real route checks

These requests were made at the same UTC departure time. Results may vary by departure time and provider.

| Pair | Routes returned |
| --- | --- |
{chr(10).join(rows)}

The full first route and its segments are saved in `ml/outputs/route_example.json`. This task does not calculate AQI.

## Limits and failure handling

- Invalid coordinate ranges, malformed pairs, unsupported travel modes, or an alternative count outside 1–3 raise `ValueError` before any request.
- TomTom routes use traffic and departure-time estimates; OSRM fallback routes use non-traffic durations.
- If TomTom is unavailable, OSRM is tried. If both providers fail, the function raises `RuntimeError`; no synthetic route is returned.
- Provider distances and times are estimates. Traffic and road conditions can change after the request.
"""
    path = ROOT / "ml" / "outputs" / "reports" / "routing_notes.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"Wrote {path}", flush=True)


if __name__ == "__main__":
    try:
        _write_notes(_run_examples())
    except Exception as exc:
        error = str(exc) if isinstance(exc, ValueError) else "provider request failed"
        print(f"Routing examples failed: {type(exc).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
