"""Observed AQI interpolation endpoint for India station coverage."""
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from services.recent_data import get_recent_window
from spatial import _load_station_coordinates, estimate_aqi, haversine_km, load_station_observations

router = APIRouter(prefix="/api/aqi", tags=["spatial"])


@router.get("/estimate")
def estimate_observed_aqi(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    as_of: datetime | None = Query(default=None),
):
    mode = "archive" if as_of is not None else "live"
    cutoff = pd.Timestamp(as_of or datetime.now(timezone.utc))
    cutoff = cutoff.tz_localize("UTC") if cutoff.tzinfo is None else cutoff.tz_convert("UTC")
    coordinates = _load_station_coordinates().copy()
    coordinates["distance_km"] = haversine_km(lat, lon, coordinates.latitude.to_numpy(), coordinates.longitude.to_numpy())
    candidates = coordinates.loc[coordinates.distance_km <= 50].sort_values("distance_km").head(8)
    station_values = {}
    if mode == "archive":
        found = load_station_observations(candidates.station_id.astype(int).tolist(), cutoff)
        station_values = {int(row.station_id): float(row.aqi_pm25) for row in found.itertuples(index=False)}
    else:
        for sid in candidates.station_id.astype(int):
            result = get_recent_window(int(sid), cutoff, mode="live")
            if result.get("status") == "ok":
                values = result["window"].loc[result["window"].timestamp == cutoff.floor("h"), "aqi_pm25"]
                if not values.empty and pd.notna(values.iloc[-1]):
                    station_values[int(sid)] = float(values.iloc[-1])

    result = estimate_aqi(lat, lon, cutoff, method="auto", station_values=station_values)
    used = result["value"] is not None
    values_frame = __import__("spatial")._stations_with_values(station_values)
    if not values_frame.empty:
        values_frame["distance_km"] = haversine_km(lat, lon, values_frame.latitude.to_numpy(), values_frame.longitude.to_numpy())
        values_frame = values_frame.loc[values_frame.distance_km <= 25].sort_values("distance_km").head(8)
    stations = [{"id": int(row.station_id), "distance_km": round(float(row.distance_km), 3), "aqi": round(float(row.aqi_pm25), 1)}
                for row in values_frame.itertuples(index=False)]
    return {
        "status": "ok" if used else "no_estimate",
        "aqi": int(np.clip(np.floor(float(result["value"]) + 0.5), 0, 500)) if used else None,
        "method": result["method"],
        "stations_used": stations,
        "nearest_station_km": result["nearest_station_km"],
        "confidence": result["confidence"],
        "data_source": mode,
        "as_of": cutoff.floor("h").isoformat(),
        "message": result["message"],
        **({"reason": result["message"]} if not used else {}),
    }
