"""Fixture checks for additive route exposure response fields."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.router import routes as api


def test_route_fields_and_geometry_cap():
    points = [[19 + i / 10000, 72 + i / 10000] for i in range(650)]
    item = {
        "route_id": "fixture-a", "distance_m": 1200, "duration_s": 500, "provider": "fixture",
        "exposure_status": "ok", "time_weighted_mean_aqi": 88, "peak_segment_aqi": 115,
        "minutes_above_aqi_100": 2, "minutes_above_aqi_150": 0, "data_coverage_pct": 90,
        "route_exposure_aqi_minutes": 100, "time_above_limit_pct": 12.5,
        "segments_with_estimate": 3, "segment_count": 3, "providers_used": ["fixture"],
        "methods_used": [], "sources_used": ["forecast"], "data_source": "forecast", "warnings": [],
        "geometry": points, "via": None,
        "departure_profile": [{"departure_at": "2026-11-20T08:00:00+00:00", "mean_aqi": 88,
                               "lower": 70, "upper": 110}],
        "segments": [{"segment_id": 0, "start_lat": 19, "start_lon": 72, "end_lat": 19.1,
                      "end_lon": 72.1, "aqi_estimate": 88, "estimate_reason": "", "data_source": "forecast"}],
    }
    result = {"status": "ok", "routes": [item], "recommended_route_id": "fixture-a", "reason": "Fastest route recommended.", "message": "ok"}
    request = api.RouteExposureRequest(origin={"lat": 19, "lon": 72}, destination={"lat": 19.1, "lon": 72.1}, limit=75)
    with patch.object(api, "compare_routes", return_value=result):
        response = api.route_exposure(request)
    route = response["routes"][0]
    assert response["limit"] == 75
    assert route["via"] == "Route A"
    assert route["worst_stretch"] == 115
    assert route["time_above_limit_pct"] == 12.5
    assert route["departure_profile"][0]["lower"] == 70
    assert len(route["geometry"]) <= 300
