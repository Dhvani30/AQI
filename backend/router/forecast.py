"""Live and archived short-range AQI forecast endpoints."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from services import auth_service, profile_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/forecast", tags=["forecast"])
bearer_scheme = HTTPBearer(auto_error=False)


@router.get("/aqi")
def forecast_aqi(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    hours: int = Query(24, ge=1, le=24),
    as_of: datetime | None = Query(default=None),
    fallback_aqi: float | None = Query(default=None, ge=0, le=500),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    archive_mode = as_of is not None
    cutoff = as_of if as_of is not None else datetime.now(timezone.utc)
    personal_threshold = None
    if credentials is not None:
        username = auth_service.decode_token(credentials.credentials)
        user = profile_store.get_user(username) if username else None
        if user is None:
            raise HTTPException(status_code=401, detail="Invalid or expired authentication token")
        personal_threshold = user["personal_threshold"]
    from services.forecast_service import get_forecast_service

    mode = "archive" if archive_mode else "live"
    try:
        return get_forecast_service().forecast(lat, lon, hours, cutoff, mode, personal_threshold, fallback_aqi)
    except Exception:
        logger.exception("forecast failed")
        return JSONResponse(status_code=503, content={"status": "error", "reason_code": "internal_error",
                                                       "reason": "Forecast service error", "forecast": []})

