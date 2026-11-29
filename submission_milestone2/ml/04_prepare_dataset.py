"""Build chronological forecasting tables; inputs are cleaned training/live CSVs, outputs are processed splits, scalers, feature metadata, and docs/ml_preprocessing.md."""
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
LIVE_PATH = ROOT / "data" / "processed" / "live_clean.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
OUTPUT_DIR = ROOT / "ml" / "outputs"
DOC_PATH = ROOT / "docs" / "ml_preprocessing.md"
SCALER_PATH = OUTPUT_DIR / "scaler.joblib"
FEATURES_PATH = OUTPUT_DIR / "feature_columns.json"
LIVE_MISSING_PATH = OUTPUT_DIR / "live_missing_features.json"
MULTISTEP_PATH = PROCESSED_DIR / "multistep_targets.csv"
POLLUTANTS = ("pm25", "pm10", "no2", "o3", "co")
AQI_LAGS = (1, 2, 3, 6, 12, 24)
ROLL_WINDOWS = (3, 6, 24)
TARGET_HORIZONS = (1, 3, 6, 24)


def progress(message: str) -> None:
    print(f"[04_prepare_dataset] {message}", flush=True)


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    for path in (TRAIN_PATH, LIVE_PATH):
        if not path.exists():
            raise FileNotFoundError(f"Required cleaned input does not exist: {path}")
    train = pd.read_csv(TRAIN_PATH)
    live = pd.read_csv(LIVE_PATH)
    required_train = {"timestamp", "station_id", "aqi_pm25", *POLLUTANTS}
    required_live = {"timestamp", "location", "aqi"}
    missing_train = required_train - set(train.columns)
    missing_live = required_live - set(live.columns)
    if missing_train or missing_live:
        raise ValueError(f"Unexpected cleaned schemas: training missing {sorted(missing_train)}, live missing {sorted(missing_live)}")
    train["timestamp"] = pd.to_datetime(train["timestamp"], errors="coerce", utc=True)
    live["timestamp"] = pd.to_datetime(live["timestamp"], errors="coerce", utc=True)
    train = train.dropna(subset=["timestamp", "station_id"]).copy()
    live = live.dropna(subset=["timestamp", "location"]).copy()
    return train, live


def reindex_hourly(train: pd.DataFrame) -> pd.DataFrame:
    """Reindex each station on its observed hourly phase; gaps stay NaN."""
    groups: list[pd.DataFrame] = []
    value_columns = [column for column in train.columns if column not in {"timestamp", "station_id"}]
    for station_id, group in train.groupby("station_id", sort=True):
        group = group.sort_values("timestamp").drop_duplicates("timestamp", keep="first").set_index("timestamp")
        index = pd.date_range(group.index.min(), group.index.max(), freq="h", tz="UTC", name="timestamp")
        hourly = group[value_columns].reindex(index)
        hourly.insert(0, "station_id", station_id)
        groups.append(hourly.reset_index())
    result = pd.concat(groups, ignore_index=True).sort_values(["station_id", "timestamp"]).reset_index(drop=True)
    return result


def engineer_features(frame: pd.DataFrame, available_columns: set[str]) -> tuple[pd.DataFrame, list[str]]:
    """Create time-t features and forward targets, independently per station."""
    data = frame.copy().sort_values(["station_id", "timestamp"])
    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce", utc=True)
    data["hour"] = data["timestamp"].dt.hour.astype("float64")
    data["day_of_week"] = data["timestamp"].dt.day_of_week.astype("float64")
    data["month"] = data["timestamp"].dt.month.astype("float64")
    data["hour_sin"] = np.sin(2 * np.pi * data["hour"] / 24)
    data["hour_cos"] = np.cos(2 * np.pi * data["hour"] / 24)
    data["month_sin"] = np.sin(2 * np.pi * (data["month"] - 1) / 12)
    data["month_cos"] = np.cos(2 * np.pi * (data["month"] - 1) / 12)

    feature_columns: list[str] = []
    for lag in AQI_LAGS:
        name = f"aqi_lag_{lag}h"
        data[name] = data.groupby("station_id", sort=False)["aqi_pm25"].shift(lag) if "aqi_pm25" in available_columns else np.nan
        feature_columns.append(name)
    for window in ROLL_WINDOWS:
        group = data.groupby("station_id", sort=False)["aqi_pm25"] if "aqi_pm25" in available_columns else None
        data[f"aqi_rolling_mean_{window}h"] = group.transform(lambda values: values.rolling(window, min_periods=window).mean()) if group is not None else np.nan
        data[f"aqi_rolling_std_{window}h"] = group.transform(lambda values: values.rolling(window, min_periods=window).std()) if group is not None else np.nan
        feature_columns.extend([f"aqi_rolling_mean_{window}h", f"aqi_rolling_std_{window}h"])

    for column in POLLUTANTS:
        if column not in available_columns:
            continue
        data[column] = pd.to_numeric(data[column], errors="coerce")
        feature_columns.append(column)
        for lag in (1, 3):
            name = f"{column}_lag_{lag}h"
            data[name] = data.groupby("station_id", sort=False)[column].shift(lag)
            feature_columns.append(name)

    for column in ("temperature", "humidity", "wind_speed"):
        if column in available_columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")
            feature_columns.append(column)
    feature_columns.extend(["hour", "day_of_week", "month", "hour_sin", "hour_cos", "month_sin", "month_cos"])

    aqi_group = data.groupby("station_id", sort=False)["aqi_pm25"] if "aqi_pm25" in available_columns else None
    for horizon in TARGET_HORIZONS:
        data[f"target_{horizon}h"] = aqi_group.shift(-horizon) if aqi_group is not None else np.nan
    for horizon in range(1, 25):
        data[f"target_h{horizon:02d}"] = aqi_group.shift(-horizon) if aqi_group is not None else np.nan
    data[feature_columns] = data[feature_columns].replace([np.inf, -np.inf], np.nan)
    return data, feature_columns


def chronological_masks(all_timestamps: pd.Series, timestamps: pd.Series) -> tuple[dict[str, pd.Series], dict[str, object]]:
    unique_times = pd.DatetimeIndex(all_timestamps.dropna().drop_duplicates().sort_values())
    if len(unique_times) < 3:
        raise ValueError("Insufficient hourly timestamps to create chronological splits")
    index70 = min(max(int(len(unique_times) * 0.70), 1), len(unique_times) - 2)
    index85 = min(max(int(len(unique_times) * 0.85), index70 + 1), len(unique_times) - 1)
    cut70, cut85 = unique_times[index70], unique_times[index85]
    gap = pd.Timedelta(hours=24)
    masks = {
        "train": timestamps < cut70,
        "val": (timestamps >= cut70 + gap) & (timestamps < cut85),
        "test": timestamps >= cut85 + gap,
    }
    bounds = {"timeline_hours": len(unique_times), "train_end_exclusive": cut70.isoformat(), "validation_start": (cut70 + gap).isoformat(), "validation_end_exclusive": cut85.isoformat(), "test_start": (cut85 + gap).isoformat(), "gap_hours": 24}
    return masks, bounds


def rows_per_station_text(splits: dict[str, pd.DataFrame]) -> str:
    combined = pd.concat([frame.assign(split=name) for name, frame in splits.items()], ignore_index=True)
    counts = combined.groupby(["split", "station_id"], dropna=False).size().unstack("split", fill_value=0)
    for split in ("train", "val", "test"):
        if split not in counts:
            counts[split] = 0
    counts = counts[["train", "val", "test"]]
    return counts.to_string()


def scaler_apply(frame: pd.DataFrame, scaler: StandardScaler, feature_columns: list[str]) -> pd.DataFrame:
    index = {name: i for i, name in enumerate(feature_columns)}
    columns = list(frame.columns)
    positions = [index[name] for name in columns]
    values = (frame.to_numpy(dtype=float) - scaler.mean_[positions]) / scaler.scale_[positions]
    return pd.DataFrame(values, columns=columns, index=frame.index)


def build_live_features(live: pd.DataFrame) -> pd.DataFrame:
    result = live.copy()
    timestamp = result["timestamp"]
    result["hour"] = timestamp.dt.hour.astype(float)
    result["day_of_week"] = timestamp.dt.day_of_week.astype(float)
    result["month"] = timestamp.dt.month.astype(float)
    result["hour_sin"] = np.sin(2 * np.pi * result["hour"] / 24)
    result["hour_cos"] = np.cos(2 * np.pi * result["hour"] / 24)
    result["month_sin"] = np.sin(2 * np.pi * (result["month"] - 1) / 12)
    result["month_cos"] = np.cos(2 * np.pi * (result["month"] - 1) / 12)
    return result


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |" for row in rows]
    return "\n".join(lines)


def main() -> None:
    progress("Reading cleaned training and live CSVs with pandas")
    original, live = load_inputs()
    original_rows = len(original)
    original_stations = original["station_id"].nunique()
    progress(f"Training input: {original_rows:,} rows, {original_stations} stations; live input: {len(live)} rows")
    progress("Reindexing every station to an hourly UTC grid; missing measurements remain NaN")
    hourly = reindex_hourly(original)
    expected_rows = int(sum((group["timestamp"].max() - group["timestamp"].min()).total_seconds() // 3600 + 1 for _, group in original.groupby("station_id")))
    inserted_hours = len(hourly) - original_rows
    engineered, feature_columns = engineer_features(hourly, set(hourly.columns))
    if "wind_speed" in feature_columns:
        progress("wind_speed is included as a training-only feature; it is absent from the live dataset")

    core_targets = [f"target_{hour}h" for hour in TARGET_HORIZONS]
    required_columns = feature_columns + core_targets
    complete_mask = engineered[required_columns].notna().all(axis=1)
    complete_mask &= np.isfinite(engineered[feature_columns].to_numpy(dtype=float)).all(axis=1)
    supervised = engineered.loc[complete_mask].copy()
    if supervised.empty:
        raise ValueError("No rows remain after requiring complete features and all four forecast targets")

    masks, split_bounds = chronological_masks(engineered["timestamp"], supervised["timestamp"])
    split_frames = {name: supervised.loc[mask.loc[supervised.index]].copy() for name, mask in masks.items()}
    if not len(split_frames["train"]):
        raise ValueError("Chronological training split is empty after the required 24-hour gaps and complete-case filtering")
    scaler = StandardScaler()
    scaler.fit(split_frames["train"][feature_columns].to_numpy(dtype=float))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(scaler, SCALER_PATH)
    FEATURES_PATH.write_text(json.dumps(feature_columns, indent=2) + "\n", encoding="utf-8")

    # Keep labels and identifying time/station columns untouched; scale features only.
    metadata_columns = [column for column in ("timestamp", "station_id", "station_name") if column in supervised.columns]
    unscaled_train = split_frames["train"][metadata_columns + core_targets + feature_columns].copy()
    unscaled_train["timestamp"] = unscaled_train["timestamp"].map(lambda value: value.isoformat())
    unscaled_train.to_csv(PROCESSED_DIR / "train_unscaled.csv", index=False)
    for name, frame in split_frames.items():
        scaled_features = scaler.transform(frame[feature_columns].to_numpy(dtype=float))
        output = frame[metadata_columns + core_targets].copy()
        output["timestamp"] = output["timestamp"].map(lambda value: value.isoformat())
        for index, column in enumerate(feature_columns):
            output[column] = scaled_features[:, index]
        output.to_csv(PROCESSED_DIR / f"{name}.csv", index=False)

    multi_columns = ["timestamp", "station_id", *[f"target_h{hour:02d}" for hour in range(1, 25)]]
    multi = engineered[multi_columns].copy()
    multi["timestamp"] = multi["timestamp"].map(lambda value: value.isoformat())
    multi.to_csv(MULTISTEP_PATH, index=False)

    # Live data is never fitted or used for target construction. Only identical
    # feature names present in the live source are transformed with train stats.
    live_features = build_live_features(live)
    live_available = [column for column in feature_columns if column in live_features.columns and column in {"temperature", "humidity", "hour", "day_of_week", "month", "hour_sin", "hour_cos", "month_sin", "month_cos"}]
    missing_live = [column for column in feature_columns if column not in live_available]
    live_scaled = scaler_apply(live_features[live_available].astype(float), scaler, feature_columns) if live_available else pd.DataFrame(index=live_features.index)
    live_output_columns = [column for column in ("timestamp", "location", "aqi") if column in live_features.columns]
    live_output = live_features[live_output_columns].copy()
    live_output["timestamp"] = live_output["timestamp"].map(lambda value: value.isoformat())
    for column in live_available:
        live_output[column] = live_scaled[column]
    live_output.to_csv(PROCESSED_DIR / "live_test.csv", index=False)
    LIVE_MISSING_PATH.write_text(json.dumps(missing_live, indent=2) + "\n", encoding="utf-8")

    per_horizon = {hour: int(engineered[f"target_{hour}h"].notna().sum()) for hour in TARGET_HORIZONS}
    feature_complete = engineered[feature_columns].notna().all(axis=1) & np.isfinite(engineered[feature_columns].to_numpy(dtype=float)).all(axis=1)
    usable_horizon_rows = {hour: int((feature_complete & engineered[f"target_{hour}h"].notna()).sum()) for hour in TARGET_HORIZONS}
    multi_counts = {hour: int(engineered[f"target_h{hour:02d}"].notna().sum()) for hour in range(1, 25)}
    multi_complete_rows = int(engineered[[f"target_h{hour:02d}" for hour in range(1, 25)]].notna().all(axis=1).sum())
    split_rows = {name: len(frame) for name, frame in split_frames.items()}
    split_aqi_means = {name: float(frame["target_1h"].mean()) for name, frame in split_frames.items()}
    progress(f"Hourly grid rows: {len(hourly):,}; inserted missing hour rows: {inserted_hours:,} (expected grid size {expected_rows:,})")
    progress(f"Complete-case rows with all features and 1h/3h/6h/24h targets: {len(supervised):,}")
    progress("Rows per split: " + ", ".join(f"{name}={count:,}" for name, count in split_rows.items()))
    progress("Mean target_1h AQI units per split: " + ", ".join(f"{name}={mean:.2f}" for name, mean in split_aqi_means.items()))
    for name, count in split_rows.items():
        if count < 500:
            progress(f"WARNING: {name} split contains fewer than 500 rows ({count})")
    progress("Rows with available direct targets: " + ", ".join(f"{hour}h={count:,}" for hour, count in per_horizon.items()))
    progress("Usable rows after complete feature requirements: " + ", ".join(f"{hour}h={count:,}" for hour, count in usable_horizon_rows.items()))
    progress(f"WARNING: 3h, 6h, and 24h targets have fewer usable rows than 1h after feature requirements; counts above are computed from observed values without gap filling.")
    progress(f"Rows with all 24 future targets available: {multi_complete_rows:,}")
    progress(f"Live transformed features: {len(live_available)}; missing training features: {len(missing_live)}; live rows: {len(live_output)}")
    progress("Rows per split and station (complete-case rows):\n" + rows_per_station_text(split_frames))

    split_rows_md = [[name, len(frame), frame["timestamp"].min().isoformat() if len(frame) else "none", frame["timestamp"].max().isoformat() if len(frame) else "none"] for name, frame in split_frames.items()]
    target_rows_md = [[f"{hour}h", per_horizon[hour], multi_counts[hour] if hour <= 24 else 0] for hour in TARGET_HORIZONS]
    station_counts = original.groupby("station_id").size()
    aqi_valid = int(original["aqi_pm25"].notna().sum())
    missing_inputs = original[list(POLLUTANTS) + [column for column in ("temperature", "humidity", "wind_speed") if column in original.columns]].isna().sum()
    text = [
        "# ML preprocessing and dataset preparation", "",
        "## Objective", "",
        "Prepare leakage-aware supervised data for forecasting the next-hour PM2.5-derived AQI and the 3, 6, and 24 hour horizons. The live app dataset is held out from training and is only transformed for a feature-availability demonstration; no model is fitted in this step.", "",
        "## Sources and collection", "",
        f"Training source: data/raw/openaq_hourly.csv, processed via data/processed/train_clean.csv. The downloader uses the OpenAQ v3 API hourly sensor endpoint for pollutant and weather measurements, centered at 19.07, 72.87 with a 25 km radius and UTC collection window 2026-05-20 through 2026-11-19. The requested station search covered 42 stations; {original_stations} station IDs and {original_rows:,} rows remain in the cleaned training file. The hourly table contains PM2.5, PM10, NO2, O3, CO and available weather values.",
        f"The existing target-generation step computes aqi_pm25 from measured PM2.5 using US EPA AQI breakpoints; it does not substitute for missing PM2.5. The cleaned file has {aqi_valid:,} nonmissing target values. Per-station cleaned row counts range from {int(station_counts.min())} to {int(station_counts.max())} (median {int(station_counts.median())}).",
        f"Live source: data/raw/environmental_data.csv, cleaned to data/processed/live_clean.csv by the app's own collector. It has {len(live):,} cleaned rows from {live['location'].nunique()} locations and is never used to fit features, scaler statistics, or targets.", "",
        "## Cleaning and hourly grid", "",
        f"The cleaner parses timestamps as UTC, removes duplicate records, converts invalid measurements to missing, and does not interpolate or impute. Each station is reindexed independently from its first to last observed timestamp on an hourly UTC grid. This inserted {inserted_hours:,} missing station-hours; their measurements remain NaN. No values are carried forward. Any features or labels requiring those missing values are dropped from supervised splits.", "",
        "## EDA findings", "",
        "From docs/eda_findings.md: the cleaned training data had 114,373 rows and 33 stations; PM2.5 AQI was available for 108,175 rows. Highest absolute correlations with PM2.5 AQI were PM2.5 (r=0.861) and PM10 (r=0.723). The highest average AQI hour was 19:00 UTC (89.0). Station 6987 had mean AQI 460.7 (n=234); station 12039 had mean 63.4 (n=3,800). Monthly means ranged from 58.3 in August to 135.7 in November 2026, a descriptive comparison over the observed months only. AQI correlations were r=0.149 with wind speed (n=72,375) and r=-0.089 with humidity (n=69,591); these do not establish weather effects. Traffic is excluded because the training source has no traffic field. The live EDA set has only 27 rows.", "",
        "## Features and targets", "",
        "Features are calculated within station and use only observations available at time t: AQI lags 1, 2, 3, 6, 12, and 24 hours; rolling AQI mean and sample standard deviation over 3, 6, and 24 hourly observations (windows include time t); current PM2.5, PM10, NO2, O3, and CO plus 1 and 3 hour lags; current temperature and humidity when present; and calendar hour, weekday, month plus cyclic sine/cosine encodings for hour and month. wind_speed is present in training only and is not present in the live feature set. Calendar encodings use UTC.",
        "Targets are future aqi_pm25 values shifted by exact hourly grid steps within each station: target_1h, target_3h, target_6h, target_24h. A separate multi-step file contains target_h01 through target_h24. Its labels remain NaN where a future observation is missing or outside the station range. Rows in the main splits require all engineered features and all four listed forecast targets, so rows with incomplete labels are excluded.",
        f"Direct target availability before feature filtering: " + ", ".join(f"{hour}h: {count:,}" for hour, count in per_horizon.items()) + ". Rows with required features and the individual target: " + ", ".join(f"{hour}h: {count:,}" for hour, count in usable_horizon_rows.items()) + f". Rows with all 24 future targets: {multi_complete_rows:,}. Longer horizons have fewer available labels because of missing hourly measurements and station-range ends; these counts are reported rather than filled.", "",
        "## Forecasting requirements", "",
        "A model for a given horizon requires the corresponding target column to be present and must use the saved feature order. At inference time, provide a station's recent hourly AQI and pollutant history needed for the lag and rolling features, current available weather observations, and a UTC timestamp. A missing required feature must be handled by an explicit modeling policy; this preparation pipeline does not invent or fill it. The live file has no OpenAQ pollutant history or wind_speed, so it cannot satisfy the complete training feature set and must not be treated as a model-ready training example.", "",
        "## Chronological splits and normalization", "",
        f"The time axis is split once across all stations: first 70% train, next 15% validation, last 15% test. A 24 hour excluded gap follows the train boundary and the validation boundary. Split bounds are UTC and shared across stations. Ratios are based on unique timestamps in the reindexed hourly timeline; gaps reduce each usable split. No random split is used.",
        md_table(["Split", "Complete rows", "First timestamp", "Last timestamp"], split_rows_md), "",
        md_table(["Split", "Rows", "Mean target_1h AQI (AQI units)"], [[name, split_rows[name], f"{split_aqi_means[name]:.2f}"] for name in split_frames]), "",
        f"StandardScaler is fitted only on {split_rows['train']:,} complete training rows and then applied unchanged to validation and test. Only feature columns are scaled; target values and timestamp/station identifiers remain in their original units. train_unscaled.csv is the unscaled training split.", "",
        "## Live feature alignment", "",
        f"The saved training feature list has {len(feature_columns)} columns. The live export provides {len(live_available)} identically named usable features; {len(missing_live)} required training features are listed in ml/outputs/live_missing_features.json. Shared features are transformed using the corresponding training scaler means and scales, without refitting. Live AQI remains metadata and is not mapped to training aqi_pm25 because the two sources have different AQI definitions. The live data is never used for training.", "",
        "## Outputs", "",
        "- data/processed/train.csv, val.csv, test.csv: chronologically split, scaled feature columns plus targets and identifiers.",
        "- data/processed/train_unscaled.csv: unscaled counterpart of the training split.",
        "- data/processed/multistep_targets.csv: hourly station index and target_h01 through target_h24, with unavailable targets left NaN.",
        "- data/processed/live_test.csv: live metadata and only the shared scaled feature columns.",
        "- ml/outputs/scaler.joblib: scaler fitted on training features only.",
        "- ml/outputs/feature_columns.json: exact training feature order.",
        "- ml/outputs/live_missing_features.json: features not available in the live input.", "",
        "## Known limitations", "",
        f"The cleaned training set has {original_stations} station IDs, not a balanced panel; per-station counts and missingness vary. Reindexing makes time gaps explicit and can create many NaN feature windows. The 3, 6, and 24 hour targets have fewer valid labels than 1 hour, and multi-step forecasting requires complete consecutive future labels. Temporal coverage is roughly six months, so monthly patterns are not robust seasonal climatology. Weather correlations are observational and may reflect time or station differences. AQI is derived from PM2.5 and therefore strongly correlated with PM2.5 by construction. The live set is small and has different target provenance and incomplete feature coverage. wind_speed is training-only. This step does not train a forecasting model or impute any missing data.",
        f"Known distribution shift: the test period {split_frames['test']['timestamp'].min().date().isoformat()} through {split_frames['test']['timestamp'].max().date().isoformat()} is post-monsoon and has higher AQI than the training period (mean target_1h {split_aqi_means['test']:.2f} vs {split_aqi_means['train']:.2f} AQI units). Test performance therefore reflects a time-based distribution shift.", "",
    ]
    DOC_PATH.parent.mkdir(parents=True, exist_ok=True)
    DOC_PATH.write_text("\n".join(text), encoding="utf-8")
    progress("Rows per split and per station:\n" + rows_per_station_text(split_frames))
    for name, frame in split_frames.items():
        if len(frame) < 500:
            progress(f"WARNING: split {name} is below 500 rows ({len(frame)})")
    for path in (PROCESSED_DIR / "train.csv", PROCESSED_DIR / "val.csv", PROCESSED_DIR / "test.csv", PROCESSED_DIR / "train_unscaled.csv", MULTISTEP_PATH, PROCESSED_DIR / "live_test.csv", SCALER_PATH, FEATURES_PATH, LIVE_MISSING_PATH, DOC_PATH):
        progress(f"Saved {path.relative_to(ROOT)}")
    progress(f"Prepared split rows: train={split_rows['train']:,}, val={split_rows['val']:,}, test={split_rows['test']:,}; multi-step complete={multi_complete_rows:,}")


if __name__ == "__main__":
    main()
