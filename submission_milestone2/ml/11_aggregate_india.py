"""Aggregate per-location OpenAQ shards and write a compact India report.

Input: data/india/shards/loc_<id>.parquet. Outputs: data/india/india_hourly.parquet
and data/india/india_report.md. Reads shards one at a time.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INDIA_DIR = ROOT / "data" / "india"
SHARD_DIR = INDIA_DIR / "shards"
OUTPUT = INDIA_DIR / "india_hourly.parquet"
REPORT = INDIA_DIR / "india_report.md"


def _load_aqi_function():
    script = Path(__file__).with_name("01_add_aqi_pm25.py")
    spec = importlib.util.spec_from_file_location("add_aqi_pm25_india", script)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load EPA AQI function from {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.pm25_to_aqi


def _read_failed() -> list[dict]:
    path = INDIA_DIR / "failed.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    shards = sorted(SHARD_DIR.glob("loc_*.parquet"))
    if not shards:
        raise FileNotFoundError(f"No location shards found under {SHARD_DIR}")
    aqi_func = _load_aqi_function()
    INDIA_DIR.mkdir(parents=True, exist_ok=True)
    if OUTPUT.exists():
        OUTPUT.unlink()
    writer = None
    try:
        for index, shard in enumerate(shards, start=1):
            frame = pd.read_parquet(shard)
            if frame.empty:
                del frame
                print(f"{index}/{len(shards)} skipped empty {shard.name}", flush=True)
                continue
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
            frame["aqi_pm25"] = pd.to_numeric(frame["pm25"], errors="coerce").map(aqi_func).astype("float32")
            columns = ["timestamp", "station_id", "station_name", "city", "state", "latitude", "longitude",
                       "pm25", "pm10", "no2", "o3", "co", "temperature", "humidity", "wind_speed", "aqi_pm25"]
            for col in columns:
                if col not in frame:
                    frame[col] = np.nan
            import pyarrow as pa
            table = pa.Table.from_pandas(frame[columns], preserve_index=False)
            if writer is None:
                import pyarrow.parquet as pq
                writer = pq.ParquetWriter(OUTPUT, table.schema, compression="zstd")
            writer.write_table(table)
            print(f"{index}/{len(shards)} aggregated {shard.name}: {len(frame)} rows", flush=True)
            del table, frame
    finally:
        if writer is not None:
            writer.close()
    if not OUTPUT.exists():
        raise RuntimeError("All location shards were empty; no aggregate was written")

    # Stream aggregate once for counts/ranges; per-station summaries are small.
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(OUTPUT)
    total_rows = 0
    min_time = max_time = None
    station_rows: dict[int, dict] = {}
    monthly_rows: dict[str, int] = {}
    for batch in pf.iter_batches(batch_size=50_000, columns=["timestamp", "station_id", "state", "city", "pm25"]):
        chunk = batch.to_pandas()
        total_rows += len(chunk)
        times = pd.to_datetime(chunk["timestamp"], utc=True, errors="coerce")
        lower, upper = times.min(), times.max()
        min_time = lower if min_time is None or lower < min_time else min_time
        max_time = upper if max_time is None or upper > max_time else max_time
        chunk["_month"] = times.dt.strftime("%Y-%m")
        for month, count in chunk["_month"].value_counts(dropna=True).items():
            monthly_rows[str(month)] = monthly_rows.get(str(month), 0) + int(count)
        for sid, group in chunk.groupby("station_id", sort=False, dropna=True):
            sid = int(sid)
            entry = station_rows.setdefault(sid, {"rows": 0, "pm25_hours": 0, "city": "", "state": ""})
            entry["rows"] += len(group)
            entry["pm25_hours"] += int(group["pm25"].notna().sum())
            if not entry["city"]:
                vals = group["city"].dropna()
                entry["city"] = str(vals.iloc[0]) if not vals.empty else ""
            if not entry["state"]:
                vals = group["state"].dropna()
                entry["state"] = str(vals.iloc[0]) if not vals.empty else ""
        del chunk, batch
    for item in station_rows.values():
        item["pm25_pct"] = 100.0 * item["pm25_hours"] / item["rows"] if item["rows"] else 0.0
    groups: dict[str, set[int]] = {}
    for sid, item in station_rows.items():
        label = item["state"] or item["city"] or "Unknown"
        groups.setdefault(label, set()).add(sid)
    group_rows = sorted(((name, len(ids)) for name, ids in groups.items()), key=lambda x: (-x[1], x[0]))
    under_1000 = sorted((sid, x["rows"]) for sid, x in station_rows.items() if x["rows"] < 1000)
    failed = _read_failed()
    size_mb = OUTPUT.stat().st_size / (1024 * 1024)
    monthly = "\n".join(f"| {month} | {count} |" for month, count in sorted(monthly_rows.items()))
    place_rows = "\n".join(f"| {name} | {count} |" for name, count in group_rows)
    station_pct = "\n".join(f"| {sid} | {item['city'] or '—'} | {item['state'] or '—'} | {item['rows']} | {item['pm25_pct']:.1f}% |"
                             for sid, item in sorted(station_rows.items()))
    failed_rows = "\n".join(f"| {item.get('location_id')} | {item.get('station_name','')} | {item.get('error','')} |"
                            for item in failed) or "| — | — | No failed locations recorded |"
    report = f"""# India OpenAQ dataset report

- Shape: {total_rows:,} rows × 16 columns
- Date range (UTC): {min_time} to {max_time}
- Stations with rows: {len(station_rows)}
- Parquet file size: {size_mb:.2f} MiB (`{OUTPUT.relative_to(ROOT)}`)
- Failed locations currently recorded: {len(failed)}

## Stations per state or city

Grouping uses state when available, otherwise city/locality; OpenAQ location metadata may omit both.

| State/city | Stations |
|---|---:|
{place_rows}

## Rows per month

| Month UTC | Rows |
|---|---:|
{monthly}

## PM2.5 reporting share per station

Percent is non-null PM2.5 hours divided by that station's stored hourly rows.

| Station ID | City | State | Rows | PM2.5 hours |
|---:|---|---|---:|---:|
{station_pct}

## Stations under 1,000 rows

Count: {len(under_1000)}. IDs and row counts: {', '.join(f'{sid} ({count})' for sid, count in under_1000) if under_1000 else 'None'}.

## Failed locations

| Location ID | Name | Failure |
|---:|---|---|
{failed_rows}

Hourly values are arithmetic means of available raw archive readings for that UTC hour and parameter. Per-parameter `<name>_count` columns in each location shard preserve contributing raw reading counts; aggregate parquet holds the requested modeling columns. No missing values were filled.
"""
    REPORT.write_text(report, encoding="utf-8")
    print(f"Aggregate shape=({total_rows}, 16), stations={len(station_rows)}, range={min_time}..{max_time}", flush=True)
    print(f"Saved {OUTPUT} ({size_mb:.2f} MiB)", flush=True)
    print(f"Saved {REPORT}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Aggregation stopped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
