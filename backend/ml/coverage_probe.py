"""E1 coverage probe: how often could each input tier (24/12/6 h) have run live?
Read-only over the cleaned archive. Run from repo root:
  $env:PYTHONPATH="D:\Projects\AQI\backend;D:\Projects\AQI\backend\ml"
  python -m ml.coverage_probe --cities "Mumbai:19.076,72.8777;Delhi:28.6139,77.2090" --eval-days 30
Writes ml/outputs/coverage_probe.csv and prints a per-city tier table.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
for p in (str(BACKEND), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

STATION_TABLE = ROOT / "data" / "india" / "station_table.csv"
OUT_CSV = BACKEND / "ml" / "outputs" / "coverage_probe.csv"
TIERS = (24, 12, 6)

CANDIDATES = [
    ROOT / "data" / "india" / "hourly.parquet",
    ROOT / "data" / "india" / "cleaned_hourly.parquet",
    ROOT / "data" / "india" / "archive.parquet",
    ROOT / "data" / "india" / "hourly",          # dir of parquet chunks
]


def _archive_source() -> Path:
    override = os.environ.get("AQI_ARCHIVE_PATH")
    if override:
        path = Path(override)
        if path.exists():
            return path
    for path in CANDIDATES:
        if path.exists():
            return path
    raise SystemExit("Archive not found. Set AQI_ARCHIVE_PATH or add the path to CANDIDATES.")


def load_station_series(source: Path, station_id: int) -> pd.DataFrame:
    cols = ["station_id", "hour_utc", "pm25", "aqi_pm25"]
    if source.is_dir():
        frames = [pd.read_parquet(f, columns=cols, filters=[("station_id", "==", station_id)])
                  for f in sorted(source.glob("*.parquet"))]
        frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=cols)
    else:
        frame = pd.read_parquet(source, columns=cols, filters=[("station_id", "==", station_id)])
    if frame.empty:
        return frame
    if "hour_utc" not in frame.columns and "timestamp" in frame.columns:
        frame = frame.rename(columns={"timestamp": "hour_utc"})
    frame["hour_utc"] = pd.to_datetime(frame["hour_utc"], utc=True)
    frame["pm25"] = pd.to_numeric(frame["pm25"], errors="coerce")
    if "aqi_pm25" not in frame.columns or frame["aqi_pm25"].isna().all():
        try:  # keep parity with the live cache: US EPA AQI from measured PM2.5
            from services.openaq_cache_refresh import _aqi_function
            to_aqi = _aqi_function()
            frame["aqi_pm25"] = frame["pm25"].map(
                lambda v: float(to_aqi(v)) if pd.notna(v) and to_aqi(v) is not None else np.nan)
        except Exception:
            frame["aqi_pm25"] = np.nan
    else:
        frame["aqi_pm25"] = pd.to_numeric(frame["aqi_pm25"], errors="coerce")
    return frame.drop_duplicates("hour_utc", keep="last").sort_values("hour_utc")


def station_rates(frame: pd.DataFrame, eval_start: pd.Timestamp,
                  eval_end: pd.Timestamp, max_lag: int) -> dict:
    """Share of eval hours where a complete real window existed, aged <= max_lag."""
    if frame.empty:
        return {f"rate_{w}": 0.0 for w in TIERS} | {"observed_fraction": 0.0}
    grid = pd.date_range(start=eval_start - pd.Timedelta(hours=max(TIERS) + max_lag),
                         end=eval_end, freq="h", tz="UTC")
    indexed = frame.set_index("hour_utc").reindex(grid)
    observed = indexed[["pm25", "aqi_pm25"]].notna().all(axis=1).astype(np.int8)
    out = {}
    for w in TIERS:
        complete_end = observed.rolling(w).sum() == w          # window ends at this hour
        eligible = complete_end.rolling(max_lag + 1).max().fillna(0).astype(bool)
        out[f"rate_{w}"] = round(float(eligible.loc[eval_start:eval_end].mean()), 3)
    out["observed_fraction"] = round(float(observed.loc[eval_start:eval_end].mean()), 3)
    return out


def _haversine(lat1, lon1, lat2, lon2):
    a = (np.sin(np.radians(lat2 - lat1) / 2) ** 2 +
         np.cos(np.radians(lat1)) * np.cos(np.radians(lat2)) * np.sin(np.radians(lon2 - lon1) / 2) ** 2)
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def parse_cities(raw: str):
    cities = []
    for part in raw.split(";"):
        name, coords = part.split(":", 1)
        lat, lon = (float(x) for x in coords.split(",", 1))
        cities.append((name.strip(), lat, lon))
    return cities


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cities", required=True, type=parse_cities)
    ap.add_argument("--eval-days", type=int, default=30)
    ap.add_argument("--max-lag", type=int, default=6)
    ap.add_argument("--top", type=int, default=8, help="stations probed per city")
    args = ap.parse_args()

    source = _archive_source()
    eval_end = pd.Timestamp("2026-11-24 23:00:00", tz="UTC")   # archive end; override if rebuilt
    eval_start = eval_end - pd.Timedelta(days=args.eval_days - 1)

    table = pd.read_csv(STATION_TABLE)
    for c in ("station_id", "latitude", "longitude"):
        table[c] = pd.to_numeric(table[c], errors="coerce")
    table = table.dropna(subset=["station_id", "latitude", "longitude"])

    rows = []
    for city, lat, lon in args.cities:
        d = _haversine(lat, lon, table.latitude.to_numpy(), table.longitude.to_numpy())
        near = table.assign(distance_km=d).query("distance_km <= 50").nsmallest(args.top, "distance_km")
        print(f"\n== {city} == {len(near)} stations probed (eval {eval_start.date()} to {eval_end.date()})")
        for r in near.itertuples(index=False):
            rates = station_rates(load_station_series(source, int(r.station_id)),
                                  eval_start, eval_end, args.max_lag)
            rows.append({"city": city, "station_id": int(r.station_id),
                         "name": getattr(r, "station_name", ""), "distance_km": round(r.distance_km, 1), **rates})
            print(f"  {int(r.station_id)} {getattr(r, 'station_name', '')} "
                  f"{r.distance_km:.1f}km  24h={rates['rate_24']:.2f} 12h={rates['rate_12']:.2f} "
                  f"6h={rates['rate_6']:.2f} observed={rates['observed_fraction']:.2f}")
        city_rows = [x for x in rows if x["city"] == city]
        if city_rows:
            best = {w: max(x[f"rate_{w}"] for x in city_rows) for w in TIERS}
            suggestion = next((w for w in TIERS if best[w] >= 0.8), None)
            print(f"  best-station rates: 24h={best[24]:.2f} 12h={best[12]:.2f} 6h={best[6]:.2f}"
                  + (f"  -> live tier for {city}: {suggestion}h" if suggestion else f"  -> {city}: no tier reaches 0.80"))

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT_CSV, index=False)
    print(f"\nSaved {OUT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())