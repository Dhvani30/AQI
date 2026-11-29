"""Report station coverage and evaluate inverse-distance AQI estimates."""
from __future__ import annotations

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from spatial import EARTH_RADIUS_KM, haversine_km, idw_estimate


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data" / "processed" / "train_clean.csv"
CONFIG = ROOT / "ml" / "outputs" / "seq_config.json"
REPORT = ROOT / "ml" / "outputs" / "reports" / "stations_report.md"
EVALUATION = ROOT / "ml" / "outputs" / "reports" / "idw_evaluation.md"
PLOT_DIR = ROOT / "ml" / "outputs" / "plots"
RESULTS_CSV = ROOT / "ml" / "outputs" / "idw_cv_results.csv"
USECOLS = ["timestamp", "station_id", "station_name", "latitude", "longitude", "aqi_pm25"]
DTYPES = {"station_id": "Int64", "latitude": "float32", "longitude": "float32", "aqi_pm25": "float32"}
CHUNK_SIZE = 20_000
MIN_STATIONS_PER_HOUR = 8
SAMPLE_HOURS = 300
SEED = 20261127


def progress(message: str) -> None:
    print(f"[20_stations_idw] {message}", flush=True)


def read_config() -> dict:
    if not CONFIG.exists():
        raise FileNotFoundError(f"Expected saved split bounds in {CONFIG}; run the sequence preparation step first.")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def timestamp_column(frame: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")


def parse_bounds(config: dict, split: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    bounds = config["split_bounds_utc"][split]
    return pd.Timestamp(bounds["start_utc"]), pd.Timestamp(bounds["end_utc"])


def first_pass(train_bounds: tuple[pd.Timestamp, pd.Timestamp], test_bounds: tuple[pd.Timestamp, pd.Timestamp]):
    """Scan small chunks; retain counts, station metadata, and eligible-hour station IDs only."""
    station_meta: dict[int, dict[str, object]] = {}
    hour_station_ids: dict[pd.Timestamp, set[int]] = defaultdict(set)
    train_hour_station_ids: dict[pd.Timestamp, set[int]] = defaultdict(set)
    test_hour_station_ids: dict[pd.Timestamp, set[int]] = defaultdict(set)
    coord_min = {"latitude": float("inf"), "longitude": float("inf")}
    coord_max = {"latitude": float("-inf"), "longitude": float("-inf")}
    total_rows = 0

    for chunk in pd.read_csv(INPUT, usecols=USECOLS, dtype=DTYPES, chunksize=CHUNK_SIZE):
        total_rows += len(chunk)
        times = timestamp_column(chunk)
        chunk["_time"] = times
        base = chunk.dropna(subset=["_time", "station_id", "latitude", "longitude"])
        if base.empty:
            del chunk, base, times
            continue

        coord_min["latitude"] = min(coord_min["latitude"], float(base["latitude"].min()))
        coord_min["longitude"] = min(coord_min["longitude"], float(base["longitude"].min()))
        coord_max["latitude"] = max(coord_max["latitude"], float(base["latitude"].max()))
        coord_max["longitude"] = max(coord_max["longitude"], float(base["longitude"].max()))

        for station_id, group in base.groupby("station_id", sort=False):
            sid = int(station_id)
            if sid not in station_meta:
                first = group.iloc[0]
                station_meta[sid] = {
                    "station_name": str(first["station_name"]) if pd.notna(first["station_name"]) else "Unknown",
                    "latitude": np.float32(first["latitude"]),
                    "longitude": np.float32(first["longitude"]),
                    "_aqi_hour_set": set(),
                }

        valid = base.dropna(subset=["aqi_pm25"])
        if not valid.empty:
            valid = valid.assign(_hour=valid["_time"].dt.floor("h"))
            for hour, group in valid.groupby("_hour", sort=False):
                hour_station_ids[hour].update(int(v) for v in group["station_id"].dropna().unique())
            hour_train = valid.loc[valid["_time"].between(*train_bounds)]
            hour_test = valid.loc[valid["_time"].between(*test_bounds)]
            # Keep a compact set of station IDs for each eligible hour and split.
            for part, target in ((hour_train, train_hour_station_ids), (hour_test, test_hour_station_ids)):
                for hour, group in part.groupby("_hour", sort=False):
                    target[hour].update(int(v) for v in group["station_id"].dropna().unique())
            station_hours = valid.assign(_hour=valid["_time"].dt.floor("h"))[["station_id", "_hour"]].drop_duplicates()
            for sid, group in station_hours.groupby("station_id", sort=False):
                meta = station_meta.get(int(sid))
                if meta is not None:
                    meta["_aqi_hour_set"].update(group["_hour"].tolist())

        del chunk, base, valid, times

    if not station_meta:
        raise ValueError("No usable stations with coordinates found in the requested columns.")
    for meta in station_meta.values():
        meta["aqi_hours"] = len(meta.pop("_aqi_hour_set"))
    return station_meta, hour_station_ids, train_hour_station_ids, test_hour_station_ids, coord_min, coord_max, total_rows


def eligible_hours(hour_station_ids: dict[pd.Timestamp, set[int]], bounds: tuple[pd.Timestamp, pd.Timestamp]) -> list[pd.Timestamp]:
    start_hour, end_hour = bounds[0].floor("h"), bounds[1].floor("h")
    return sorted(hour for hour, ids in hour_station_ids.items()
                  if start_hour <= hour <= end_hour and len(ids) >= MIN_STATIONS_PER_HOUR)


def sample_hours(hours: list[pd.Timestamp], count: int, seed: int) -> list[pd.Timestamp]:
    if not hours:
        return []
    rng = random.Random(seed)
    return sorted(rng.sample(hours, min(count, len(hours))))


def second_pass(sampled: set[pd.Timestamp]) -> dict[pd.Timestamp, dict[int, dict[str, float]]]:
    """Read only sampled hours into small station-hour accumulators."""
    accum: dict[pd.Timestamp, dict[int, list[float]]] = defaultdict(dict)
    for chunk in pd.read_csv(INPUT, usecols=USECOLS, dtype=DTYPES, chunksize=CHUNK_SIZE):
        chunk["_time"] = timestamp_column(chunk)
        valid = chunk.dropna(subset=["_time", "station_id", "latitude", "longitude", "aqi_pm25"])
        if valid.empty:
            del chunk, valid
            continue
        valid = valid.assign(_hour=valid["_time"].dt.floor("h"))
        selected = valid.loc[valid["_hour"].isin(sampled)]
        selected_rows = selected[["_hour", "station_id", "latitude", "longitude", "aqi_pm25"]]
        for hour, station_id, _latitude, _longitude, value_raw in selected_rows.itertuples(index=False, name=None):
            sid = int(station_id)
            value = float(np.float32(value_raw))
            per_station = accum[hour]
            if sid not in per_station:
                per_station[sid] = [value, 1.0]
            else:
                per_station[sid][0] += value
                per_station[sid][1] += 1.0
        del chunk, valid

    result: dict[pd.Timestamp, dict[int, dict[str, float]]] = {}
    for hour, stations in accum.items():
        result[hour] = {sid: {"aqi_pm25": total / count} for sid, (total, count) in stations.items()}
    del accum
    return result


def records_for_hour(hour_values: dict[int, dict[str, float]], station_meta: dict[int, dict[str, object]]) -> pd.DataFrame:
    records = []
    for sid, values in hour_values.items():
        meta = station_meta[sid]
        records.append({"station_id": sid, "latitude": np.float32(meta["latitude"]),
                        "longitude": np.float32(meta["longitude"]), "aqi_pm25": np.float32(values["aqi_pm25"])})
    return pd.DataFrame.from_records(records, columns=["station_id", "latitude", "longitude", "aqi_pm25"])


class ErrorTotals:
    """Incremental regression statistics without retaining prediction matrices."""
    def __init__(self) -> None:
        self.n = 0
        self.absolute_sum = 0.0
        self.squared_sum = 0.0
        self.bias_sum = 0.0
        self.y_sum = 0.0
        self.y_squared_sum = 0.0

    def add(self, actual: float, predicted: float) -> None:
        error = predicted - actual
        self.n += 1
        self.absolute_sum += abs(error)
        self.squared_sum += error * error
        self.bias_sum += error
        self.y_sum += actual
        self.y_squared_sum += actual * actual

    def summary(self) -> dict[str, float | int | None]:
        if not self.n:
            return {"n_predictions": 0, "mae": None, "rmse": None, "r2": None, "bias": None}
        total_variance = self.y_squared_sum - self.y_sum * self.y_sum / self.n
        r2 = 1.0 - self.squared_sum / total_variance if total_variance > 0 else None
        return {"n_predictions": self.n, "mae": self.absolute_sum / self.n,
                "rmse": math.sqrt(self.squared_sum / self.n), "r2": r2,
                "bias": self.bias_sum / self.n}


def evaluate_hours(hours: list[pd.Timestamp], samples: dict[pd.Timestamp, dict[int, dict[str, float]]],
                   station_meta: dict[int, dict[str, object]], powers: tuple[int, ...],
                   ks: tuple[int | None, ...], selected: tuple[int, int | None] | None = None,
                   per_station: bool = False):
    totals: dict[tuple[int, int | None], ErrorTotals] = {}
    station_totals: dict[int, ErrorTotals] = defaultdict(ErrorTotals)
    for hour_index, hour in enumerate(hours, start=1):
        hour_values = samples.get(hour, {})
        if len(hour_values) < MIN_STATIONS_PER_HOUR:
            continue
        all_rows = records_for_hour(hour_values, station_meta)
        for target_sid, target_row in all_rows.set_index("station_id").iterrows():
            others = all_rows.loc[all_rows["station_id"] != target_sid]
            if others.empty:
                continue
            configurations = [selected] if selected is not None else [(p, k) for p in powers for k in ks]
            for power, k in configurations:
                estimate = idw_estimate(float(target_row["latitude"]), float(target_row["longitude"]),
                                        others, power=power, k=k)
                if not np.isfinite(estimate):
                    continue
                key = (power, k)
                totals.setdefault(key, ErrorTotals()).add(float(target_row["aqi_pm25"]), estimate)
                if per_station:
                    station_totals[int(target_sid)].add(float(target_row["aqi_pm25"]), estimate)
        del all_rows
        if hour_index % 50 == 0:
            progress(f"Evaluated {hour_index}/{len(hours)} sampled hours")
    return totals, station_totals


def config_label(k: int | None) -> str:
    return "all" if k is None else str(k)


def coverage_analysis(station_meta: dict[int, dict[str, object]], min_lat: float, max_lat: float,
                      min_lon: float, max_lon: float):
    stations = pd.DataFrame.from_records([
        {"station_id": sid, "latitude": float(meta["latitude"]), "longitude": float(meta["longitude"])}
        for sid, meta in station_meta.items()
    ])
    center_lat = (min_lat + max_lat) / 2.0
    lat_step = 1.0 / 111.32
    lon_step = 1.0 / (111.32 * max(math.cos(math.radians(center_lat)), 0.05))
    lat_values = np.arange(min_lat, max_lat + lat_step * 0.5, lat_step, dtype=np.float32)
    lon_values = np.arange(min_lon, max_lon + lon_step * 0.5, lon_step, dtype=np.float32)
    grid_lon, grid_lat = np.meshgrid(lon_values, lat_values)
    flat_lat, flat_lon = grid_lat.ravel(), grid_lon.ravel()
    station_lat = stations["latitude"].to_numpy(dtype=np.float64)
    station_lon = stations["longitude"].to_numpy(dtype=np.float64)
    nearest = np.empty(len(flat_lat), dtype=np.float32)
    # Bound temporary distance arrays to small chunks of grid points.
    chunk_points = 512
    for start in range(0, len(flat_lat), chunk_points):
        stop = min(start + chunk_points, len(flat_lat))
        block_lat = np.radians(flat_lat[start:stop].astype(np.float64))[:, None]
        block_lon = np.radians(flat_lon[start:stop].astype(np.float64))[:, None]
        st_lat = np.radians(station_lat)[None, :]
        st_lon = np.radians(station_lon)[None, :]
        dlat, dlon = st_lat - block_lat, st_lon - block_lon
        a = np.sin(dlat / 2) ** 2 + np.cos(block_lat) * np.cos(st_lat) * np.sin(dlon / 2) ** 2
        a = np.clip(a, 0.0, 1.0)
        distance_block = 2.0 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))
        nearest[start:stop] = distance_block.min(axis=1).astype(np.float32)
        del block_lat, block_lon, dlat, dlon, a, distance_block
    cell_area_km2 = (lat_step * 111.32) * (lon_step * 111.32 * math.cos(math.radians(center_lat)))
    coverage = {threshold: {"grid_cells": int(np.count_nonzero(nearest > threshold)),
                            "area_km2": float(np.count_nonzero(nearest > threshold) * cell_area_km2)}
                for threshold in (5, 10, 15)}
    return stations, grid_lat, grid_lon, nearest.reshape(grid_lat.shape), coverage, lat_step, lon_step


def write_station_report(station_meta, hourly_counts, bounds, coverage, grid_lat, grid_lon, nearest_grid,
                         lat_step, lon_step, total_rows):
    min_lat, max_lat, min_lon, max_lon = bounds
    valid_hours = [len(ids) for ids in hourly_counts.values() if ids]
    median_count = float(np.median(valid_hours)) if valid_hours else 0.0
    mean_count = float(np.mean(valid_hours)) if valid_hours else 0.0
    station_rows = []
    for sid, meta in sorted(station_meta.items()):
        station_rows.append(f"| {sid} | {meta['station_name'].replace('|', '/')} | {float(meta['latitude']):.5f} | {float(meta['longitude']):.5f} | {meta['aqi_hours']} | aqi_pm25 |")
    coverage_lines = "\n".join(f"| >{threshold} km | {coverage[threshold]['grid_cells']:,} | {coverage[threshold]['area_km2']:.1f} |" for threshold in (5, 10, 15))
    text = f"""# OpenAQ station coverage report

## Source and coverage

Read {total_rows:,} rows from `data/processed/train_clean.csv`, loading only `timestamp`, `station_id`, `station_name`, `latitude`, `longitude`, and `aqi_pm25` in chunks. The selected parameter assessed per station is `aqi_pm25`; other pollutant columns were not read for this report.

- Stations with coordinates: **{len(station_meta)}**
- Latitude range: **{min_lat:.5f} to {max_lat:.5f}**
- Longitude range: **{min_lon:.5f} to {max_lon:.5f}**
- Typical hourly reporting stations: median **{median_count:.1f}**, mean **{mean_count:.1f}** across {len(valid_hours):,} observed hours with an AQI reading.
- Coverage grid spacing: about **1 km** ({lat_step:.5f}° latitude by {lon_step:.5f}° longitude); reported area is approximate.

## Station parameters

Because the requested input columns include only the derived `aqi_pm25` measurement, that is the only parameter whose availability can be reported here. A positive AQI hour count means that station has at least one usable value.

| station_id | station_name | latitude | longitude | hours with aqi_pm25 | parameters present |
| --- | --- | ---: | ---: | ---: | --- |
{chr(10).join(station_rows)}

## Approximate coverage gaps

Each grid cell is approximated as 1 km². Areas count grid points farther than the stated distance from every station coordinate.

| Distance to nearest station | Grid cells | Approximate area (km²) |
| --- | ---: | ---: |
{coverage_lines}

See `ml/outputs/plots/coverage_gaps.png` for the map-style coverage plot.
"""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")

    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 7))
    points = ax.scatter(grid_lon.ravel(), grid_lat.ravel(), c=nearest_grid.ravel(), s=8,
                        cmap="YlOrRd", vmin=0, vmax=max(15.0, float(nearest_grid.max())), alpha=0.85)
    ax.scatter([float(meta["longitude"]) for meta in station_meta.values()],
               [float(meta["latitude"]) for meta in station_meta.values()],
               marker="^", s=35, color="#1f4e79", edgecolor="white", linewidth=0.4, label="AQI stations")
    colorbar = fig.colorbar(points, ax=ax)
    colorbar.set_label("Distance to nearest station (km)")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title("Approximate station coverage gaps")
    ax.legend(loc="best")
    ax.set_aspect("equal", adjustable="datalim")
    fig.tight_layout()
    fig.savefig(PLOT_DIR / "coverage_gaps.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def write_evaluation(train_results, test_result, best, train_hours, test_hours, station_meta,
                    config, held_out_station_scores):
    rows = []
    for (power, k), totals in train_results.items():
        rows.append({"period": "train_cv", "power": power, "k": config_label(k),
                     "sampled_hours": len(train_hours), **totals.summary()})
    (power, k) = best
    for (test_power, test_k), totals in test_result.items():
        rows.append({"period": "test", "power": test_power, "k": config_label(test_k),
                     "sampled_hours": len(test_hours), **totals.summary()})
    output = pd.DataFrame.from_records(rows)
    output.to_csv(RESULTS_CSV, index=False, float_format="%.6f")

    summary = test_result[best].summary()
    sorted_stations = sorted(held_out_station_scores.items(), key=lambda item: item[1]["mae"], reverse=True)
    worst = sorted_stations[0] if sorted_stations else None
    if worst:
        sid, station_metrics = worst
        worst_meta = station_meta[sid]
        station_frame = pd.DataFrame.from_records([{
            "latitude": float(meta["latitude"]), "longitude": float(meta["longitude"])
        } for other_id, meta in station_meta.items() if other_id != sid])
        nearest = float(haversine_km(float(worst_meta["latitude"]), float(worst_meta["longitude"]),
                                     station_frame["latitude"].to_numpy(), station_frame["longitude"].to_numpy()).min())
        isolation_note = (
            "That nearest-station gap is not especially large, so local AQI variation may also explain the error."
            if nearest < 5.0 else
            "The relatively large nearest-station gap may contribute to the error."
        )
        worst_note = (f"The largest test-station MAE was at station {sid} ({worst_meta['station_name']}): "
                      f"{station_metrics['mae']:.2f} AQI across {station_metrics['n_predictions']} held-out estimates. "
                      f"Its nearest station is about {nearest:.2f} km away. {isolation_note}")
    else:
        worst_note = "No per-station test errors were available to identify the largest-error station."

    train_table = pd.DataFrame([{"power": p, "k": config_label(k0), **m.summary()}
                                for (p, k0), m in train_results.items()]).sort_values("rmse")
    lines = ["| power | k neighbours | hours | station estimates | MAE (AQI) | RMSE (AQI) | R² | bias (AQI) |",
             "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in train_table.to_dict(orient="records"):
        lines.append(f"| {row['power']} | {row['k']} | {len(train_hours)} | {row['n_predictions']} | {row['mae']:.3f} | {row['rmse']:.3f} | {row['r2']:.3f} | {row['bias']:+.3f} |")
    result_line = f"| {power} | {config_label(k)} | {len(test_hours)} | {summary['n_predictions']} | {summary['mae']:.3f} | {summary['rmse']:.3f} | {summary['r2']:.3f} | {summary['bias']:+.3f} |"
    bounds_train = config["split_bounds_utc"]["train"]
    bounds_test = config["split_bounds_utc"]["test"]
    text = f"""# IDW spatial evaluation

## Method

The evaluation reads only the six columns listed in `docs/spatial_estimation.md#stations-and-coverage`, in chunks of {CHUNK_SIZE:,} rows. Time is grouped into UTC hours. Leave-one-station-out cross-validation hides each reporting station in a sampled hour and estimates its AQI from the remaining stations. Only training-period hours were used to select settings.

Training CV bounds from saved pipeline metadata: {bounds_train['start_utc']} through {bounds_train['end_utc']}. Test bounds: {bounds_test['start_utc']} through {bounds_test['end_utc']}. A valid sampled hour has at least {MIN_STATIONS_PER_HOUR} reporting stations. Selected {len(train_hours)} training hours and {len(test_hours)} separate test hours (up to {SAMPLE_HOURS} per split; seed {SEED}).

The tested IDW formula uses weights `1 / distance_km**power`; a station within 0.1 km returns its observed value. Tested powers were 1, 2, and 3, with all stations or the nearest 5 or 8. Settings were selected by lowest pooled training CV RMSE. Test hours did not affect selection.

## Training cross-validation settings

| power | k neighbours | hours | station estimates | MAE (AQI) | RMSE (AQI) | R² | bias (AQI) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(lines[2:])}

Selected setting: **power={power}, k={config_label(k)}** (lowest training CV RMSE).

## Held-out test result

| power | k neighbours | hours | station estimates | MAE (AQI) | RMSE (AQI) | R² | bias (AQI) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
{result_line}

MAE is the average absolute AQI error; RMSE penalizes larger misses more; R² compares against predicting the test mean; bias is prediction minus observed AQI.

## Where it errs most

{worst_note} The table in `ml/outputs/idw_cv_results.csv` contains every training configuration and the selected configuration's test result. Sparse spatial coverage can make estimates less reliable, especially when nearby stations are absent or differ sharply from the hidden station.

## Interpretation limits

This is station-level spatial interpolation evaluated from the existing station readings. It does not establish accuracy between stations beyond the tested held-out stations. AQI is derived from PM2.5. Station readings are irregular and station-hour observations are averaged if duplicates exist. The coverage area is approximate because it is estimated from a roughly 1 km grid over the station bounding box.
"""
    EVALUATION.parent.mkdir(parents=True, exist_ok=True)
    EVALUATION.write_text(text, encoding="utf-8")


def main() -> int:
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing cleaned training data: {INPUT}")
    config = read_config()
    train_bounds = parse_bounds(config, "train")
    test_bounds = parse_bounds(config, "test")
    progress("Scanning CSV in small chunks for station metadata and eligible hours")
    station_meta, hour_station_ids, train_hour_ids, test_hour_ids, coord_min, coord_max, total_rows = first_pass(train_bounds, test_bounds)
    min_lat, max_lat = coord_min["latitude"], coord_max["latitude"]
    min_lon, max_lon = coord_min["longitude"], coord_max["longitude"]
    all_station_counts = hour_station_ids
    train_candidates = eligible_hours(train_hour_ids, train_bounds)
    test_candidates = eligible_hours(test_hour_ids, test_bounds)
    train_hours = sample_hours(train_candidates, SAMPLE_HOURS, SEED)
    test_hours = sample_hours(test_candidates, SAMPLE_HOURS, SEED + 1)
    if not train_hours:
        raise ValueError("No training-period hours have at least eight reporting stations.")
    if not test_hours:
        raise ValueError("No test-period hours have at least eight reporting stations.")
    requested = set(train_hours) | set(test_hours)
    progress(f"Found {len(station_meta)} stations; eligible train/test hours={len(train_candidates)}/{len(test_candidates)}; sampling={len(train_hours)}/{len(test_hours)}")
    progress("Reading sampled hours only")
    sampled_values = second_pass(requested)

    progress("Running training leave-one-station-out cross-validation")
    powers, ks = (1, 2, 3), (None, 5, 8)
    train_results, _ = evaluate_hours(train_hours, sampled_values, station_meta, powers, ks)
    best = min(train_results, key=lambda key: train_results[key].summary()["rmse"])
    progress(f"Selected power={best[0]}, k={config_label(best[1])} on training CV RMSE={train_results[best].summary()['rmse']:.3f} AQI")

    progress("Evaluating selected IDW setting on separate test-period hours")
    test_results, test_station_totals = evaluate_hours(test_hours, sampled_values, station_meta,
                                                        powers, ks, selected=best, per_station=True)
    station_test = {sid: totals.summary() for sid, totals in test_station_totals.items()}
    del sampled_values, test_station_totals

    progress("Building 1 km coverage grid and coverage plot")
    stations, grid_lat, grid_lon, nearest_grid, coverage, lat_step, lon_step = coverage_analysis(
        station_meta, min_lat, max_lat, min_lon, max_lon)
    write_station_report(station_meta, all_station_counts, (min_lat, max_lat, min_lon, max_lon), coverage,
                         grid_lat, grid_lon, nearest_grid, lat_step, lon_step, total_rows)
    del stations, grid_lat, grid_lon, nearest_grid

    progress("Writing CSV metrics and evaluation report")
    write_evaluation(train_results, test_results, best, train_hours, test_hours,
                     station_meta, config, station_test)
    for (power, k), totals in train_results.items():
        print(f"train_cv power={power} k={config_label(k)} {totals.summary()}")
    print(f"selected_test power={best[0]} k={config_label(best[1])} {test_results[best].summary()}")
    progress(f"Wrote {REPORT}, {EVALUATION}, {RESULTS_CSV}, and {PLOT_DIR / 'coverage_gaps.png'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
