"""Clean India hourly observations in bounded batches and emit station files.

Run from any directory with ``python ml/13_clean_india.py``. Input is streamed
from ``data/india/india_hourly.parquet``; only one station is materialized at a
time after staging its rows on disk.
"""
from __future__ import annotations

import gc
import importlib.util
import math
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data" / "india" / "india_hourly.parquet"
OUTPUT = ROOT / "data" / "india" / "clean"
REPORT = ROOT / "ml" / "outputs" / "reports" / "india_cleaning_report.md"
STATION_TABLE = ROOT / "data" / "india" / "station_table.csv"
CUTOFF = pd.Timestamp("2025-02-01", tz="UTC")
BATCH_SIZE = 500_000


def load_aqi_function():
    path = Path(__file__).with_name("01_add_aqi_pm25.py")
    spec = importlib.util.spec_from_file_location("india_epa_aqi", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module.pm25_to_aqi


def parse_place(name) -> tuple[str, str]:
    if not isinstance(name, str) or " - " not in name:
        return "Unknown", "Unknown"
    prefix, agency = name.rsplit(" - ", 1)
    if "," not in prefix or not agency.strip():
        return "Unknown", "Unknown"
    city = prefix.rsplit(",", 1)[1].strip()
    if not city:
        return "Unknown", "Unknown"
    return city, agency.strip()


def as_float(frame: pd.DataFrame, col: str) -> pd.Series:
    if col not in frame:
        return pd.Series(np.nan, index=frame.index, dtype="float64")
    return pd.to_numeric(frame[col], errors="coerce")


def invalidate(frame: pd.DataFrame) -> None:
    for col in ("pm25", "pm10", "no2", "o3", "co"):
        if col in frame:
            s = as_float(frame, col)
            frame[col] = s.mask(s < 0)
    pm = as_float(frame, "pm25")
    frame["pm25"] = pm.mask(pm > 500)
    if "humidity" in frame:
        s = as_float(frame, "humidity")
        frame["humidity"] = s.mask((s < 0) | (s > 100))
    if "temperature" in frame:
        s = as_float(frame, "temperature")
        frame["temperature"] = s.mask((s < -10) | (s > 55))


def mark_stuck(frame: pd.DataFrame) -> int:
    """Mark every observation in exact-value hourly runs of length >= 48."""
    if frame.empty or "pm25" not in frame:
        return 0
    vals = frame["pm25"]
    valid = vals.notna()
    same = vals.eq(vals.shift()) & valid & valid.shift(fill_value=False)
    consecutive = frame["timestamp"].diff().eq(pd.Timedelta(hours=1))
    start = ~(same & consecutive)
    run_id = start.cumsum()
    lengths = valid.groupby(run_id, sort=False).transform("sum")
    bad = valid & lengths.ge(48)
    count = int(bad.sum())
    frame.loc[bad, "pm25"] = np.nan
    return count


def pct(n, d):
    return 100.0 * n / d if d else 0.0


def main() -> None:
    if not INPUT.exists():
        raise FileNotFoundError(INPUT)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    STATION_TABLE.parent.mkdir(parents=True, exist_ok=True)
    # Re-runs replace only this generated output directory.
    for child in OUTPUT.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()

    parquet = pq.ParquetFile(INPUT)
    columns = parquet.schema_arrow.names
    required = {"timestamp", "station_id", "station_name", "pm25"}
    missing = required - set(columns)
    if missing:
        raise ValueError(f"Input lacks required columns: {sorted(missing)}")
    keep = [c for c in columns if c != "wind_speed"]
    wanted = list(dict.fromkeys(keep + ["timestamp", "station_id", "station_name", "latitude", "longitude", "pm25", "temperature", "humidity"]))
    wanted = [c for c in wanted if c in columns]

    original_rows = parquet.metadata.num_rows
    after_cutoff = 0
    source_stations: set = set()
    pre_stats: dict[object, dict] = {}
    city_station: dict[str, set] = defaultdict(set)
    agency_station: dict[str, set] = defaultdict(set)
    temp_root = Path(tempfile.mkdtemp(prefix="india_clean_stage_", dir=OUTPUT.parent))
    writers: dict[object, pq.ParquetWriter] = {}
    schemas: dict[object, pa.Schema] = {}
    try:
        for batch in parquet.iter_batches(batch_size=BATCH_SIZE, columns=wanted):
            frame = batch.to_pandas()
            source_stations.update(frame["station_id"].dropna().unique().tolist())
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
            frame = frame.loc[frame["timestamp"].ge(CUTOFF)].copy()
            if frame.empty:
                del frame, batch
                continue
            after_cutoff += len(frame)
            for sid, g in frame.groupby("station_id", sort=False, dropna=True):
                s = pre_stats.setdefault(sid, {"rows": 0, "pm_valid": 0, "pm_gt500": 0, "station_name": None, "latitude": np.nan, "longitude": np.nan})
                s["rows"] += len(g)
                pm = as_float(g, "pm25")
                s["pm_valid"] += int(pm.notna().sum())
                s["pm_gt500"] += int(pm.gt(500).sum())
                if s["station_name"] is None:
                    nonnull = g["station_name"].dropna()
                    s["station_name"] = str(nonnull.iloc[0]) if len(nonnull) else ""
                    for col in ("latitude", "longitude"):
                        if col in g:
                            val = g[col].dropna()
                            if len(val):
                                s[col] = val.iloc[0]
                    city, agency = parse_place(s["station_name"])
                    s["city"], s["agency"] = city, agency
                    city_station[city].add(sid)
                    agency_station[agency].add(sid)
                part = g.copy()
                city, agency = parse_place(s["station_name"])
                part["city"], part["agency"] = city, agency
                part = part.drop(columns=["wind_speed"], errors="ignore")
                table = pa.Table.from_pandas(part, preserve_index=False)
                if sid not in writers:
                    stage = temp_root / f"{sid}.parquet"
                    writers[sid] = pq.ParquetWriter(stage, table.schema, compression="zstd")
                    schemas[sid] = table.schema
                # Cast subsequent chunks to the station's first batch schema.
                table = table.cast(schemas[sid], safe=False)
                writers[sid].write_table(table)
                del table, part
            del frame, batch
        for writer in writers.values():
            writer.close()
        writers.clear()

        # Ordered exclusions. Rule 3 coverage is measured after validation and
        # stuck-run removal, over the station's post-cutoff source rows.
        excluded: dict[str, list[tuple[object, str]]] = {"few_rows": [], "high_pm": [], "low_coverage": []}
        candidates = set(pre_stats)
        for sid in sorted(pre_stats, key=str):
            if pre_stats[sid]["rows"] < 1000:
                excluded["few_rows"].append((sid, f"{pre_stats[sid]['rows']} rows"))
                candidates.remove(sid)
        for sid in list(candidates):
            st = pre_stats[sid]
            if st["pm_valid"] and st["pm_gt500"] / st["pm_valid"] > 0.25:
                excluded["high_pm"].append((sid, f"{pct(st['pm_gt500'], st['pm_valid']):.1f}% of original non-null PM2.5 > 500"))
                candidates.remove(sid)

        aqi_func = load_aqi_function()
        station_rows = []
        monthly_rows: Counter[str] = Counter()
        monthly_aqi_sum: Counter[str] = Counter()
        monthly_aqi_n: Counter[str] = Counter()
        stuck_counts: dict[object, int] = {}
        stuck_denominators: dict[object, int] = {}
        final_rows = 0
        for sid in sorted(candidates, key=str):
            stage = temp_root / f"{sid}.parquet"
            frame = pd.read_parquet(stage)
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
            frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp", kind="stable")
            invalidate(frame)
            stuck_denominators[sid] = int(frame["pm25"].notna().sum())
            stuck_count = mark_stuck(frame)
            stuck_counts[sid] = stuck_count
            # Steps 4 and 5 apply before station exclusion rules. Rule 1 and 2
            # are already determined, so their stations are not reindexed or
            # written, but their sensor counts remain in the audit report.
            if sid not in candidates:
                del frame
                continue
            coverage = frame["pm25"].notna().sum() / max(1, len(frame))
            if 1 - coverage > 0.40:
                excluded["low_coverage"].append((sid, f"{100*(1-coverage):.1f}% PM2.5 missing after validation and stuck-run removal"))
                del frame
                continue
            # Collapse duplicate source timestamps before hourly reindexing.
            numeric = [c for c in frame.columns if c not in {"timestamp", "station_id", "station_name", "city", "agency", "state"}]
            agg = {c: "mean" for c in numeric}
            for c in ("station_name", "city", "agency", "state"):
                if c in frame:
                    agg[c] = "first"
            frame = frame.groupby("timestamp", as_index=False, sort=True).agg(agg)
            first, last = frame["timestamp"].iloc[0], frame["timestamp"].iloc[-1]
            frame = frame.set_index("timestamp").reindex(pd.date_range(first, last, freq="h", tz="UTC"))
            frame.index.name = "timestamp"
            # Keep the physical type aligned with Hive's inferred integer type
            # for ``station_id=<id>`` directory names.
            frame["station_id"] = np.int32(sid)
            frame["city"] = pre_stats[sid]["city"]
            frame["agency"] = pre_stats[sid]["agency"]
            frame["aqi_pm25"] = as_float(frame, "pm25").map(aqi_func).astype("float32")
            frame = frame.reset_index()
            # Emit exactly one file in each Hive-style station partition.
            out_dir = OUTPUT / f"station_id={sid}"
            out_dir.mkdir(parents=True, exist_ok=True)
            pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), out_dir / "part-0.parquet", compression="zstd")
            final_rows += len(frame)
            months = frame["timestamp"].dt.strftime("%Y-%m")
            monthly_rows.update(months.value_counts().to_dict())
            good_aqi = frame.loc[frame["aqi_pm25"].notna(), ["timestamp", "aqi_pm25"]].copy()
            good_aqi["month"] = good_aqi["timestamp"].dt.strftime("%Y-%m")
            for month, values in good_aqi.groupby("month")["aqi_pm25"]:
                monthly_aqi_sum[month] += float(values.sum())
                monthly_aqi_n[month] += len(values)
            s = pre_stats[sid]
            station_rows.append({
                "station_id": sid, "station_name": s["station_name"], "city": s["city"], "agency": s["agency"],
                "latitude": s["latitude"], "longitude": s["longitude"], "rows": len(frame),
                "first_timestamp": frame["timestamp"].min().isoformat(), "last_timestamp": frame["timestamp"].max().isoformat(),
                "pm25_present_pct": pct(frame["pm25"].notna().sum(), len(frame)),
                "temperature_present_pct": pct(frame["temperature"].notna().sum(), len(frame)) if "temperature" in frame else 0.0,
                "humidity_present_pct": pct(frame["humidity"].notna().sum(), len(frame)) if "humidity" in frame else 0.0,
                "mean_aqi_pm25": frame["aqi_pm25"].mean(), "max_aqi_pm25": frame["aqi_pm25"].max(),
            })
            del frame, good_aqi
            gc.collect()

        for sid in list(candidates):
            if sid in pre_stats and sid not in {r["station_id"] for r in station_rows} and not any(sid == x[0] for x in excluded["low_coverage"]):
                # Can only arise if all timestamps were invalid.
                excluded["low_coverage"].append((sid, "no valid timestamps after cutoff"))

        pd.DataFrame(station_rows, columns=["station_id", "station_name", "city", "agency", "latitude", "longitude", "rows", "first_timestamp", "last_timestamp", "pm25_present_pct", "temperature_present_pct", "humidity_present_pct", "mean_aqi_pm25", "max_aqi_pm25"]).to_csv(STATION_TABLE, index=False)
        city_counts = Counter({city: len(ids) for city, ids in city_station.items()})
        agency_counts = Counter({agency: len(ids) for agency, ids in agency_station.items()})
        stuck_over_20 = []
        for sid, count in stuck_counts.items():
            denom = stuck_denominators.get(sid, 0)
            if denom and count / denom > .20:
                stuck_over_20.append((sid, pre_stats[sid]["station_name"], count, pct(count, denom)))

        def exclusion_block(key):
            items = excluded[key]
            return "\n".join(f"- Station {sid}: {reason}" for sid, reason in sorted(items, key=lambda x: str(x[0]))) or "- None"

        before_stations = len(pre_stats)
        after_stations = len(station_rows)
        before_cut_removed = original_rows - after_cutoff
        removed_by_exclusions = sum(len(v) for v in excluded.values())
        report = [
            "# India hourly cleaning report", "",
            f"Input: `{INPUT.relative_to(ROOT)}` ({original_rows:,} rows). All source batches were limited to {BATCH_SIZE:,} rows; processing after staging materialized one station at a time.", "",
            "## Before and after", "", "| Stage | Rows | Stations |", "|---|---:|---:|",
            f"| Input | {original_rows:,} | {len(source_stations):,} |",
            f"| After timestamp cutoff | {after_cutoff:,} | {before_stations:,} |",
            f"| Final hourly grid | {final_rows:,} | {after_stations:,} |", "",
            f"Rows removed before {CUTOFF.date()}: **{before_cut_removed:,}**.",
            f"Rows excluded with stations by the three rules: **{sum(pre_stats[sid]['rows'] for items in excluded.values() for sid, _ in items):,} source rows** ({removed_by_exclusions} station exclusions; stages are sequential).",
            f"Rule 1 removed {sum(pre_stats[sid]['rows'] for sid, _ in excluded['few_rows']):,} source rows across {len(excluded['few_rows'])} stations; rule 2 removed {sum(pre_stats[sid]['rows'] for sid, _ in excluded['high_pm']):,} across {len(excluded['high_pm'])}; rule 3 removed {sum(pre_stats[sid]['rows'] for sid, _ in excluded['low_coverage']):,} across {len(excluded['low_coverage'])}.",
            "", "## Station exclusion rules", "",
            f"### Fewer than 1,000 post-cutoff rows ({len(excluded['few_rows'])} stations)", exclusion_block("few_rows"), "",
            f"### More than 25% of original non-null PM2.5 above 500 ({len(excluded['high_pm'])} stations)", exclusion_block("high_pm"), "",
            f"### More than 40% PM2.5 missing after validation and stuck-run removal ({len(excluded['low_coverage'])} stations)", exclusion_block("low_coverage"), "",
            "Invalid pollutant values (negative values and PM2.5 above 500), humidity outside 0–100, and temperature outside −10–55 were set to null. Wind speed was dropped. No values were interpolated or filled.", "",
            "## Stuck PM2.5 sensors", "",
            f"Values removed in runs of at least 48 consecutive hourly readings with exactly equal PM2.5: **{sum(stuck_counts.values()):,}**.",
            "Stations with more than 20% of valid PM2.5 readings removed this way:",
            "\n".join(f"- {sid} ({name}): {n:,} values ({share:.1f}%)" for sid, name, n, share in sorted(stuck_over_20, key=lambda x: -x[2])) or "- None", "",
            "Per-station count of PM2.5 values removed (nonzero stations; all others had zero):",
            "\n".join(f"- {sid} ({pre_stats[sid]['station_name']}): {count:,}" for sid, count in sorted(stuck_counts.items(), key=lambda x: str(x[0])) if count) or "- None", "",
            "## Monthly rows and mean AQI", "", "| Month (UTC) | Rows | Mean AQI PM2.5 |", "|---|---:|---:|",
        ]
        for month in sorted(monthly_rows):
            mean = monthly_aqi_sum[month] / monthly_aqi_n[month] if monthly_aqi_n[month] else float("nan")
            report.append(f"| {month} | {monthly_rows[month]:,} | {mean:.2f} |" if math.isfinite(mean) else f"| {month} | {monthly_rows[month]:,} | — |")
        report += ["", "## Stations per city", "", "Top 30 by distinct station count from post-cutoff source metadata:", "", "| City | Stations |", "|---|---:|"]
        report += [f"| {city} | {count} |" for city, count in sorted(city_counts.items(), key=lambda x: (-x[1], x[0]))[:30]]
        report += ["", "## Stations per agency", "", "| Agency | Stations |", "|---|---:|"]
        report += [f"| {agency} | {count} |" for agency, count in sorted(agency_counts.items(), key=lambda x: (-x[1], x[0]))]
        REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
        print(f"Input rows: {original_rows:,}; rows before cutoff removed: {before_cut_removed:,}; rows after cutoff: {after_cutoff:,}")
        print(f"Stations before exclusions: {before_stations}; excluded: {removed_by_exclusions}; final stations: {after_stations}; final hourly rows: {final_rows:,}")
        print(f"Stuck PM2.5 values removed: {sum(stuck_counts.values()):,}; station exclusions: <1000={len(excluded['few_rows'])}, >25% PM2.5>500={len(excluded['high_pm'])}, >40% PM2.5 missing={len(excluded['low_coverage'])}")
        print(f"Saved {OUTPUT}, {STATION_TABLE}, and {REPORT}")
    finally:
        for writer in writers.values():
            writer.close()
        shutil.rmtree(temp_root, ignore_errors=True)
        gc.collect()


if __name__ == "__main__":
    main()
