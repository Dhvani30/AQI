"""Compare held-out station AQI estimates from IDW and ordinary kriging."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from spatial import idw_estimate, kriging_estimate

BASE = ROOT / "ml" / "20_stations_idw.py"
OUT = ROOT / "ml" / "outputs"
OUT.mkdir(parents=True, exist_ok=True)


def load_idw_module():
    spec = importlib.util.spec_from_file_location("stations_idw", BASE)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def metrics(rows):
    if not rows:
        return {"n_predictions": 0, "mae": None, "rmse": None, "r2": None, "bias": None}
    actual = np.asarray([r[0] for r in rows], dtype=np.float64)
    predicted = np.asarray([r[1] for r in rows], dtype=np.float64)
    error = predicted - actual
    variance = float(np.sum((actual - actual.mean()) ** 2))
    return {"n_predictions": len(rows), "mae": float(np.mean(np.abs(error))),
            "rmse": float(np.sqrt(np.mean(error ** 2))),
            "r2": float(1 - np.sum(error ** 2) / variance) if variance > 0 else None,
            "bias": float(np.mean(error))}


def evaluate(hours, values, metadata, power, k, period):
    common = []
    per_station = defaultdict(lambda: {"idw": [], "kriging": []})
    failed_kriging = 0
    for hi, hour in enumerate(hours, 1):
        records = []
        for sid, value in values.get(hour, {}).items():
            meta = metadata[sid]
            records.append({"station_id": sid, "latitude": float(meta["latitude"]),
                            "longitude": float(meta["longitude"]), "aqi_pm25": float(value["aqi_pm25"])})
        frame = pd.DataFrame.from_records(records)
        if len(frame) < 8:
            continue
        for idx, target in frame.iterrows():
            others = frame.loc[frame.index != idx]
            truth = float(target["aqi_pm25"])
            idw = idw_estimate(float(target.latitude), float(target.longitude), others, power=power, k=k)
            try:
                # PyKrige fits a spherical variogram independently for each hour/fold
                # from the visible stations; the held-out station never participates.
                kriging = kriging_estimate(float(target.latitude), float(target.longitude), others,
                                           variogram="spherical")
            except (ValueError, RuntimeError, np.linalg.LinAlgError, FloatingPointError):
                failed_kriging += 1
                continue
            if not (np.isfinite(idw) and np.isfinite(kriging)):
                failed_kriging += 1
                continue
            common.append((truth, float(idw), float(kriging), int(target.station_id)))
            per_station[int(target.station_id)]["idw"].append((truth, float(idw)))
            per_station[int(target.station_id)]["kriging"].append((truth, float(kriging)))
        if hi % 25 == 0:
            print(f"[{period}] processed {hi}/{len(hours)} sampled hours; paired estimates={len(common)}", flush=True)
    result = {}
    for method, column in (("idw", 1), ("ordinary_kriging", 2)):
        result[method] = metrics([(r[0], r[column]) for r in common])
    return result, common, per_station, failed_kriging


def main():
    idw = load_idw_module()
    config = idw.read_config()
    train_bounds, test_bounds = idw.parse_bounds(config, "train"), idw.parse_bounds(config, "test")
    print("Reading station-hour index in chunks", flush=True)
    metadata, _all, train_ids, test_ids, *_ = idw.first_pass(train_bounds, test_bounds)
    train_hours = idw.sample_hours(idw.eligible_hours(train_ids, train_bounds), idw.SAMPLE_HOURS, idw.SEED)
    test_hours = idw.sample_hours(idw.eligible_hours(test_ids, test_bounds), idw.SAMPLE_HOURS, idw.SEED + 1)
    values = idw.second_pass(set(train_hours) | set(test_hours))
    idw_results = pd.read_csv(OUT / "idw_cv_results.csv")
    choices = idw_results.loc[idw_results["period"] == "train_cv"].sort_values("rmse")
    chosen = choices.iloc[0]
    power = int(chosen["power"])
    k = None if str(chosen["k"]) == "all" else int(chosen["k"])
    print(f"IDW training-selected setting: power={power}, k={k}; sampled hours match ml/20_stations_idw.py", flush=True)
    train, train_pairs, train_station, train_failed = evaluate(train_hours, values, metadata, power, k, "train")
    test, test_pairs, test_station, test_failed = evaluate(test_hours, values, metadata, power, k, "test")
    station_rows = []
    wins = 0
    compared = 0
    for sid, methods in test_station.items():
        mi, mk = metrics(methods["idw"]), metrics(methods["kriging"])
        station_rows.append({"station_id": sid, "n_common": min(mi["n_predictions"], mk["n_predictions"]),
                             "idw_mae": mi["mae"], "kriging_mae": mk["mae"]})
        if mi["mae"] is not None and mk["mae"] is not None:
            compared += 1
            wins += int(mk["mae"] < mi["mae"])
    pd.DataFrame(station_rows).sort_values("station_id").to_csv(OUT / "spatial_station_comparison.csv", index=False)
    rows = []
    for split, result in (("train_cv", train), ("test", test)):
        for method, score in result.items():
            rows.append({"period": split, "method": method, **score})
    pd.DataFrame(rows).to_csv(OUT / "spatial_comparison_results.csv", index=False, float_format="%.6f")
    train_kriging = train["ordinary_kriging"]["rmse"]
    train_idw = train["idw"]["rmse"]
    selected_method = "kriging" if train_kriging is not None and train_kriging < train_idw else "idw"
    station_frame = pd.DataFrame(station_rows)
    worst_idw = station_frame.loc[station_frame["idw_mae"].idxmax()]
    worst_kriging = station_frame.loc[station_frame["kriging_mae"].idxmax()]
    worst_idw_id, worst_kriging_id = int(worst_idw["station_id"]), int(worst_kriging["station_id"])
    worst_idw_name = metadata[worst_idw_id].get("station_name", "Unknown")
    worst_kriging_name = metadata[worst_kriging_id].get("station_name", "Unknown")
    spatial_config = {"selected_method": selected_method, "selection_metric": "training_cv_rmse",
                      "idw_power": power, "idw_k": k, "variogram_model": "spherical",
                      "variogram_fit": "PyKrige automatic per-hour fit on visible stations; held-out station excluded",
                      "test_used_for_selection": False}
    (OUT / "spatial_config.json").write_text(json.dumps(spatial_config, indent=2), encoding="utf-8")
    pd.DataFrame(test_pairs, columns=["actual", "idw", "kriging", "station_id"]).to_csv(OUT / "spatial_paired_test.csv", index=False)
    def table_rows(split, results):
        return "\n".join(f"| {split} | {method} | {score['n_predictions']} | {score['mae']:.3f} | {score['rmse']:.3f} | {score['r2']:.3f} | {score['bias']:+.3f} |"
                         for method, score in results.items())
    text = f"""# Spatial method comparison: IDW and ordinary kriging

## Evaluation method

PyKrige {__import__('pykrige').__version__} ordinary kriging was used with a spherical variogram. PyKrige fits the variogram separately for each sampled hour and leave-one-station-out fold, using only the visible stations. The held-out station is excluded from the variogram fit. The training and test hours and station readings are the exact same deterministic samples as `ml/20_stations_idw.py` (300 hours per split, seed 20261127 and 20261128); both scores below use paired successful estimates only. IDW settings were selected by training CV RMSE (power={power}, k={('all' if k is None else k)}). Kriging is selected for `auto` only if its training CV RMSE is lower; test scores do not select the method.

## Metrics (AQI units)

| split | method | paired station estimates | MAE | RMSE | R² | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
{table_rows('train CV', train)}
{table_rows('test', test)}

On the test period, kriging has lower per-station MAE for **{wins} of {compared}** stations with enough paired predictions. The station-level comparison is in `ml/outputs/spatial_station_comparison.csv`. Kriging failures/skipped pairs: {train_failed} in train CV and {test_failed} in test; metrics use only common successful predictions.

## Strengths and limits

- **IDW** is simple, quick, and stable. It uses only distance and readings, so it makes few structural assumptions. It cannot model spatial correlation or local trends; it can smooth sharp local differences and perform poorly where the held-out station behaves differently from nearby sites.
- **Ordinary kriging** models spatial dependence through a variogram and can account for the spatial correlation pattern. Here the spherical variogram is fitted from each hour's visible stations. With few or clustered stations, the variogram can be poorly identified and estimates can be unstable or fail; it also assumes a locally constant mean and isotropic spatial relationship.
- Both methods are evaluated at hidden monitoring stations, not at arbitrary unsensed locations. The station network and time sampling limit how widely the scores generalize. AQI here is derived from PM2.5.

## Error patterns and recommendation

The strongest recommendation supported by these results is **{selected_method.upper()}**, because it had the lower training-CV RMSE ({train_idw:.3f} AQI for IDW; {train_kriging:.3f} AQI for kriging). On the separate test set, IDW has RMSE {test['idw']['rmse']:.3f} and kriging {test['ordinary_kriging']['rmse']:.3f} AQI; the test comparison is descriptive and did not determine the selection. The largest station-level test MAEs were at {worst_idw_name} (station {worst_idw_id}, IDW MAE {worst_idw['idw_mae']:.2f}) and {worst_kriging_name} (station {worst_kriging_id}, kriging MAE {worst_kriging['kriging_mae']:.2f}). Those locations show where each method had its largest sampled errors; the data do not establish whether isolation or abrupt local AQI differences caused them.

`estimate_aqi(..., method="auto")` uses the training-selected method from `ml/outputs/spatial_config.json`; it refuses to estimate with fewer than three reporting stations or when the nearest is over 25 km away. Confidence labels are distance-based coverage indicators, not calibrated prediction intervals.
"""
    report_path = ROOT / "ml" / "outputs" / "reports" / "spatial_comparison.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(text, encoding="utf-8")
    print(f"train_cv: IDW {train['idw']}; ordinary kriging {train['ordinary_kriging']}", flush=True)
    print(f"test: IDW {test['idw']}; ordinary kriging {test['ordinary_kriging']}", flush=True)
    print(f"Kriging station wins on test: {wins}/{compared}; auto method={selected_method}", flush=True)
    print("Wrote ml/outputs/reports/spatial_comparison.md and ml/outputs/spatial_comparison_results.csv", flush=True)


if __name__ == "__main__":
    main()
