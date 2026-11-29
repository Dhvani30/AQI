"""Build bounded, complete 24+24 hour India forecasting windows; never imputes."""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "ml" / "india_config.json"
INPUT_DIR = ROOT / "data" / "india" / "clean"
OUTPUT_DIR = ROOT / "data" / "india" / "seq"
SCALER_PATH = ROOT / "ml" / "outputs" / "india_scalers.json"
REPORT_PATH = ROOT / "ml" / "outputs" / "reports" / "india_windows_report.md"
CHUNK_WINDOWS = 2048


def load_config() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    for key in ("input_steps", "target_steps", "target_column", "splits", "seed", "feature_sets"):
        if key not in config:
            raise ValueError(f"Missing config key: {key}")
    for split, spec in config["splits"].items():
        if not {"start_utc", "end_utc", "stride", "max_windows"}.issubset(spec):
            raise ValueError(f"Split {split} needs start_utc, end_utc, stride, max_windows")
        if spec["stride"] < 1 or spec["max_windows"] < 0:
            raise ValueError(f"Invalid stride or cap for {split}")
    if "A" not in config["feature_sets"] or "B" not in config["feature_sets"]:
        raise ValueError("Feature sets A and B must be configured")
    return config


def split_bounds(config: dict) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    result = {}
    for name, spec in config["splits"].items():
        start = pd.Timestamp(spec["start_utc"], tz="UTC").normalize()
        end_date = pd.Timestamp(spec["end_utc"], tz="UTC").normalize()
        end = end_date + pd.Timedelta(hours=23)
        if end < start:
            raise ValueError(f"Split {name} ends before it starts")
        result[name] = (start, end)
    expected_gap = int(config.get("gap_hours_before_eval_splits", 24))
    ordered = list(result)
    for previous, current in zip(ordered, ordered[1:]):
        if current in {"val", "test"}:
            gap_hours = int((result[current][0] - result[previous][1]) / pd.Timedelta(hours=1)) - 1
            if gap_hours != expected_gap:
                raise ValueError(f"Configured gap before {current} is {gap_hours} hours; expected {expected_gap}")
    return result


def station_frame(path: Path, target: str) -> tuple[pd.DataFrame, np.ndarray, pd.DatetimeIndex, str]:
    frame = pd.read_parquet(path)
    if "timestamp" not in frame or target not in frame:
        raise ValueError(f"{path} must contain timestamp and {target}")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp", kind="stable")
    if frame.empty:
        return frame, np.empty(0), pd.DatetimeIndex([], tz="UTC"), "Unknown"
    city_values = frame["city"].dropna() if "city" in frame else pd.Series(dtype=object)
    city = str(city_values.iloc[0]) if len(city_values) and str(city_values.iloc[0]).strip() else "Unknown"
    # The cleaner emits one value per hour. This also makes a missing timestamp
    # explicit if an input partition was edited after cleaning.
    frame = frame.drop_duplicates("timestamp", keep="first").set_index("timestamp")
    times = pd.date_range(frame.index.min(), frame.index.max(), freq="h", tz="UTC", name="timestamp")
    frame = frame.reindex(times)
    aqi = pd.to_numeric(frame[target], errors="coerce").to_numpy(dtype=np.float64)
    return frame, aqi, times, city


def feature_matrix(frame: pd.DataFrame, times: pd.DatetimeIndex, names: list[str], target: str) -> np.ndarray:
    values: dict[str, np.ndarray] = {}
    aqi = pd.to_numeric(frame[target], errors="coerce").to_numpy(dtype=np.float64)
    values[target] = aqi
    hour = times.hour.to_numpy(dtype=np.float64)
    month = times.month.to_numpy(dtype=np.float64)
    values["hour_sin"] = np.sin(2 * np.pi * hour / 24.0)
    values["hour_cos"] = np.cos(2 * np.pi * hour / 24.0)
    values["month_sin"] = np.sin(2 * np.pi * (month - 1) / 12.0)
    values["month_cos"] = np.cos(2 * np.pi * (month - 1) / 12.0)
    for name in names:
        if name in values:
            continue
        if name in frame:
            values[name] = pd.to_numeric(frame[name], errors="coerce").to_numpy(dtype=np.float64)
        else:
            values[name] = np.full(len(frame), np.nan, dtype=np.float64)
    return np.column_stack([values[name] for name in names])


def station_candidates(
    frame: pd.DataFrame,
    aqi: np.ndarray,
    times: pd.DatetimeIndex,
    config: dict,
    bounds: dict[str, tuple[pd.Timestamp, pd.Timestamp]],
) -> tuple[np.ndarray, dict[str, dict[str, np.ndarray]]]:
    n = len(times)
    input_steps, target_steps = int(config["input_steps"]), int(config["target_steps"])
    last_start = n - input_steps - target_steps
    all_candidates: dict[str, dict[str, np.ndarray]] = {
        feature: {split: np.empty(0, dtype=np.int64) for split in config["splits"]}
        for feature in config["feature_sets"]
    }
    if last_start < 0:
        return np.arange(0, dtype=np.int64), all_candidates
    starts_by_split = {
        split: np.arange(0, last_start + 1, int(spec["stride"]), dtype=np.int64)
        for split, spec in config["splits"].items()
    }
    bad_target = (~np.isfinite(aqi)).astype(np.int64)
    target_prefix = np.concatenate(([0], np.cumsum(bad_target)))
    # Target hours are [start + input_steps, start + input_steps + target_steps).
    target_ok = {
        split: (target_prefix[starts + input_steps + target_steps] - target_prefix[starts + input_steps]) == 0
        for split, starts in starts_by_split.items()
    }
    start_times = times
    target_last_positions = np.arange(n, dtype=np.int64)
    for feature_name, feature_names in config["feature_sets"].items():
        x_values = feature_matrix(frame, times, feature_names, config["target_column"])
        bad_input = (~np.isfinite(x_values)).any(axis=1).astype(np.int64)
        input_prefix = np.concatenate(([0], np.cumsum(bad_input)))
        for split, starts in starts_by_split.items():
            start_bound, end_bound = bounds[split]
            inside = (start_times[starts] >= start_bound) & (
                start_times[starts + input_steps + target_steps - 1] <= end_bound
            )
            input_ok = (input_prefix[starts + input_steps] - input_prefix[starts]) == 0
            valid = inside & input_ok & target_ok[split]
            all_candidates[feature_name][split] = starts[valid]
        del x_values
    return np.arange(n, dtype=np.int64), all_candidates


def allocate_quotas(cap: int, station_counts: dict[int, int]) -> dict[int, int]:
    """Water-fill an equal per-station quota, redistributing capped remainder."""
    quotas = {sid: 0 for sid in station_counts}
    remaining = min(int(cap), sum(station_counts.values()))
    active = sorted(sid for sid, count in station_counts.items() if count > 0)
    while remaining and active:
        share, extra = divmod(remaining, len(active))
        next_active = []
        allocated = 0
        for index, sid in enumerate(active):
            room = station_counts[sid] - quotas[sid]
            desired = share + (1 if index < extra else 0)
            take = min(room, desired)
            quotas[sid] += take
            allocated += take
            if quotas[sid] < station_counts[sid]:
                next_active.append(sid)
        remaining -= allocated
        active = next_active
    return quotas


def rng_for(seed: int, feature_index: int, split_index: int, station_id: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence([int(seed), feature_index, split_index, int(station_id)]))


def select_starts(starts: np.ndarray, quota: int, rng: np.random.Generator) -> np.ndarray:
    if len(starts) <= quota:
        return starts
    picks = rng.choice(len(starts), size=quota, replace=False)
    return np.sort(starts[picks])


def output_paths(feature: str, split: str) -> tuple[Path, Path, Path]:
    stem = OUTPUT_DIR / f"{feature}_{split}"
    return Path(f"{stem}_X.npy"), Path(f"{stem}_Y.npy"), Path(f"{stem}_meta.parquet")


def write_empty_meta(path: Path) -> None:
    schema = pa.schema([
        ("station_id", pa.int64()), ("city", pa.string()),
        ("first_target_timestamp", pa.timestamp("ns", tz="UTC")), ("last_input_aqi", pa.float32()),
    ])
    pq.write_table(pa.Table.from_pylist([], schema=schema), path)


def main() -> None:
    config = load_config()
    bounds = split_bounds(config)
    if not INPUT_DIR.exists():
        raise FileNotFoundError(INPUT_DIR)
    files = sorted(INPUT_DIR.glob("station_id=*/part-0.parquet"), key=lambda p: int(p.parent.name.split("=", 1)[1]))
    if not files:
        raise FileNotFoundError(f"No station parquet files under {INPUT_DIR}")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SCALER_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    station_ids = [int(path.parent.name.split("=", 1)[1]) for path in files]
    station_counts = {feature: {split: {} for split in config["splits"]} for feature in config["feature_sets"]}
    station_city: dict[int, str] = {}

    # Pass 1: count valid candidate starts. Only one station is in memory.
    print(f"Counting complete window starts across {len(files)} station files...", flush=True)
    for idx, (sid, path) in enumerate(zip(station_ids, files), start=1):
        frame, aqi, times, city = station_frame(path, config["target_column"])
        station_city[sid] = city
        _, candidates = station_candidates(frame, aqi, times, config, bounds)
        for feature in config["feature_sets"]:
            for split in config["splits"]:
                station_counts[feature][split][sid] = len(candidates[feature][split])
        if idx % 100 == 0 or idx == len(files):
            print(f"  counted {idx}/{len(files)} stations", flush=True)
        del frame, aqi, times, candidates

    quotas: dict[str, dict[str, dict[int, int]]] = {}
    total_selected: dict[str, dict[str, int]] = {}
    for feature in config["feature_sets"]:
        quotas[feature] = {}
        total_selected[feature] = {}
        for split, spec in config["splits"].items():
            quotas[feature][split] = allocate_quotas(spec["max_windows"], station_counts[feature][split])
            total_selected[feature][split] = sum(quotas[feature][split].values())

    arrays: dict[str, dict[str, tuple[np.memmap, np.memmap, pq.ParquetWriter, int]]] = {}
    cursors = {feature: {split: 0 for split in config["splits"]} for feature in config["feature_sets"]}
    metadata_writers = {}
    for feature, names in config["feature_sets"].items():
        arrays[feature] = {}
        for split in config["splits"]:
            x_path, y_path, meta_path = output_paths(feature, split)
            count = total_selected[feature][split]
            x_map = np.lib.format.open_memmap(x_path, mode="w+", dtype=np.float32,
                                              shape=(count, int(config["input_steps"]), len(names)))
            y_map = np.lib.format.open_memmap(y_path, mode="w+", dtype=np.float32,
                                              shape=(count, int(config["target_steps"])))
            meta_schema = pa.schema([
                ("station_id", pa.int64()), ("city", pa.string()),
                ("first_target_timestamp", pa.timestamp("ns", tz="UTC")), ("last_input_aqi", pa.float32()),
            ])
            writer = pq.ParquetWriter(meta_path, meta_schema, compression="zstd")
            arrays[feature][split] = (x_map, y_map, writer, count)

    # Pass 2: sample within per-station quotas and stream directly to .npy maps.
    print("Writing sampled windows and metadata...", flush=True)
    feature_indices = {name: i for i, name in enumerate(config["feature_sets"])}
    split_indices = {name: i for i, name in enumerate(config["splits"])}
    monthly: dict[str, dict[str, Counter[str]]] = {
        feature: {split: Counter() for split in config["splits"]} for feature in config["feature_sets"]
    }
    report_stats = {
        feature: {split: {"aqi_sum": 0.0, "aqi_count": 0, "stations": set(), "cities": set()}
                  for split in config["splits"]} for feature in config["feature_sets"]
    }
    scaler_acc = {
        feature: {"sum": np.zeros(len(names), dtype=np.float64), "sumsq": np.zeros(len(names), dtype=np.float64),
                  "values": 0, "delta_sum": 0.0, "delta_sumsq": 0.0, "delta_values": 0}
        for feature, names in config["feature_sets"].items()
    }
    for idx, (sid, path) in enumerate(zip(station_ids, files), start=1):
        frame, aqi, times, city = station_frame(path, config["target_column"])
        _, candidates = station_candidates(frame, aqi, times, config, bounds)
        for feature, names in config["feature_sets"].items():
            x_all = feature_matrix(frame, times, names, config["target_column"])
            for split, spec in config["splits"].items():
                quota = quotas[feature][split].get(sid, 0)
                if quota <= 0:
                    continue
                starts = candidates[feature][split]
                rng = rng_for(config["seed"], feature_indices[feature], split_indices[split], sid)
                chosen = select_starts(starts, quota, rng)
                x_map, y_map, writer, _ = arrays[feature][split]
                cursor = cursors[feature][split]
                for left in range(0, len(chosen), CHUNK_WINDOWS):
                    batch_starts = chosen[left:left + CHUNK_WINDOWS]
                    offsets = batch_starts[:, None] + np.arange(int(config["input_steps"]))
                    target_offsets = batch_starts[:, None] + int(config["input_steps"]) + np.arange(int(config["target_steps"]))
                    xb = x_all[offsets].astype(np.float32, copy=False)
                    yb = aqi[target_offsets].astype(np.float32, copy=False)
                    stop = cursor + len(batch_starts)
                    x_map[cursor:stop] = xb
                    y_map[cursor:stop] = yb
                    last_aqi = aqi[batch_starts + int(config["input_steps"]) - 1].astype(np.float32)
                    first_targets = times[batch_starts + int(config["input_steps"])].to_numpy()
                    metadata = pa.Table.from_pydict({
                        "station_id": pa.array(np.full(len(batch_starts), sid, dtype=np.int64), type=pa.int64()),
                        "city": pa.array([city] * len(batch_starts), type=pa.string()),
                        "first_target_timestamp": pa.array(first_targets, type=pa.timestamp("ns", tz="UTC")),
                        "last_input_aqi": pa.array(last_aqi, type=pa.float32()),
                    }, schema=writer.schema)
                    writer.write_table(metadata)
                    cursors[feature][split] = stop
                    month_labels = pd.DatetimeIndex(first_targets).strftime("%Y-%m")
                    monthly[feature][split].update(month_labels)
                    stats = report_stats[feature][split]
                    stats["stations"].add(sid)
                    stats["cities"].add(city)
                    stats["aqi_sum"] += float(yb.sum(dtype=np.float64))
                    stats["aqi_count"] += int(yb.size)
                    if split == "train":
                        acc = scaler_acc[feature]
                        x64, delta = xb.astype(np.float64), yb.astype(np.float64) - last_aqi.astype(np.float64)[:, None]
                        acc["sum"] += x64.sum(axis=(0, 1))
                        acc["sumsq"] += np.square(x64).sum(axis=(0, 1))
                        acc["values"] += int(x64.shape[0] * x64.shape[1])
                        acc["delta_sum"] += float(delta.sum(dtype=np.float64))
                        acc["delta_sumsq"] += float(np.square(delta).sum(dtype=np.float64))
                        acc["delta_values"] += int(delta.size)
                    cursor = stop
            del x_all
        if idx % 100 == 0 or idx == len(files):
            print(f"  wrote {idx}/{len(files)} stations", flush=True)
        del frame, aqi, times, candidates

    for feature in arrays:
        for split, (x_map, y_map, writer, expected) in arrays[feature].items():
            if cursors[feature][split] != expected:
                raise RuntimeError(f"Wrote {cursors[feature][split]} of {expected} {feature}/{split} windows")
            x_map.flush(); y_map.flush(); writer.close()
            if expected == 0:
                # open_memmap supports zero length arrays; retain valid .npy headers.
                pass

    scaler_json = {
        "computed_from": "selected TRAIN windows only; population standard deviation (ddof=0)",
        "arrays_are_scaled": False,
        "delta_target": "each future AQI target minus last_input_aqi, pooled over all train windows and horizons",
        "feature_sets": {},
    }
    for feature, names in config["feature_sets"].items():
        acc = scaler_acc[feature]
        if not acc["values"] or not acc["delta_values"]:
            raise ValueError(f"Feature set {feature} has no selected train windows for scaler calculation")
        means = acc["sum"] / acc["values"]
        variances = np.maximum(acc["sumsq"] / acc["values"] - means * means, 0.0)
        delta_mean = acc["delta_sum"] / acc["delta_values"]
        delta_var = max(acc["delta_sumsq"] / acc["delta_values"] - delta_mean * delta_mean, 0.0)
        scaler_json["feature_sets"][feature] = {
            "feature_names": names,
            "feature_mean": means.tolist(),
            "feature_std": np.sqrt(variances).tolist(),
            "feature_values": int(acc["values"]),
            "delta_target_mean": float(delta_mean),
            "delta_target_std": float(math.sqrt(delta_var)),
            "delta_target_values": int(acc["delta_values"]),
        }
    SCALER_PATH.write_text(json.dumps(scaler_json, indent=2) + "\n", encoding="utf-8")

    # Report candidate and retained counts, split composition, monthly windows,
    # and AQI means across target values (h1..h24) in saved windows.
    report = [
        "# India forecasting windows report", "",
        f"Input: `{INPUT_DIR.relative_to(ROOT)}` ({len(files)} station parquet files). Windows with any missing required input or target values were discarded; no values were filled.",
        f"Input/target lengths: {config['input_steps']} / {config['target_steps']} hours. Arrays are raw float32 and are not scaled.", "",
        "## Split windows and coverage", "", "| Feature set | Split | Candidate windows | Saved windows | Stations | Cities | Mean target AQI | B loss vs A |", "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for feature in config["feature_sets"]:
        for split, spec in config["splits"].items():
            stats = report_stats[feature][split]
            cand = sum(station_counts[feature][split].values())
            saved = total_selected[feature][split]
            mean_aqi = stats["aqi_sum"] / stats["aqi_count"] if stats["aqi_count"] else float("nan")
            if feature == "B":
                a_count = sum(station_counts["A"][split].values())
                b_loss = (a_count - cand) / a_count if a_count else 0.0
                loss = f"{100*b_loss:.2f}%"
            else:
                loss = "—"
            report.append(f"| {feature} | {split} | {cand:,} | {saved:,} | {len(stats['stations']):,} | {len(stats['cities']):,} | {mean_aqi:.3f} | {loss} |" if math.isfinite(mean_aqi) else f"| {feature} | {split} | {cand:,} | {saved:,} | {len(stats['stations']):,} | {len(stats['cities']):,} | — | {loss} |")
    report += ["", "Candidate counts are complete, stride-aligned windows before caps. B loss is (A candidates − B candidates) / A candidates, before caps; it measures windows lost because temperature or humidity is missing.", "", "## Windows by first target month", ""]
    for feature in config["feature_sets"]:
        report += [f"### Feature set {feature}", "", "| Split | Month (UTC) | Windows |", "|---|---|---:|"]
        for split in config["splits"]:
            for month, count in sorted(monthly[feature][split].items()):
                report.append(f"| {split} | {month} | {count:,} |")
    report += ["", "## Split date bounds", "", "All 24 input hours and all 24 target hours must be inside the split, inclusive in UTC.", ""]
    for split, (start, end) in bounds.items():
        report.append(f"- {split}: {start.isoformat()} through {end.isoformat()}; stride {config['splits'][split]['stride']}; cap {config['splits'][split]['max_windows']:,}.")
    report += ["", "When a candidate split exceeded its cap, each station received an equal quota with unused quota redistributed to stations with remaining candidates. Sampling within station used the configured seed.", f"", f"Scaler statistics are in `{SCALER_PATH.relative_to(ROOT)}` and were calculated from retained training windows only. `last_input_aqi` is stored in each metadata file; delta targets are future AQI minus that value.", ""]
    REPORT_PATH.write_text("\n".join(report), encoding="utf-8")

    display_report = "\n".join(report).replace("−", "-").replace("—", "-")
    encoding = sys.stdout.encoding or "utf-8"
    print(display_report.encode(encoding, errors="replace").decode(encoding), flush=True)
    print("\nSaved arrays:", flush=True)
    for feature in config["feature_sets"]:
        for split in config["splits"]:
            print(f"{feature}/{split}: {total_selected[feature][split]:,} windows", flush=True)
    print(f"Scalers: {SCALER_PATH.relative_to(ROOT)}; report: {REPORT_PATH.relative_to(ROOT)}", flush=True)
    print("No training performed. Stopping.", flush=True)


if __name__ == "__main__":
    main()
