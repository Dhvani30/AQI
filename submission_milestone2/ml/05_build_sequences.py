"""Build 24-hour train/validation/test sequences; input is train_clean.csv, outputs are feature-set NPZ files, scalers, and sequence configuration."""
from __future__ import annotations

import json
import random
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler


RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

ROOT = Path(__file__).resolve().parents[1]
TRAIN_PATH = ROOT / "data" / "processed" / "train_clean.csv"
SPLIT_FILES = {
    "train": ROOT / "data" / "processed" / "train.csv",
    "val": ROOT / "data" / "processed" / "val.csv",
    "test": ROOT / "data" / "processed" / "test.csv",
}
OUT_DIR = ROOT / "data" / "processed" / "sequences"
SCALER_PATH = ROOT / "ml" / "outputs" / "seq_scalers.joblib"
CONFIG_PATH = ROOT / "ml" / "outputs" / "seq_config.json"

INPUT_STEPS = 24
TARGET_STEPS = 24
FEATURE_SETS = {
    "A": ["aqi_pm25", "hour_sin", "hour_cos", "month_sin", "month_cos"],
    "B": ["aqi_pm25", "hour_sin", "hour_cos", "month_sin", "month_cos", "temperature", "humidity"],
    "C": ["aqi_pm25", "hour_sin", "hour_cos", "month_sin", "month_cos", "temperature", "humidity", "pm10", "no2", "o3", "co"],
}


def progress(message: str) -> None:
    print(f"[05_build_sequences] {message}", flush=True)


def read_split_bounds() -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    bounds: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for split, path in SPLIT_FILES.items():
        if not path.exists():
            raise FileNotFoundError(f"Expected Day 1 split output: {path}")
        timestamps = pd.to_datetime(pd.read_csv(path, usecols=["timestamp"])["timestamp"], errors="coerce", utc=True).dropna()
        if timestamps.empty:
            raise ValueError(f"Saved split has no timestamps: {path}")
        bounds[split] = (timestamps.min(), timestamps.max())
    return bounds


def make_hourly_group(group: pd.DataFrame) -> pd.DataFrame:
    group = group.sort_values("timestamp").drop_duplicates("timestamp", keep="first").set_index("timestamp")
    index = pd.date_range(group.index.min(), group.index.max(), freq="h", tz="UTC", name="timestamp")
    return group.reindex(index)


def features_for(group: pd.DataFrame) -> pd.DataFrame:
    result = pd.DataFrame(index=group.index)
    aqi = pd.to_numeric(group["aqi_pm25"], errors="coerce")
    result["aqi_pm25"] = aqi
    hour = group.index.hour.to_numpy(dtype=float)
    month = group.index.month.to_numpy(dtype=float)
    result["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    result["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    result["month_sin"] = np.sin(2 * np.pi * (month - 1) / 12)
    result["month_cos"] = np.cos(2 * np.pi * (month - 1) / 12)
    for column in ("temperature", "humidity", "pm10", "no2", "o3", "co"):
        if column in group.columns:
            result[column] = pd.to_numeric(group[column], errors="coerce")
        else:
            result[column] = np.nan
    return result


def station_windows(
    station_id: int,
    group: pd.DataFrame,
    feature_names: list[str],
    bounds: dict[str, tuple[pd.Timestamp, pd.Timestamp]],
) -> dict[str, tuple[list[np.ndarray], list[np.ndarray], list[int], list[str]]]:
    features = features_for(group)[feature_names].to_numpy(dtype=np.float64)
    targets = pd.to_numeric(group["aqi_pm25"], errors="coerce").to_numpy(dtype=np.float64)
    times = group.index
    total_windows = max(0, len(group) - INPUT_STEPS - TARGET_STEPS + 1)
    per_split = {name: ([], [], [], []) for name in bounds}
    if total_windows == 0:
        return per_split

    # Sliding windows have shape [window, feature, time]; transpose to [window, time, feature].
    input_windows = np.lib.stride_tricks.sliding_window_view(features, INPUT_STEPS, axis=0)[:total_windows].transpose(0, 2, 1)
    target_windows = np.lib.stride_tricks.sliding_window_view(targets[INPUT_STEPS:], TARGET_STEPS)[:total_windows]
    input_start_times = times[:total_windows]
    target_start_times = times[INPUT_STEPS:INPUT_STEPS + total_windows]
    target_end_times = times[INPUT_STEPS + TARGET_STEPS - 1:INPUT_STEPS + TARGET_STEPS - 1 + total_windows]
    valid = np.isfinite(input_windows).all(axis=(1, 2)) & np.isfinite(target_windows).all(axis=1)

    for split, (start_bound, end_bound) in bounds.items():
        contained = (input_start_times >= start_bound) & (target_end_times <= end_bound)
        selected = np.flatnonzero(valid & contained)
        if not len(selected):
            continue
        x = input_windows[selected].copy()
        y = target_windows[selected].copy()
        target_starts = [target_start_times[i].isoformat() for i in selected]
        split_values = per_split[split]
        split_values[0].extend(x)
        split_values[1].extend(y)
        split_values[2].extend([int(station_id)] * len(selected))
        split_values[3].extend(target_starts)
    return per_split


def pack_split(
    collected: dict[str, tuple[list[np.ndarray], list[np.ndarray], list[int], list[str]]],
    split: str,
    feature_count: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x_parts, y_parts, station_ids, target_starts = collected[split]
    if not x_parts:
        return (
            np.empty((0, INPUT_STEPS, feature_count), dtype=np.float64),
            np.empty((0, TARGET_STEPS), dtype=np.float64),
            np.empty((0,), dtype=np.int64),
            np.empty((0,), dtype="U32"),
        )
    return (
        np.stack(x_parts).astype(np.float64, copy=False),
        np.stack(y_parts).astype(np.float64, copy=False),
        np.asarray(station_ids, dtype=np.int64),
        np.asarray(target_starts, dtype="U32"),
    )


def main() -> None:
    if not TRAIN_PATH.exists():
        raise FileNotFoundError(f"Missing cleaned training input: {TRAIN_PATH}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SCALER_PATH.parent.mkdir(parents=True, exist_ok=True)

    progress("Reading cleaned training schema with pandas")
    data = pd.read_csv(TRAIN_PATH)
    required = {"station_id", "timestamp", "aqi_pm25", "temperature", "humidity", "pm10", "no2", "o3", "co"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Training input is missing required columns: {sorted(missing)}")
    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce", utc=True)
    data = data.dropna(subset=["timestamp", "station_id"]).copy()
    for column in required - {"station_id", "timestamp"}:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    bounds = read_split_bounds()
    bounds_config = {name: {"start_utc": start.isoformat(), "end_utc": end.isoformat()} for name, (start, end) in bounds.items()}
    progress("Loaded saved UTC split ranges from processed train.csv, val.csv, and test.csv")
    for split, values in bounds_config.items():
        progress(f"{split}: {values['start_utc']} through {values['end_utc']}")

    station_groups = []
    for station_id, raw_group in data.groupby("station_id", sort=True):
        group = make_hourly_group(raw_group)
        group["station_id"] = int(station_id)
        station_groups.append((int(station_id), group))
    progress(f"Reindexed {len(station_groups)} stations hourly in UTC; missing values remain NaN")

    all_scalers: dict[str, dict[str, object]] = {}
    counts: dict[str, dict[str, int]] = {}
    missing_counts: dict[str, dict[str, int]] = {}
    for label, feature_names in FEATURE_SETS.items():
        progress(f"Building feature set {label} ({len(feature_names)} features)")
        collected = {split: ([], [], [], []) for split in bounds}
        for station_id, group in station_groups:
            station_result = station_windows(station_id, group, feature_names, bounds)
            for split, station_parts in station_result.items():
                for target_list, source_list in zip(collected[split], station_parts):
                    target_list.extend(source_list)

        arrays = {split: pack_split(collected, split, len(feature_names)) for split in bounds}
        train_x, train_y, _, _ = arrays["train"]
        if len(train_x) == 0:
            raise ValueError(f"Feature set {label} has no complete training sequences")
        feature_scaler = StandardScaler()
        feature_scaler.fit(train_x.reshape(-1, len(feature_names)))
        target_mean = float(train_y.mean())
        target_std = float(train_y.std(ddof=0))
        if not np.isfinite(target_std) or target_std == 0:
            raise ValueError(f"Feature set {label} has invalid or zero training target standard deviation")

        counts[label] = {}
        missing_counts[label] = {}
        for split, (x, y, station_ids, target_starts) in arrays.items():
            counts[label][split] = len(x)
            missing_counts[label][split] = 0
            x_scaled = feature_scaler.transform(x.reshape(-1, len(feature_names))).reshape(x.shape) if len(x) else x
            y_scaled = (y - target_mean) / target_std if len(y) else y
            output_path = OUT_DIR / f"{label}_{split}.npz"
            np.savez_compressed(
                output_path,
                X=x_scaled.astype(np.float32),
                y=y_scaled.astype(np.float32),
                station_id=station_ids,
                target_start_timestamp=target_starts,
            )
            progress(f"Saved {output_path.relative_to(ROOT)}: {len(x):,} windows, X={x_scaled.shape}, y={y_scaled.shape}")

        all_scalers[label] = {
            "feature_columns": feature_names,
            "feature_scaler": feature_scaler,
            "target_mean_aqi": target_mean,
            "target_std_aqi": target_std,
            "target_scaling": "(y - target_mean_aqi) / target_std_aqi; population std (ddof=0)",
            "feature_fit_samples": int(train_x.shape[0] * train_x.shape[1]),
        }

    joblib.dump(all_scalers, SCALER_PATH)
    feature_sets_info = {
        "A": {"features": FEATURE_SETS["A"], "description": "AQI and calendar cycles"},
        "B": {"features": FEATURE_SETS["B"], "description": "A plus temperature and humidity"},
        "C": {"features": FEATURE_SETS["C"], "description": "B plus pollutant co-measurements; research variant, not deployable with the current app WAQI sub-index inputs"},
    }
    recommendation = "B" if counts["B"]["train"] >= 5000 else "A"
    config = {
        "random_seed": RANDOM_SEED,
        "device": "cpu",
        "training_performed": False,
        "input_source": str(TRAIN_PATH.relative_to(ROOT)),
        "input_steps": INPUT_STEPS,
        "target_steps": TARGET_STEPS,
        "target_column": "aqi_pm25",
        "target_horizons": [f"h{h:02d}" for h in range(1, TARGET_STEPS + 1)],
        "gap_policy": "hourly reindex; leave absent values NaN; no interpolation or imputation",
        "split_bounds_read_from": [str(path.relative_to(ROOT)) for path in SPLIT_FILES.values()],
        "split_bounds_utc": bounds_config,
        "feature_sets": feature_sets_info,
        "window_counts": counts,
        "scaler_file": str(SCALER_PATH.relative_to(ROOT)),
        "recommendation_rule": "B when B train windows >= 5000, otherwise A",
        "recommended_feature_set": recommendation,
        "aqi_units": "US EPA PM2.5 AQI index units before target scaling",
        "split_containment": "all 24 input timestamps and all next 24 target timestamps must fall inside the saved split min/max UTC range",
    }
    CONFIG_PATH.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    print("\nSequence window counts by feature set:")
    for label in FEATURE_SETS:
        print(f"{label}: train={counts[label]['train']:,}, val={counts[label]['val']:,}, test={counts[label]['test']:,}")
    print(f"Recommendation by requested threshold: {recommendation} ({counts[recommendation]['train']:,} train windows; B threshold is 5,000).")
    if counts["B"]["train"] < 5000:
        print("B is below 5,000 train windows, so A is recommended by the stated rule.")
    print("No model was trained. All windows with missing input or target values were discarded; no values were filled.")
    progress(f"Saved {SCALER_PATH.relative_to(ROOT)} and {CONFIG_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
