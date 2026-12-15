"""Route alternatives with AQI exposure estimates."""
from datetime import datetime, timedelta, timezone
import importlib.util
import math
import sys
from typing import Literal
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.aqi_service import get_waqi_route_stations, haversine_km, idw_interpolate

ROOT = Path(__file__).resolve().parents[2]
ML_DIR = ROOT / "ml"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))
_SPEC = importlib.util.spec_from_file_location("india_route_compare_api", ML_DIR / "32_route_compare.py")
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)
compare_routes = _MODULE.compare_routes

router = APIRouter(prefix="/api/route", tags=["route exposure"])


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RouteExposureRequest(BaseModel):
    origin: Point
    destination: Point
    depart_at: datetime | None = None
    travel_mode: Literal["car", "truck", "motorcycle", "pedestrian", "walking", "bicycle", "cycling"] = "car"
    limit: int = Field(default=100, ge=0, le=500)
    as_of: datetime | None = None


def _time_above_limit_pct(route: dict, limit: int) -> float | None:
    covered_seconds = 0.0
    above_seconds = 0.0
    for segment in route.get("segments", []):
        try:
            duration = float(segment.get("estimated_travel_time_s", 0))
            aqi = float(segment["aqi_estimate"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(duration) or duration <= 0 or not math.isfinite(aqi):
            continue
        covered_seconds += duration
        if aqi > limit:
            above_seconds += duration
    return round(100 * above_seconds / covered_seconds, 2) if covered_seconds else None


def _apply_live_station_aqi(result: dict, stations: list[dict], limit: int) -> None:
    """Score route segments from the live WAQI stations returned for this route."""
    if not stations:
        return
    for route in result["routes"]:
        covered_s = 0.0
        exposure = 0.0
        values = []
        above_100_s = 0.0
        above_150_s = 0.0
        for segment in route.get("segments", []):
            midpoint = (segment.get("midpoint_lat"), segment.get("midpoint_lon"))
            try:
                nearby = [
                    station for station in stations
                    if haversine_km(midpoint[0], midpoint[1], station["latitude"], station["longitude"]) <= 25
                ]
                aqi, _method, _nearest, _count = idw_interpolate(midpoint[0], midpoint[1], nearby)
                duration_s = float(segment.get("travel_time_s", 0) or 0)
            except (TypeError, ValueError, KeyError, OverflowError):
                aqi, duration_s = None, 0.0
            segment["aqi_estimate"] = aqi
            segment["data_source"] = "waqi" if aqi is not None else "none"
            segment["method_used"] = "waqi_station_idw" if aqi is not None else "none"
            segment["stations_used"] = len(nearby) if aqi is not None else 0
            segment["estimate_reason"] = "" if aqi is not None else "No live AQI station within 25 km."
            segment["forecast_stations_used"] = 0
            segment["observed_stations_used"] = len(nearby) if aqi is not None else 0
            segment["exposure_aqi_minutes"] = float(aqi) * duration_s / 60 if aqi is not None else None
            if aqi is None or duration_s <= 0:
                continue
            covered_s += duration_s
            exposure += float(aqi) * duration_s / 60
            values.append(float(aqi))
            if aqi > 100:
                above_100_s += duration_s
            if aqi > 150:
                above_150_s += duration_s

        total_s = float(route.get("duration_s", 0) or 0)
        coverage = covered_s / total_s * 100 if total_s > 0 else 0.0
        route["route_exposure_aqi_minutes"] = exposure
        route["time_weighted_mean_aqi"] = exposure / (covered_s / 60) if covered_s else None
        route["peak_segment_aqi"] = max(values) if values else None
        route["minutes_above_aqi_100"] = above_100_s / 60
        route["minutes_above_aqi_150"] = above_150_s / 60
        route["data_coverage_pct"] = coverage
        route["segments_with_estimate"] = len(values)
        route["exposure_status"] = "ok" if values else "no_data"
        route["data_source"] = "waqi" if values else "no_data"
        route["sources_used"] = ["waqi"] if values else []
        route["methods_used"] = ["waqi_station_idw"] if values else []
        route["coverage_message"] = (
            "AQI estimates are unavailable for most of this route; uncovered segments are marked no data."
            if coverage < 50 else ""
        )
        route["warnings"] = ([route["coverage_message"]] if route["coverage_message"] else []) + (
            ["Some route sections lack sufficient station coverage and are marked no_data."]
            if coverage < 100 else []
        )
        route["time_above_limit_pct"] = round(100 * sum(
            float(segment.get("travel_time_s", 0) or 0)
            for segment in route.get("segments", [])
            if segment.get("aqi_estimate") is not None and segment["aqi_estimate"] > limit
        ) / covered_s, 2) if covered_s else None

    routes = result["routes"]
    fastest = min(routes, key=lambda item: item["duration_s"])
    ranked = sorted(routes, key=lambda item: (
        item["time_weighted_mean_aqi"] is None,
        item["time_weighted_mean_aqi"] if item["time_weighted_mean_aqi"] is not None else float("inf"),
    ))
    lowest = next((item for item in ranked if item["time_weighted_mean_aqi"] is not None), None)
    chosen, reason = fastest, "Fastest route recommended."
    if lowest is None or fastest["time_weighted_mean_aqi"] is None:
        reason = "Fastest route recommended because AQI estimates are unavailable for a meaningful comparison."
    elif lowest["data_coverage_pct"] < 70:
        reason = (f"Fastest route recommended because the lowest-AQI route has only "
                  f"{lowest['data_coverage_pct']:.1f}% AQI coverage; at least 70% is required.")
    elif lowest["time_weighted_mean_aqi"] >= fastest["time_weighted_mean_aqi"] * 0.95:
        reason = "Fastest route recommended because the AQI reduction is under 5% versus the fastest route."
    elif lowest["extra_time_pct_vs_fastest"] > 20:
        reason = (f"Fastest route recommended because the lower-AQI route adds "
                  f"{lowest['extra_time_pct_vs_fastest']:.1f}% travel time; the limit is 20%.")
    else:
        chosen = lowest
        reduction = 100 * (fastest["time_weighted_mean_aqi"] - lowest["time_weighted_mean_aqi"]) / fastest["time_weighted_mean_aqi"]
        reason = (f"Lowest-exposure route recommended: mean AQI is {reduction:.1f}% lower, "
                  f"coverage is {lowest['data_coverage_pct']:.1f}%, and added time is "
                  f"{lowest['extra_time_pct_vs_fastest']:.1f}%.")
    result["recommended_route_id"] = chosen["route_id"]
    result["recommendation"] = chosen["route_id"]
    result["reason"] = result["message"] = reason


@router.post("/exposure")
async def route_exposure(request: RouteExposureRequest):
    now = datetime.now(timezone.utc)
    departure = request.depart_at or now
    cutoff = request.as_of or now
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    if cutoff.tzinfo is None:
        cutoff = cutoff.replace(tzinfo=timezone.utc)
    if request.as_of is None and departure < now - timedelta(hours=24):
        raise HTTPException(status_code=422, detail="depart_at cannot be more than 24 hours in the past for live data.")
    if abs(request.origin.lat - request.destination.lat) < 1e-9 and abs(request.origin.lon - request.destination.lon) < 1e-9:
        raise HTTPException(status_code=422, detail="Origin and destination must be different points.")
    result = compare_routes((request.origin.lat, request.origin.lon),
                            (request.destination.lat, request.destination.lon),
                            departure, cutoff, request.travel_mode)
    if result["status"] in {"routing_unavailable", "no_alternatives"}:
        raise HTTPException(status_code=502, detail={"status": result["status"], "message": result["message"]})
    if result["status"] in {"invalid_input", "same_origin_destination"}:
        raise HTTPException(status_code=422, detail={"status": result["status"], "message": result["message"]})
    if result["status"] != "ok":
        raise HTTPException(status_code=502, detail={"status": result["status"], "message": result["message"]})
    if request.as_of is None:
        route_points = [tuple(point) for item in result["routes"] for point in item.get("geometry", [])]
        try:
            live_stations = await get_waqi_route_stations(route_points)
            _apply_live_station_aqi(result, live_stations, request.limit)
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError):
            # Routing remains useful if the AQI provider is temporarily unavailable.
            pass
    routes = []
    for item in result["routes"]:
        geometry = item.get("geometry") or []
        if len(geometry) > 300:
            last_index = len(geometry) - 1
            geometry = [geometry[round(index * last_index / 299)] for index in range(300)]
        routes.append({
            "id": item["route_id"],
            "via": item.get("via") or f"Route {chr(ord('A') + len(routes))}",
            "distance_m": item["distance_m"],
            "duration_s": item["duration_s"],
            "routing_provider": item["provider"],
            "traffic_aware": item.get("traffic_aware", False),
            "traffic_delay_s": item.get("traffic_delay_s"),
            "no_traffic_duration_s": item.get("no_traffic_duration_s"),
            "geometry": geometry,
            "worst_stretch": item.get("peak_segment_aqi"),
            "time_above_limit_pct": item.get("time_above_limit_pct", _time_above_limit_pct(item, request.limit)),
            "departure_profile": item.get("departure_profile", []),
            "exposure_status": item["exposure_status"],
            "exposure": {
                "time_weighted_mean_aqi": item["time_weighted_mean_aqi"],
                "peak_aqi": item["peak_segment_aqi"],
                "minutes_above_100": item["minutes_above_aqi_100"],
                "minutes_above_150": item["minutes_above_aqi_150"],
                "coverage_pct": item["data_coverage_pct"],
                "aqi_minutes": item["route_exposure_aqi_minutes"],
            },
            "recommendation": {"recommended": item["route_id"] == result["recommended_route_id"],
                               "reason": result["reason"]},
            "data_source": item["data_source"],
            "warnings": item["warnings"],
            "segments": [{"segment_id": seg["segment_id"],
                          "aqi": seg["aqi_estimate"],
                          "coverage_status": "covered" if seg["aqi_estimate"] is not None else "no_data",
                          "reason": seg["estimate_reason"] or None,
                          "data_source": seg["data_source"]} for seg in item["segments"]],
        })
    return {"status": "ok", "origin": request.origin.model_dump(),
            "destination": request.destination.model_dump(), "depart_at": departure.isoformat(),
            "as_of": cutoff.isoformat(), "limit": request.limit,
            "data_source": "archive" if request.as_of is not None else "live",
            "travel_mode": request.travel_mode,
            "recommendation": {"route_id": result["recommended_route_id"], "reason": result["reason"]},
            "routing_provider": sorted({route["routing_provider"] for route in routes}),
            "routes": routes, "message": result["message"]}
