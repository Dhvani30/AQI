"""Collect real app AQI/weather/traffic readings through backend services; input is configured API/storage access, outputs are stored live rows and a rotating collector log."""

import asyncio
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import time

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
LOG_PATH = ROOT / "ml" / "outputs" / "collector.log"
LATITUDE, LONGITUDE = 19.07, 72.87
load_dotenv(BACKEND / ".env")
sys.path.insert(0, str(BACKEND))

LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
logger = logging.getLogger("aqi_live_collector")
logger.setLevel(logging.INFO)
handler = RotatingFileHandler(LOG_PATH, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
formatter = logging.Formatter("%(asctime)s UTC %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
formatter.converter = time.gmtime
handler.setFormatter(formatter)
logger.addHandler(handler)


def redact(message: str) -> str:
    for name in ("INFLUXDB_TOKEN", "WAQI_API_TOKEN", "TOMTOM_API_KEY", "OPENAQ_API_KEY"):
        secret = os.getenv(name)
        if secret:
            message = message.replace(secret, "[REDACTED]")
    return message


async def collect_once() -> None:
    from services.aqi_service import get_waqi_spatial_data
    from services.traffic_service import get_traffic_data

    # Suppress backend import/write messages, which may include connection details.
    import_buffer = io.StringIO()
    with redirect_stdout(import_buffer):
        from db_service import INFLUX_BUCKET, save_environmental_data, write_api

    if write_api is None or not INFLUX_BUCKET:
        raise RuntimeError("InfluxDB storage is not configured or unavailable.")

    air, traffic = await asyncio.gather(
        get_waqi_spatial_data(LATITUDE, LONGITUDE),
        get_traffic_data(LATITUDE, LONGITUDE),
        return_exceptions=True,
    )
    if isinstance(air, Exception) and isinstance(traffic, Exception):
        raise RuntimeError(f"Air quality and traffic calls failed: {type(air).__name__}; {type(traffic).__name__}")
    if isinstance(air, Exception):
        air = None
    if isinstance(traffic, Exception):
        traffic = None
    air = air or {}
    payload = {
        "aqi": air.get("aqi"),
        "traffic": traffic,
        "weather": None,
    }

    write_output = io.StringIO()
    with redirect_stdout(write_output):
        await save_environmental_data(LATITUDE, LONGITUDE, payload)
    write_message = write_output.getvalue()
    if "Error saving" in write_message or "Skipping InfluxDB write" in write_message:
        raise RuntimeError(redact(write_message.strip()))
    logger.info("Appended live point for configured location.")


def main() -> None:
    logger.info("Collector started.")
    while True:
        try:
            asyncio.run(collect_once())
        except Exception as exc:
            logger.error("Collection failed; will retry next hour: %s", redact(f"{type(exc).__name__}: {exc}"))
        wait_seconds = max(1, 3600 - (time.time() % 3600))
        logger.info("Next collection in %.0f seconds.", wait_seconds)
        time.sleep(wait_seconds)


if __name__ == "__main__":
    main()
