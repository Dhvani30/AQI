#!/usr/bin/env python3
"""Refresh the local hourly cache for active India monitoring stations."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from services.openaq_cache_refresh import refresh_active_stations  # noqa: E402
from services.station_cache import cache_status  # noqa: E402


def main() -> int:
    print("Starting hourly OpenAQ refresh (4 workers; API key stays private).", flush=True)

    def progress(done: int, total: int, result: dict) -> None:
        state = result["status"]
        print(f"[{done}/{total}] station {result['station_id']}: {state}", flush=True)

    summary = refresh_active_stations(max_workers=4, progress_callback=progress)
    print("\nRefresh summary:")
    print(json.dumps({key: summary[key] for key in (
        "active_stations", "stations_refreshed", "stations_with_fresh_complete_24h", "failed"
    )}, indent=2, ensure_ascii=False))
    print("Cache status:")
    print(json.dumps(cache_status(), indent=2))
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
