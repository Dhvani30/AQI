"""Route alternatives with AQI exposure estimates."""
from datetime import datetime, timedelta, timezone
import importlib.util
import sys
from typing import Literal
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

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
    as_of: datetime | None = None


@router.post("/exposure")
def route_exposure(request: RouteExposureRequest):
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
    routes = []
    for item in result["routes"]:
        routes.append({
            "id": item["route_id"],
            "distance_m": item["distance_m"],
            "duration_s": item["duration_s"],
            "routing_provider": item["provider"],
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
            "as_of": cutoff.isoformat(), "data_source": "archive" if request.as_of is not None else "live",
            "travel_mode": request.travel_mode,
            "recommendation": {"route_id": result["recommended_route_id"], "reason": result["reason"]},
            "routing_provider": sorted({route["routing_provider"] for route in routes}),
            "routes": routes, "message": result["message"]}
