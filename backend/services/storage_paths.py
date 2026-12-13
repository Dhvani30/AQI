"""Filesystem locations for persistent local databases and caches."""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.getenv("AIR_TINT_DATA_DIR", PROJECT_DIR / "data"))
USER_DB_PATH = (
    Path(os.environ["AIR_TINT_DATA_DIR"]) / "users.db"
    if os.getenv("AIR_TINT_DATA_DIR")
    else BACKEND_DIR / "users.db"
)
LIVE_CACHE_DIR = DATA_DIR / "live_cache"
