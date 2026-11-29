"""Fetch routes with TomTom first and the public OSRM demo as fallback."""
from __future__ import annotations

import json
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
ENV_FILE = ROOT / "backend" / ".env"
TOMTOM_ENDPOINT = "https://api.tomtom.com/routing/1/calculateRoute"
OSRM_ENDPOINT = os.environ.get("OSRM_ENDPOINT", "https://router.project-osrm.org/route/v1")
TIMEOUT_S = 20.0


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
    values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
    value = values.get("TOMTOM_API_KEY")
    return str(value).strip() if value and str(value).strip() else None


def _cumulative(points: list[tuple[float, float]]) -> list[float]:
    result = [0.0]
    for a, b in zip(points, points[1:]):
        result.append(result[-1] + haversine_m(a, b))
    return result


def _tomtom(origin, destination, depart_text, travel_mode, route_count, key):
    locations = f"{origin[0]:.7f},{origin[1]:.7f}:{destination[0]:.7f},{destination[1]:.7f}"
    url = f"{TOMTOM_ENDPOINT}/{quote(locations, safe=':,.')}/json"
    params = {"key": key, "traffic": "true", "departAt": depart_text,
              "travelMode": travel_mode, "maxAlternatives": route_count - 1,
              "routeRepresentation": "polyline"}
    response = httpx.get(url, params=params, timeout=TIMEOUT_S)
    response.raise_for_status()
    payload = response.json()
    result = []
    depart_iso = _effective_departure(depart_text)
    for idx, data in enumerate(payload.get("routes", [])[:route_count], start=1):
        summary = data.get("summary", {})
        points = []
        for leg in data.get("legs", []):
            for p in leg.get("points", []):
                point = validate_coordinate((p.get("latitude"), p.get("longitude")), "TomTom geometry point")
                if not points or points[-1] != point:
                    points.append(point)
        if not points:
            points = [validate_coordinate((p["latitude"], p["longitude"]), "TomTom geometry point")
                      for p in data.get("points", [])]
        if len(points) < 2:
            continue
        cumulative = _cumulative(points)
        time_profile = []
        for item in data.get("progress", []):
            point_index = item.get("pointIndex")
            travel_time = item.get("travelTimeInSeconds")
            if isinstance(point_index, int) and 0 <= point_index < len(points) and travel_time is not None:
                time_profile.append({"distance_m": cumulative[point_index], "duration_s": float(travel_time)})
        if not time_profile:
            time_profile = [{"distance_m": 0.0, "duration_s": 0.0},
                            {"distance_m": cumulative[-1], "duration_s": float(summary.get("travelTimeInSeconds", 0))}]
        result.append({"route_id": f"tomtom-{idx}", "provider": "tomtom",
                       "total_distance_m": float(summary.get("lengthInMeters", 0)),
                       "total_duration_s": float(summary.get("travelTimeInSeconds", 0)),
                       "geometry": points, "depart_at": depart_iso, "traffic_aware": True,
                       "_time_profile": time_profile})
    if not result:
        raise RuntimeError("TomTom returned no route geometry")
    return result


def _osrm(origin, destination, depart_text, travel_mode, route_count):
    profiles = {"car": "driving", "truck": "driving", "motorcycle": "driving",
                "pedestrian": "walking", "walking": "walking", "bicycle": "cycling", "cycling": "cycling"}
    profile = profiles.get(travel_mode.lower(), "driving")
    coords = f"{origin[1]:.7f},{origin[0]:.7f};{destination[1]:.7f},{destination[0]:.7f}"
    url = f"{OSRM_ENDPOINT}/{profile}/{coords}"
    params = {"alternatives": route_count - 1, "steps": "false", "geometries": "geojson",
              "overview": "full", "annotations": "duration,distance"}
    response = httpx.get(url, params=params, timeout=TIMEOUT_S,
                         headers={"User-Agent": "AQI-route-estimator/1.0"})
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != "Ok":
        raise RuntimeError("OSRM returned no route")
    result = []
    depart_iso = _effective_departure(depart_text)
    for idx, data in enumerate(payload.get("routes", [])[:route_count], start=1):
        geometry = [validate_coordinate((p[1], p[0]), "OSRM geometry point")
                    for p in data.get("geometry", {}).get("coordinates", [])]
        if len(geometry) < 2:
            continue
        cumulative = _cumulative(geometry)
        durations = []
        for leg in data.get("legs", []):
            durations.extend(leg.get("annotation", {}).get("duration", []))
        profile = [{"distance_m": 0.0, "duration_s": 0.0}]
        if len(durations) == len(geometry) - 1:
            elapsed = 0.0
            for edge, seconds in enumerate(durations, start=1):
                elapsed += float(seconds)
                profile.append({"distance_m": cumulative[edge], "duration_s": elapsed})
        else:
            profile.append({"distance_m": cumulative[-1], "duration_s": float(data.get("duration", 0))})
        result.append({"route_id": f"osrm-{idx}", "provider": "osrm",
                       "total_distance_m": float(data.get("distance", 0)),
                       "total_duration_s": float(data.get("duration", 0)),
                       "geometry": geometry, "depart_at": depart_iso, "traffic_aware": False,
                       "_time_profile": profile})
    if not result:
        raise RuntimeError("OSRM returned no route geometry")
    return result


def get_routes(origin: Sequence[float], destination: Sequence[float], depart_at: Any,
               travel_mode: str = "car", max_alternatives: int = 3) -> list[dict[str, Any]]:
    """Return up to three routes; coordinates are ``(latitude, longitude)``."""
    start = validate_coordinate(origin, "origin")
    end = validate_coordinate(destination, "destination")
    if isinstance(max_alternatives, bool) or not isinstance(max_alternatives, int) or not 1 <= max_alternatives <= 3:
        raise ValueError("max_alternatives must be an integer from 1 to 3")
    if not isinstance(travel_mode, str) or not travel_mode.strip():
        raise ValueError("travel_mode must be a non-empty string")
    depart_text = _depart_text(depart_at)
    key = _tomtom_key()
    if key:
        try:
            return _tomtom(start, end, depart_text, travel_mode, max_alternatives, key)[:max_alternatives]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError):
            # Avoid returning provider exception text because URLs may contain the secret key.
            pass
    try:
        return _osrm(start, end, depart_text, travel_mode, max_alternatives)[:max_alternatives]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError) as exc:
        reason = "TomTom unavailable and OSRM request failed" if key else "TomTom key missing and OSRM request failed"
        raise RuntimeError(f"{reason} ({type(exc).__name__})") from None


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
            info = {"route_id": route["route_id"], "provider": route["provider"],
                    "distance_m": round(route["total_distance_m"], 1),
                    "duration_s": round(route["total_duration_s"], 1), "segment_count": len(segments)}
            route_summaries.append(info)
            if example is None:
                example = {"pair": pair["name"], "origin": pair["origin"], "destination": pair["destination"],
                           "route": route, "segments": segments}
        summaries.append({"pair": pair["name"], "routes": route_summaries})
        print(f"{pair['name']}: {len(routes)} route(s)", flush=True)
        for info in route_summaries:
            print(f"  {info['route_id']} provider={info['provider']} distance={info['distance_m']:.0f} m "
                  f"duration={info['duration_s']:.0f} s segments={info['segment_count']}", flush=True)
    output = ROOT / "ml" / "outputs" / "route_example.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(example, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved example to {output}", flush=True)
    return summaries


def _write_notes(results):
    rows = []
    for item in results:
        details = "; ".join(f"{r['route_id']} via {r['provider']}: {r['distance_m']:.0f} m, "
                             f"{r['duration_s']:.0f} s, {r['segment_count']} segments" for r in item["routes"])
        rows.append(f"| {item['pair']} | {details} |")
    text = f"""# Routing notes

## Provider and behavior

`ml/30_routing.py` reads `TOMTOM_API_KEY` from `backend/.env` without logging or returning the key. It calls TomTom Routing API v1 first with traffic enabled, the requested departure time and travel mode, and asks for up to three routes. On a missing key, HTTP/API failure, or unusable TomTom geometry, it falls back to `router.project-osrm.org`. The provider is included on each returned route. TomTom durations use its route summary; OSRM durations are non-traffic estimates.

OSRM's public demo can return fewer alternatives than requested. The function does not geocode place names; callers provide `(latitude, longitude)`. Coordinates and alternative count are validated before network calls. If both providers fail, it raises a concise `RuntimeError` without printing the request URL or secret.

## Segments

`ml/route_utils.py` splits geometry into approximately 500 m segments using haversine distance along the path. It interpolates cumulative time from TomTom progress points or OSRM per-edge durations when returned, otherwise it uses route average speed. Each segment has start/end/midpoint, length, estimated time, cumulative time, and expected arrival timestamp. Coordinates are represented as `(latitude, longitude)`.

## Real route checks

These requests were made at the same UTC departure time. Three are in the Mumbai station area; Mumbai-to-Pune is outside it. Results may vary by departure time and provider.

| Pair | Routes returned |
| --- | --- |
{chr(10).join(rows)}

The full first route and its segments are saved in `ml/outputs/route_example.json`. This task does not calculate AQI.

## Limits and failure handling

- Invalid coordinate ranges, malformed pairs, or an alternative count outside 1–3 raise `ValueError` before any request.
- If TomTom is unavailable, fallback OSRM uses road-network routing but has no departure-time traffic awareness.
- If both providers fail, the function raises `RuntimeError`; no synthetic route is returned.
- The public OSRM demo may throttle requests, may not support every travel profile, and does not guarantee alternatives.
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
        # Do not show network exception strings: they might include a query URL.
        error = str(exc) if isinstance(exc, ValueError) else "provider request failed"
        print(f"Routing examples failed: {type(exc).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
