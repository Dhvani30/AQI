"""Profile and clean OpenAQ training and app live CSVs; inputs are data/raw files and outputs are cleaned CSVs plus dataset and cleaning reports."""
from __future__ import annotations

import subprocess
import sys
import random
import runpy
from pathlib import Path

import numpy as np
import pandas as pd

RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)


ROOT = Path(__file__).resolve().parents[1]
TRAIN_PATH = ROOT / "data" / "raw" / "openaq_hourly.csv"
LIVE_PATH = ROOT / "data" / "raw" / "environmental_data.csv"
RAW_META_PATH = ROOT / "data" / "raw" / "openaq_raw.csv"
AQI_SCRIPT = ROOT / "ml" / "01_add_aqi_pm25.py"
TRAIN_OUT = ROOT / "data" / "processed" / "train_clean.csv"
LIVE_OUT = ROOT / "data" / "processed" / "live_clean.csv"
PROFILE_OUT = ROOT / "docs" / "archive" / "mumbai_first_pass" / "dataset_profile.md"
REPORT_OUT = ROOT / "docs" / "archive" / "mumbai_first_pass" / "cleaning_report.md"

POLLUTANTS = ("pm25", "pm10", "no2", "o3", "co")
TRAIN_NUMERIC = (*POLLUTANTS, "temperature", "humidity", "wind_speed", "latitude", "longitude", "aqi_pm25")
LIVE_NUMERIC = ("AQI", "humidity", "temperature", "traffic_info", "latitude", "longitude")


def progress(message: str) -> None:
    print(f"[02_clean_data] {message}", flush=True)


def markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |" for row in rows)
    return "\n".join(lines)


def load_sources() -> tuple[pd.DataFrame, pd.DataFrame]:
    if not TRAIN_PATH.exists() or not LIVE_PATH.exists():
        raise FileNotFoundError(f"Required inputs missing: {TRAIN_PATH} and/or {LIVE_PATH}")
    train = pd.read_csv(TRAIN_PATH)
    live = pd.read_csv(LIVE_PATH)
    if "aqi_pm25" not in train.columns:
        progress("aqi_pm25 is absent; running ml/01_add_aqi_pm25.py as requested")
        subprocess.run([sys.executable, str(AQI_SCRIPT)], cwd=ROOT, check=True)
        train = pd.read_csv(TRAIN_PATH)
    required_train = {"timestamp", "station_id", *POLLUTANTS, "temperature", "humidity", "latitude", "longitude", "aqi_pm25"}
    required_live = {"timestamp", "location", "AQI", "humidity", "temperature", "latitude", "longitude"}
    missing_train, missing_live = required_train - set(train.columns), required_live - set(live.columns)
    if missing_train or missing_live:
        raise ValueError(f"Unexpected input schema; missing training={sorted(missing_train)}, live={sorted(missing_live)}")
    return train, live


def unit_maps(train: pd.DataFrame, live: pd.DataFrame) -> tuple[dict[str, str], dict[str, str]]:
    train_units = {column: "not recorded" for column in train.columns}
    live_units = {column: "not recorded in live export" for column in live.columns}
    train_units.update({"timestamp": "UTC", "station_id": "identifier", "station_name": "text", "latitude": "decimal degrees", "longitude": "decimal degrees", "aqi_pm25": "AQI index (derived by ml/01_add_aqi_pm25.py)"})
    live_units.update({"timestamp": "UTC", "location": "latitude, longitude text", "AQI": "AQI index", "humidity": "%", "temperature": "°C", "traffic_info": "index (source scale 0–100)", "latitude": "decimal degrees", "longitude": "decimal degrees"})
    if RAW_META_PATH.exists():
        meta = pd.read_csv(RAW_META_PATH, usecols=lambda name: name in {"parameter", "units"})
        mapping = meta.dropna(subset=["parameter", "units"]).drop_duplicates("parameter").set_index("parameter")["units"].to_dict()
        for column in (*POLLUTANTS, "temperature", "humidity", "wind_speed"):
            source_column = "relativehumidity" if column == "humidity" else column
            if column in train.columns and source_column in mapping:
                train_units[column] = str(mapping[source_column])
    return train_units, live_units


def timestamp_summary(frame: pd.DataFrame) -> tuple[pd.Series, str]:
    parsed = pd.to_datetime(frame["timestamp"], errors="coerce", utc=True)
    valid = parsed.dropna()
    if valid.empty:
        return parsed, "none"
    return parsed, f"{valid.min().isoformat()} to {valid.max().isoformat()}"


def profile_section(name: str, frame: pd.DataFrame, entity: str, units: dict[str, str]) -> tuple[str, str]:
    parsed, time_range = timestamp_summary(frame)
    entity_counts = frame[entity].astype("string").fillna("<missing>").value_counts(dropna=False).sort_index()
    missing_rows = [[col, int(frame[col].isna().sum()), f"{frame[col].isna().mean() * 100:.2f}%"] for col in frame.columns]
    schema_rows = [[col, str(frame[col].dtype), units.get(col, "not recorded")] for col in frame.columns]
    counts = [[key, int(value)] for key, value in entity_counts.items()]
    text = [f"## {name}", "", f"- Shape: {frame.shape[0]} rows × {frame.shape[1]} columns", f"- Timestamp range (parsed as UTC): {time_range}", f"- Unique {entity} values, including missing as a group: {frame[entity].nunique(dropna=True)}", "", "### Columns, dtypes, and units", markdown_table(["Column", "dtype", "unit"], schema_rows), "", "### Rows per " + entity, markdown_table([entity, "Rows"], counts), "", "### Missing values", markdown_table(["Column", "Count", "Percent"], missing_rows), ""]
    out = "\n".join(text)
    print(out)
    return out, "\n".join(f"{key}: {value}" for key, value in entity_counts.items())


def detect(frame: pd.DataFrame, entity: str, live: bool) -> dict[str, object]:
    timestamp, _ = timestamp_summary(frame)
    key_time = timestamp.dt.floor("h") if live else timestamp
    key_entity = frame[entity].astype("string").str.strip()
    exact_duplicates = int(frame.duplicated().sum())
    key_duplicates = int(pd.DataFrame({"time": key_time, "entity": key_entity}).duplicated().sum())
    detections: dict[str, object] = {
        "rows": len(frame),
        "exact_duplicates": exact_duplicates,
        "key_duplicates": key_duplicates,
        "unparseable_timestamps": int((timestamp.isna() & frame["timestamp"].notna()).sum()),
        "missing_timestamps": int(frame["timestamp"].isna().sum()),
        "negative_pollutants": {},
        "humidity_out_of_range": int(((pd.to_numeric(frame.get("humidity"), errors="coerce") < 0) | (pd.to_numeric(frame.get("humidity"), errors="coerce") > 100)).sum()),
        "temperature_out_of_range": int(((pd.to_numeric(frame.get("temperature"), errors="coerce") < -10) | (pd.to_numeric(frame.get("temperature"), errors="coerce") > 55)).sum()),
        "impossible_coordinates": int(((pd.to_numeric(frame.get("latitude"), errors="coerce") < -90) | (pd.to_numeric(frame.get("latitude"), errors="coerce") > 90) | (pd.to_numeric(frame.get("longitude"), errors="coerce") < -180) | (pd.to_numeric(frame.get("longitude"), errors="coerce") > 180) | ~np.isfinite(pd.to_numeric(frame.get("latitude"), errors="coerce")) | ~np.isfinite(pd.to_numeric(frame.get("longitude"), errors="coerce"))).sum()),
        "spikes": {},
    }
    for col in POLLUTANTS if not live else ():
        values = pd.to_numeric(frame[col], errors="coerce")
        detections["negative_pollutants"][col] = int((values < 0).sum())
    spike_columns = ["AQI"] if live else ["pm25", "aqi_pm25"]
    for col in spike_columns:
        values = pd.to_numeric(frame[col], errors="coerce")
        candidate = values.notna() & np.isfinite(values)
        if col == "pm25":
            candidate &= values >= 0
        group_stats = frame.loc[candidate].assign(_value=values[candidate]).groupby(entity)["_value"].agg(["mean", "std"])
        stats = frame[entity].map(group_stats["mean"]), frame[entity].map(group_stats["std"])
        z = (values - stats[0]).abs() / stats[1].replace(0, np.nan)
        detections["spikes"][col] = int((candidate & (z > 5)).sum())
    return detections


def clean_common(frame: pd.DataFrame, numeric_columns: tuple[str, ...], key_entity: str, live: bool) -> tuple[pd.DataFrame, dict[str, int]]:
    result = frame.copy()
    removed: dict[str, int] = {}
    parsed = pd.to_datetime(result["timestamp"], errors="coerce", utc=True)
    removed["unparseable_or_missing_timestamp"] = int(parsed.isna().sum())
    result["timestamp"] = parsed
    result = result.loc[result["timestamp"].notna()].copy()
    before = len(result)
    result = result.drop_duplicates(keep="first")
    removed["exact_duplicate_rows"] = before - len(result)
    time_key = result["timestamp"].dt.floor("h") if live else result["timestamp"]
    entity_key = result[key_entity].astype("string").str.strip()
    duplicated = pd.DataFrame({"time": time_key, "entity": entity_key}).duplicated(keep="first")
    removed["key_duplicate_rows"] = int(duplicated.sum())
    result = result.loc[~duplicated].copy()
    for col in numeric_columns:
        if col in result.columns:
            result[col] = pd.to_numeric(result[col], errors="coerce")
    invalid: dict[str, int] = {}
    invalid_mask = pd.Series(False, index=result.index)
    for col in POLLUTANTS if not live else ():
        bad = result[col] < 0
        invalid[f"negative_{col}"] = int(bad.sum())
        result.loc[bad, col] = np.nan
    for col, bad in (("humidity", (result["humidity"] < 0) | (result["humidity"] > 100)), ("temperature", (result["temperature"] < -10) | (result["temperature"] > 55)), ("latitude", (result["latitude"] < -90) | (result["latitude"] > 90)), ("longitude", (result["longitude"] < -180) | (result["longitude"] > 180))):
        invalid[col] = int(bad.sum())
        result.loc[bad, col] = np.nan
    result.loc[~np.isfinite(result["latitude"]), "latitude"] = np.nan
    result.loc[~np.isfinite(result["longitude"]), "longitude"] = np.nan
    removed.update({"invalid_values_set_to_nan_" + k: v for k, v in invalid.items()})
    return result, removed


def add_spike_flags(frame: pd.DataFrame, entity: str, columns: list[str]) -> pd.DataFrame:
    result = frame.copy()
    for col in columns:
        values = pd.to_numeric(result[col], errors="coerce")
        candidate = values.notna() & np.isfinite(values)
        if col == "pm25":
            candidate &= values >= 0
        stats = result.loc[candidate].assign(_value=values[candidate]).groupby(entity)["_value"].agg(["mean", "std"])
        mean, std = result[entity].map(stats["mean"]), result[entity].map(stats["std"])
        z = (values - mean).abs() / std.replace(0, np.nan)
        result[col + "_spike_5sd"] = candidate & (z > 5)
    return result


def main() -> None:
    progress("Loading datasets and checking schemas")
    train, live = load_sources()
    train_units, live_units = unit_maps(train, live)
    progress("Writing pre-cleaning dataset profiles")
    train_profile, _ = profile_section("OpenAQ training data", train, "station_id", train_units)
    live_profile, _ = profile_section("Live application test data", live, "location", live_units)
    PROFILE_OUT.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_OUT.write_text("# Dataset profile\n\nProfiles are calculated from the source CSVs before cleaning (after adding the required training AQI target if absent). Missing percentages use each source row count.\n\n" + train_profile + "\n" + live_profile, encoding="utf-8")

    progress("Detecting data quality issues before cleaning")
    train_detect = detect(train, "station_id", live=False)
    live_detect = detect(live, "location", live=True)
    train_clean, train_removed = clean_common(train, TRAIN_NUMERIC, "station_id", live=False)
    live_clean, live_removed = clean_common(live, LIVE_NUMERIC, "location", live=True)

    # Treat extreme concentrations as invalid observations, then regenerate the target
    # from the retained measured PM2.5 values using the existing EPA breakpoint function.
    pm25_over_500 = train_clean["pm25"] > 500
    pm25_over_500_count = int(pm25_over_500.sum())
    train_clean.loc[pm25_over_500, "pm25"] = np.nan
    aqi_function = runpy.run_path(str(AQI_SCRIPT))["pm25_to_aqi"]
    train_clean["aqi_pm25"] = train_clean["pm25"].map(aqi_function)

    # Exclude low-coverage stations using their post-deduplication row count and
    # their PM2.5 missing ratio after the >500 µg/m³ validity rule.
    station_exclusions: list[dict[str, object]] = []
    for station_id, group in train_clean.groupby("station_id", sort=True):
        reasons = []
        if len(group) < 1000:
            reasons.append(f"fewer than 1000 rows ({len(group)})")
        missing_pct = float(group["pm25"].isna().mean() * 100)
        if missing_pct > 40:
            reasons.append(f"more than 40% PM2.5 missing after validity rules ({missing_pct:.2f}%)")
        if reasons:
            station_exclusions.append({"station_id": int(station_id), "rows": len(group), "reasons": "; ".join(reasons)})
    excluded_station_ids = [item["station_id"] for item in station_exclusions]
    excluded_station_rows = int(train_clean["station_id"].isin(excluded_station_ids).sum())
    train_clean = train_clean.loc[~train_clean["station_id"].isin(excluded_station_ids)].copy()
    train_removed["pm25_above_500_set_to_nan"] = pm25_over_500_count
    train_removed["stations_excluded_under_1000_rows"] = sum("fewer than 1000 rows" in item["reasons"] for item in station_exclusions)
    train_removed["stations_excluded_over_40pct_pm25_missing"] = sum("more than 40%" in item["reasons"] for item in station_exclusions)
    train_removed["stations_excluded_by_training_rules"] = len(station_exclusions)
    train_removed["rows_removed_with_excluded_stations"] = excluded_station_rows

    # Flags are computed on the remaining station records, without deleting spike observations.
    train_clean = add_spike_flags(train_clean, "station_id", ["pm25", "aqi_pm25"])
    live_clean = add_spike_flags(live_clean, "location", ["AQI"])
    live_clean = live_clean.rename(columns={"AQI": "aqi"})
    # Keep the explicit training target and expose the shared standardized AQI field as its direct alias.
    train_clean["aqi"] = train_clean["aqi_pm25"]

    TRAIN_OUT.parent.mkdir(parents=True, exist_ok=True)
    train_clean.to_csv(TRAIN_OUT, index=False)
    live_clean.to_csv(LIVE_OUT, index=False)

    train_after = {"rows": len(train_clean), "stations": int(train_clean["station_id"].nunique()), "columns": len(train_clean.columns), "missing_pm25": int(train_clean["pm25"].isna().sum()), "spike_pm25": int(train_clean["pm25_spike_5sd"].sum()), "spike_aqi_pm25": int(train_clean["aqi_pm25_spike_5sd"].sum())}
    live_after = {"rows": len(live_clean), "locations": int(live_clean["location"].nunique()), "columns": len(live_clean.columns), "spike_aqi": int(live_clean["AQI_spike_5sd"].sum())}
    rows = []
    for name, before, after, detail in (("Training", train_detect["rows"], train_after["rows"], train_removed), ("Live", live_detect["rows"], live_after["rows"], live_removed)):
        rows.append([name, before, after, before - after, "; ".join(f"{key}: {value}" for key, value in detail.items())])
    exclusion_rows = [[item["station_id"], item["rows"], item["reasons"]] for item in station_exclusions] or [["none", 0, "No station met an exclusion rule."]]
    report = ["# Data cleaning report", "", "Cleaning uses only the requested source files. No values were interpolated or imputed. Invalid pollutant, humidity, temperature, and coordinate values were changed to missing; PM2.5 above 500 µg/m³ was set to missing and aqi_pm25 was recomputed from retained PM2.5 measurements. Five standard deviation spikes were flagged and retained.", "", "## Before and after", markdown_table(["Dataset", "Rows before", "Rows after", "Rows removed", "Removal counts and invalid-value counts"], rows), "", "## Station exclusions", markdown_table(["station_id", "Rows before exclusion", "Reason(s)"], exclusion_rows), "", f"Training PM2.5 values above 500 µg/m³ set to NaN: {pm25_over_500_count}.", "", "## Detection results before cleaning", markdown_table(["Check", "Training", "Live"], [["Exact duplicate rows (excess)", train_detect["exact_duplicates"], live_detect["exact_duplicates"]], ["Duplicate key rows (excess)", train_detect["key_duplicates"], live_detect["key_duplicates"]], ["Unparseable timestamps", train_detect["unparseable_timestamps"], live_detect["unparseable_timestamps"]], ["Missing timestamps", train_detect["missing_timestamps"], live_detect["missing_timestamps"]], ["Negative pollutant values", train_detect["negative_pollutants"], live_detect["negative_pollutants"]], ["Humidity outside 0–100%", train_detect["humidity_out_of_range"], live_detect["humidity_out_of_range"]], ["Temperature outside −10..55 °C", train_detect["temperature_out_of_range"], live_detect["temperature_out_of_range"]], ["Impossible coordinates", train_detect["impossible_coordinates"], live_detect["impossible_coordinates"]], ["Per-entity >5 SD spikes (flagged, retained)", train_detect["spikes"], live_detect["spikes"]]]), "", "Training duplicate key: exact timestamp + station_id. Live duplicate key: timestamp floored to the hour + location. The first record in each duplicate group is retained. The original live timestamp precision is preserved. Stations with fewer than 1000 rows and/or more than 40% PM2.5 missing after validity checks are excluded. The training aqi column directly aliases recomputed aqi_pm25; live AQI is renamed to aqi.", "", "## After cleaning", markdown_table(["Dataset", "Rows", "Stations / locations", "Columns", "PM2.5 missing", "PM2.5 spikes", "AQI spikes"], [["Training", train_after["rows"], train_after["stations"], train_after["columns"], train_after["missing_pm25"], train_after["spike_pm25"], train_after["spike_aqi_pm25"]], ["Live", live_after["rows"], live_after["locations"], live_after["columns"], "not applicable", "not applicable", live_after["spike_aqi"]]]), "", "## Known limitation", "The chronological test period, 2026-10-28 through 2026-11-18, is post-monsoon and has much higher AQI than the training period. It represents a distribution shift; see docs/ml_preprocessing.md for the measured per-split means.", "", "## Output files", f"- Training: {TRAIN_OUT.relative_to(ROOT)}", f"- Live: {LIVE_OUT.relative_to(ROOT)}", f"- Dataset profile: {PROFILE_OUT.relative_to(ROOT)}", ""]
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT.write_text("\n".join(report), encoding="utf-8")
    progress(f"Training: {train_after['rows']} rows, {train_after['stations']} stations; removed {train_detect['rows'] - train_after['rows']} rows")
    progress(f"Live: {live_after['rows']} rows, {live_after['locations']} locations; removed {live_detect['rows'] - live_after['rows']} rows")
    for path in (PROFILE_OUT, REPORT_OUT, TRAIN_OUT, LIVE_OUT):
        progress(f"Saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
