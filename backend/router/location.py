from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from router.auth import get_current_user
from db_service import save_location_history
from services import exposure_store, profile_store

router = APIRouter(prefix="/location", tags=["location"])


class LocationData(BaseModel):
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)


class ExposureReadingData(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    aqi: float = Field(ge=0, le=500)
    source_timestamp: str = Field(min_length=1, max_length=80)
    location_label: str | None = Field(default=None, max_length=200)
    quality_method: Literal[
        "station_direct",
        "idw_interpolated",
        "nearest_station_far",
        "no_data",
    ] | None = None
    confidence: Literal["high", "medium", "low", "none"] | None = None


@router.post("/update")
def update_location(
    data: LocationData,
    username: str | None = Query(default=None, min_length=3, max_length=30),
    authenticated_user: str = Depends(get_current_user),
):
    if username is not None and username != authenticated_user:
        raise HTTPException(status_code=403, detail="Location username does not match authenticated user")
    stored = save_location_history(data.latitude, data.longitude, authenticated_user)
    return {
        "message": "Location received",
        "latitude": data.latitude,
        "longitude": data.longitude,
        "stored": stored,
    }


@router.post("/exposure-history", status_code=status.HTTP_201_CREATED)
def record_exposure(
    data: ExposureReadingData,
    username: str = Depends(get_current_user),
):
    return exposure_store.record_exposure(
        username=username,
        latitude=data.latitude,
        longitude=data.longitude,
        aqi=data.aqi,
        source_timestamp=data.source_timestamp,
        location_label=data.location_label,
        quality_method=data.quality_method,
        confidence=data.confidence,
    )


@router.get("/exposure-history")
def get_exposure_history(
    days: int = Query(default=30, ge=1, le=90),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100_000),
    username: str = Depends(get_current_user),
):
    profile = profile_store.get_user(username)
    if profile is None:
        raise HTTPException(status_code=401, detail="Invalid or expired authentication token")
    return exposure_store.list_exposures(
        username=username,
        days=days,
        limit=limit,
        offset=offset,
        personal_threshold=profile["personal_threshold"],
    )


@router.delete("/exposure-history")
def clear_exposure_history(username: str = Depends(get_current_user)):
    return {"deleted": exposure_store.delete_exposures(username)}
