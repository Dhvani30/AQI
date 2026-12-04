from fastapi import APIRouter

from services.station_cache import cache_status

router = APIRouter(prefix="/api/cache", tags=["cache"])


@router.get("/status")
def get_cache_status():
    return cache_status()
