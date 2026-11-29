"""Evaluate saved sequence models using validation and test NPZs; outputs are metrics, plots, reports, forecast examples, and a final package."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from models import GRUForecaster, LSTMForecaster

ROOT = Path(__file__).resolve().parents[1]
ML = ROOT / "ml"
SEQ_DIR = ROOT / "data" / "processed" / "sequences"
PLOT_DIR = ML / "outputs" / "plots"
MODEL_DIR = ML / "outputs" / "models"
FINAL_DIR = MODEL_DIR / "final"
SCALER_PATH = ML / "outputs" / "seq_scalers.joblib"
CONFIG_PATH = ML / "outputs" / "seq_config.json"
SEED = 42
torch.set_num_threads(1)


def read_npz(split: str) -> dict[str, np.ndarray]:
    path = SEQ_DIR / f"B_{split}.npz"
    if not path.exists():
        raise FileNotFoundError(f"Missing sequence file: {path}")
    with np.load(path, allow_pickle=False) as archive:
        return {name: archive[name] for name in archive.files}


def field(data: dict[str, np.ndarray], *names: str) -> np.ndarray:
    for name in names:
        if name in data:
            return data[name]
    raise KeyError(f"Expected one of {names}; fields found: {list(data)}")


def load_model(name: str, n_features: int) -> torch.nn.Module:
    cls = LSTMForecaster if name == "lstm" else GRUForecaster
    model = cls(n_features=n_features, hidden_size=64, output_steps=24, dropout=0.2)
    checkpoint_path = MODEL_DIR / f"{name}_B.pt"
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    state = checkpoint.get("model_state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
    model.load_state_dict(state)
    model.eval()
    return model


def infer(model: torch.nn.Module, x: np.ndarray, target_mean: float, target_std: float,
          batch_size: int = 256) -> np.ndarray:
    parts = []
    with torch.no_grad():
        for start in range(0, len(x), batch_size):
            tx = torch.from_numpy(np.asarray(x[start:start + batch_size], dtype=np.float32))
            parts.append(model(tx).cpu().numpy())
    return np.concatenate(parts, axis=0) * target_std + target_mean


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    a, p = np.asarray(actual).ravel(), np.asarray(predicted).ravel()
    return {"MAE": float(mean_absolute_error(a, p)),
            "RMSE": float(np.sqrt(mean_squared_error(a, p))),
            "R2": float(r2_score(a, p))}


def metric_rows(actual: np.ndarray, predictions: dict[str, np.ndarray]) -> list[dict[str, object]]:
    rows = []
    horizons = (("1h", 0), ("3h", 2), ("6h", 5), ("24h", 23))
    for name, prediction in predictions.items():
        for label, index in horizons:
            row = {"method": name, "horizon": label, **metrics(actual[:, index], prediction[:, index])}
            rows.append(row)
        rows.append({"method": name, "horizon": "h1-h24 mean", **metrics(actual, prediction)})
    return rows


def savefig(fig: plt.Figure, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    bundle = joblib.load(SCALER_PATH)["B"]
    feature_scaler = bundle["feature_scaler"]
    target_mean, target_std = float(bundle["target_mean_aqi"]), float(bundle["target_std_aqi"])
    features = config["feature_sets"]["B"]["features"]
    print("Loading validation arrays and selecting by validation RMSE only...")
    val = read_npz("val")
    vx = field(val, "X", "x")
    vy = field(val, "y", "Y") * target_std + target_mean
    models = {name: load_model(name, len(features)) for name in ("lstm", "gru")}
    val_predictions = {name: infer(model, vx, target_mean, target_std) for name, model in models.items()}
    val_rmse = {name: metrics(vy, pred)["RMSE"] for name, pred in val_predictions.items()}
    chosen = min(val_rmse, key=val_rmse.get)
    print(f"Validation RMSE (AQI): LSTM={val_rmse['lstm']:.3f}; GRU={val_rmse['gru']:.3f}; selected={chosen.upper()}")

    package_config = {"chosen_model": chosen, "chosen_model_weights": f"{chosen}_B.pt", "features": "B",
                      "feature_sets": {"B": {"features": features}}, "input_window_hours": 24,
                      "horizons_hours": list(range(1, 25)), "scaler_paths": {"feature_and_target": "ml/outputs/seq_scalers.joblib"},
                      "source_config": "ml/outputs/seq_config.json", "device": "cpu", "random_seed": SEED}
    (FINAL_DIR / "seq_config.json").write_text(json.dumps(package_config, indent=2), encoding="utf-8")
    for candidate in ("lstm", "gru"):
        shutil.copy2(MODEL_DIR / f"{candidate}_B.pt", FINAL_DIR / f"{candidate}_B.pt")

    print("Evaluating held-out test arrays...")
    test = read_npz("test")
    x = field(test, "X", "x")
    actual = field(test, "y", "Y") * target_std + target_mean
    test_preds = {name: infer(model, x, target_mean, target_std) for name, model in models.items()}
    # Feature zero is standardized AQI at each input hour. The last input is t; input[t-23:t]
    # aligns with the 24 target hours one day earlier for the same-hour-yesterday baseline.
    input_aqi = x[:, :, 0] * float(feature_scaler.scale_[0]) + float(feature_scaler.mean_[0])
    test_preds["Persistence"] = np.repeat(input_aqi[:, -1, None], 24, axis=1)
    test_preds["Same-hour-yesterday"] = input_aqi.copy()
    test_preds["Blend"] = input_aqi.copy()
    test_preds["Blend"][:, :3] = test_preds["Persistence"][:, :3]
    rows = metric_rows(actual, test_preds)
    table = pd.DataFrame(rows)
    table["method"] = table["method"].replace({"lstm": "LSTM", "gru": "GRU"})
    print("\nTest metrics (AQI units except dimensionless R²):")
    print(table.to_string(index=False, formatters={k: (lambda v: f"{v:.3f}") for k in ("MAE", "RMSE", "R2")}))

    # Plot horizon MAE for each evaluated method.
    horizon_mae = {name: [metrics(actual[:, h], pred[:, h])["MAE"] for h in range(24)]
                   for name, pred in test_preds.items()}
    fig, ax = plt.subplots(figsize=(10, 5))
    for name, values in horizon_mae.items():
        ax.plot(range(1, 25), values, marker=".", label=name)
    ax.set(xlabel="Forecast horizon (hours)", ylabel="MAE (AQI)", title="Test MAE by forecast horizon")
    ax.grid(alpha=.25); ax.legend()
    savefig(fig, PLOT_DIR / "evaluation_mae_by_horizon.png")

    for name in ("lstm", "gru"):
        residual = test_preds[name] - actual
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.hist(residual.ravel(), bins=60, color="#4c78a8", alpha=.85)
        ax.axvline(0, color="black", linewidth=1)
        ax.set(xlabel="Prediction − actual (AQI)", ylabel="Count", title=f"{name.upper()} test residuals, all horizons")
        savefig(fig, PLOT_DIR / f"evaluation_{name}_residuals.png")

    stations = field(test, "station_id", "station_ids").astype(str)
    timestamps = pd.to_datetime(field(test, "target_start_timestamp", "target_start", "timestamp"), utc=True)
    unique, counts = np.unique(stations, return_counts=True)
    sample_stations = [s for s, _ in sorted(zip(unique, counts), key=lambda item: (-item[1], item[0]))[:3]]
    for station in sample_stations:
        idx = np.flatnonzero(stations == station)
        order = idx[np.argsort(timestamps[idx].asi8)]
        week_end = timestamps[order[0]] + pd.Timedelta(days=7)
        order = np.asarray([i for i in order if timestamps[i] <= week_end])
        fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
        for ax, h, label in ((axes[0], 0, "1-hour horizon"), (axes[1], 23, "24-hour horizon")):
            forecast_times = timestamps[order] + pd.Timedelta(hours=h)
            ax.plot(forecast_times, actual[order, h], label="Actual", color="black", linewidth=1.5)
            for model_name, pretty, color in (("lstm", "LSTM", "#4c78a8"), ("gru", "GRU", "#f58518")):
                ax.plot(forecast_times, test_preds[model_name][order, h], label=pretty, alpha=.85, color=color)
            ax.set_ylabel("AQI"); ax.set_title(label); ax.grid(alpha=.2); ax.legend()
        axes[-1].set_xlabel("Forecast target time (UTC)")
        fig.suptitle(f"Station {station}: actual vs forecasts, first test week")
        savefig(fig, PLOT_DIR / f"evaluation_station_{station}_forecast_week.png")

    station_rows = []
    for station in sorted(np.unique(stations)):
        idx = stations == station
        for method, pred in test_preds.items():
            station_rows.append({"station_id": station, "method": method,
                                 "MAE": metrics(actual[idx], pred[idx])["MAE"]})
    station_frame = pd.DataFrame(station_rows)
    fig, ax = plt.subplots(figsize=(14, 6))
    pivot = station_frame.pivot(index="station_id", columns="method", values="MAE")
    pivot.plot(kind="bar", ax=ax, width=.85)
    ax.set(xlabel="Station ID", ylabel="MAE (AQI)", title="Test MAE per station")
    ax.tick_params(axis="x", labelrotation=70); ax.grid(axis="y", alpha=.2)
    savefig(fig, PLOT_DIR / "evaluation_mae_per_station.png")

    # Forecast examples use the most recent complete validation window per station.
    print("Creating three sample forecasts from complete validation windows...")
    val_stations = field(val, "station_id", "station_ids").astype(str)
    val_times = pd.to_datetime(field(val, "target_start_timestamp", "target_start", "timestamp"), utc=True)
    val_unique, val_counts = np.unique(val_stations, return_counts=True)
    from predict import predict_next_24h
    sample_frames = []
    forecast_stations = [s for s, _ in sorted(zip(val_unique, val_counts), key=lambda z: (-z[1], z[0]))[:3]]
    for station in forecast_stations:
        station_idx = np.flatnonzero(val_stations == station)
        target_start = val_times[station_idx[np.argmax(val_times[station_idx].asi8)]]
        result = predict_next_24h(int(station), target_start - pd.Timedelta(hours=1))
        if isinstance(result, str):
            raise RuntimeError(f"Could not create sample forecast for station {station}: {result}")
        result.insert(1, "model", chosen.upper())
        sample_frames.append(result)
    forecast_path = ML / "outputs" / "forecast_sample.csv"
    pd.concat(sample_frames, ignore_index=True).to_csv(forecast_path, index=False)

    # Assemble one comparison table and reproducibility metadata.
    metric_json = {"selection": {"criterion": "validation RMSE only", "validation_rmse_aqi": val_rmse,
                                  "chosen_model": chosen, "features": "B"},
                   "test_metrics": rows,
                   "test_bias_mean_prediction_minus_actual_aqi": {
                       name: float((pred - actual).mean()) for name, pred in test_preds.items()},
                   "test_mae_by_station": station_frame.to_dict(orient="records"),
                   "test_station_count": int(len(np.unique(stations))),
                   "test_window_count": int(len(actual)),
                   "test_actual_mean_aqi": float(actual.mean()),
                   "baseline_comparison": {
                       "model_beats_persistence_mae": bool(metrics(actual, test_preds[chosen])["MAE"] < metrics(actual, test_preds["Persistence"])["MAE"]),
                       "model_beats_persistence_rmse": bool(metrics(actual, test_preds[chosen])["RMSE"] < metrics(actual, test_preds["Persistence"])["RMSE"])} }

    horizon_comparison = []
    for horizon_idx in (0, 2, 5, 23):
        baseline_names = ("Persistence", "Same-hour-yesterday", "Blend")
        baseline_scores = {name: metrics(actual[:, horizon_idx], test_preds[name][:, horizon_idx]) for name in baseline_names}
        best_baseline = min(baseline_names, key=lambda name: baseline_scores[name]["RMSE"])
        model_score = metrics(actual[:, horizon_idx], test_preds[chosen][:, horizon_idx])
        horizon_comparison.append({"horizon": f"{horizon_idx + 1}h", "model": chosen.upper(),
                                   "model_MAE_AQI": model_score["MAE"], "model_RMSE_AQI": model_score["RMSE"],
                                   "model_bias_AQI": float((test_preds[chosen][:, horizon_idx] - actual[:, horizon_idx]).mean()),
                                   "best_baseline": best_baseline,
                                   "baseline_MAE_AQI": baseline_scores[best_baseline]["MAE"],
                                   "baseline_RMSE_AQI": baseline_scores[best_baseline]["RMSE"],
                                   "beats_best_baseline_RMSE": bool(model_score["RMSE"] < baseline_scores[best_baseline]["RMSE"]),
                                   "beats_best_baseline_MAE": bool(model_score["MAE"] < min(score["MAE"] for score in baseline_scores.values()))})
    metric_json["chosen_model_horizon_comparison"] = horizon_comparison

    # Package both candidate weights and record selected weights/config.
    for name in ("lstm", "gru"):
        shutil.copy2(MODEL_DIR / f"{name}_B.pt", FINAL_DIR / f"{name}_B.pt")
    (FINAL_DIR / "metrics.json").write_text(json.dumps(metric_json, indent=2), encoding="utf-8")
    readme = ("AQI 24-hour forecast package\n\n"
              f"Selected model: {chosen.upper()} with feature set B. Selection used validation RMSE only ({val_rmse[chosen]:.4f} AQI).\n"
              "The package contains both candidate state dictionaries; the selected checkpoint is named in seq_config.json.\n"
              "Load ml/predict.py's predict_next_24h(station_id, as_of) from the project root. It reads the cleaned training history and scaler at the paths recorded in seq_config.json.\n"
              "Input is 24 consecutive hourly values for AQI, calendar encodings, temperature and humidity; missing values or time gaps return an error. Forecast AQI outputs are in original AQI units.\n"
              "All inference is CPU based. See metrics.json and docs/archive/mumbai_first_pass/model_evaluation.md for evaluation details and limitations.\n")
    (FINAL_DIR / "README.txt").write_text(readme, encoding="utf-8")

    # Report facts and data-derived observations.
    test_overall = {name: metrics(actual, pred) for name, pred in test_preds.items()}
    horizon_rmse = {name: [metrics(actual[:, h], pred[:, h])["RMSE"] for h in range(24)]
                    for name, pred in test_preds.items()}
    worst_h = {name: int(np.argmax(values) + 1) for name, values in horizon_rmse.items()}
    bias = metric_json["test_bias_mean_prediction_minus_actual_aqi"]
    per_station_model = station_frame[station_frame.method.isin(["lstm", "gru"])].groupby("station_id")["MAE"].mean()
    top_stations = per_station_model.nlargest(3)
    val_start = pd.Timestamp(config["split_bounds_utc"]["val"]["start_utc"])
    test_start = pd.Timestamp(config["split_bounds_utc"]["test"]["start_utc"])
    docs = ROOT / "docs" / "archive" / "mumbai_first_pass" / "model_evaluation.md"
    docs.parent.mkdir(parents=True, exist_ok=True)
    columns = list(table.columns)
    table_md = "| " + " | ".join(columns) + " |\n| " + " | ".join("---" for _ in columns) + " |\n"
    for record in table.to_dict(orient="records"):
        cells = [f"{record[col]:.3f}" if col in {"MAE", "RMSE", "R2"} else str(record[col]) for col in columns]
        table_md += "| " + " | ".join(cells) + " |\n"
    history = pd.read_csv(ROOT / "data" / "processed" / "train_clean.csv", usecols=["timestamp", "aqi_pm25"])
    history["timestamp"] = pd.to_datetime(history["timestamp"], utc=True, errors="coerce")
    train_bounds = config["split_bounds_utc"]["train"]
    test_bounds = config["split_bounds_utc"]["test"]
    train_mask = history["timestamp"].between(pd.Timestamp(train_bounds["start_utc"]), pd.Timestamp(train_bounds["end_utc"]))
    test_mask = history["timestamp"].between(pd.Timestamp(test_bounds["start_utc"]), pd.Timestamp(test_bounds["end_utc"]))
    train_mean = float(history.loc[train_mask, "aqi_pm25"].mean())
    split_test_mean = float(history.loc[test_mask, "aqi_pm25"].mean())
    selected_pretty = chosen.upper()
    beats = metric_json["baseline_comparison"]["model_beats_persistence_rmse"]
    horizon_table = "| Horizon | GRU MAE (AQI) | GRU RMSE (AQI) | GRU bias (AQI) | Best baseline by RMSE | Baseline MAE | Baseline RMSE | Beats baseline? |\n| --- | ---: | ---: | ---: | --- | ---: | ---: | --- |\n"
    for item in horizon_comparison:
        verdict = "Yes" if item["beats_best_baseline_RMSE"] else "No"
        horizon_table += f"| {item['horizon']} | {item['model_MAE_AQI']:.3f} | {item['model_RMSE_AQI']:.3f} | {item['model_bias_AQI']:+.3f} | {item['best_baseline']} | {item['baseline_MAE_AQI']:.3f} | {item['baseline_RMSE_AQI']:.3f} | **{verdict}** |\n"
    report = f"""# Model evaluation

## Setup

The LSTM and GRU each use two recurrent layers, hidden size 64, dropout 0.2 and a linear 24-output head. Both were trained on feature set B (AQI, hour/month sine and cosine, temperature and humidity), with CPU-only PyTorch, seed {SEED}, Adam at 0.001, Huber loss, batch size 128, gradient clipping at 1.0, ReduceLROnPlateau and early stopping (patience 10, maximum 100 epochs). The saved checkpoints and epoch logs are under `ml/outputs/models/`.

## Validation-only model selection

The model was selected by validation RMSE only. LSTM validation RMSE was {val_rmse['lstm']:.3f} AQI; GRU validation RMSE was {val_rmse['gru']:.3f} AQI. The selected model is **{selected_pretty}**. The test split was not used for selection.

## Held-out test results

All rows below use the same {len(actual):,} test windows. MAE and RMSE are in AQI units; R² is dimensionless. The h1–h24 row pools all forecast outputs. Blend uses persistence at h1–h3 and same-hour-yesterday at h4–h24.

{table_md}

![Test MAE by horizon](../ml/outputs/plots/evaluation_mae_by_horizon.png)

![Test MAE per station](../ml/outputs/plots/evaluation_mae_per_station.png)

### Numeric observations

1. The validation-only selection chose **{selected_pretty}** ({val_rmse[chosen]:.2f} AQI validation RMSE).
2. The worst RMSE horizon was h{worst_h['lstm']} for LSTM ({max(horizon_rmse['lstm']):.2f} AQI) and h{worst_h['gru']} for GRU ({max(horizon_rmse['gru']):.2f} AQI); persistence peaked at h{worst_h['Persistence']}, while same-hour-yesterday peaked at h{worst_h['Same-hour-yesterday']}.
3. The highest mean MAE stations across the two neural models were {', '.join(f'{sid} ({value:.2f} AQI)' for sid, value in top_stations.items())}.
4. Mean residual (prediction minus actual) was {bias['lstm']:.2f} AQI for LSTM and {bias['gru']:.2f} AQI for GRU; positive values indicate overprediction and negative values underprediction.
5. {selected_pretty} test MAE/RMSE were {test_overall[chosen]['MAE']:.2f}/{test_overall[chosen]['RMSE']:.2f} AQI versus persistence at {test_overall['Persistence']['MAE']:.2f}/{test_overall['Persistence']['RMSE']:.2f} AQI.
6. Train-period mean AQI was {train_mean:.2f}, compared with {split_test_mean:.2f} in the test period ({split_test_mean-train_mean:+.2f} AQI); the saved splits identify the train period as monsoon and the Oct 28–Nov 18 test period as post-monsoon, a distribution shift.

### Chosen model versus best baseline by horizon

For this comparison, the best baseline at each horizon is the one with the lowest RMSE among Persistence, Same-hour-yesterday, and Blend. MAE is shown too, and the report gives both metrics so the winner is clear.

{horizon_table}

Bias is prediction minus actual AQI. A positive value means overprediction; a negative value means underprediction. The GRU {"beats" if horizon_comparison[0]['beats_best_baseline_RMSE'] else "does not beat"} the best baseline at 1h, {"beats" if horizon_comparison[1]['beats_best_baseline_RMSE'] else "does not beat"} it at 3h, {"beats" if horizon_comparison[2]['beats_best_baseline_RMSE'] else "does not beat"} it at 6h, and {"beats" if horizon_comparison[3]['beats_best_baseline_RMSE'] else "does not beat"} it at 24h by RMSE. This baseline comparison remains central: aggregate MAE/RMSE are also shown above.

### Baseline conclusion

{"The selected model beats persistence on both overall test MAE and RMSE." if test_overall[chosen]['MAE'] < test_overall['Persistence']['MAE'] and beats else "The selected model does not beat persistence on both overall test MAE and RMSE. This is a clear baseline limitation; the recurrent model should not be presented as a reliable improvement over persistence."}

## Plots

Three high-window-count test stations are shown over their first test week for h1 and h24: {', '.join(sample_stations)}. Residual histograms and per-horizon/per-station comparisons are saved in `ml/outputs/plots/`.

## Forecast helper and package

`ml/predict.py` exposes `predict_next_24h(station_id, as_of)`. It forms a 24-hour UTC window from `data/processed/train_clean.csv`, applies the saved feature scaler, runs the selected checkpoint on CPU, and returns 24 timestamps and AQI values in original units. A missing/non-hourly window or missing feature returns an error rather than an estimated value. Three sample forecasts from complete validation windows are in `ml/outputs/forecast_sample.csv`.

The final package is in `ml/outputs/models/final/` and contains both candidate weights, selected model metadata in `seq_config.json`, `metrics.json`, and `README.txt`.

## Distribution shift and limitations

Training data is real OpenAQ hourly station data with PM2.5-derived US EPA AQI. The held-out Oct 28–Nov 18 period is post-monsoon and has higher AQI than the monsoon training period. That shift limits generalization claims. Windows are station observations and adjacent windows overlap. Feature set B requires temperature and humidity availability. This evaluation does not establish causal effects or performance for other AQI definitions.

The live set was **not evaluated**: it has only 27 rows, uses a different AQI definition, and has no pollutant measurements. A preliminary live check needs at least 72 consecutive hourly rows at one location, with an AQI definition aligned to training and the required model inputs present.
"""
    docs.write_text(report, encoding="utf-8")
    print(f"\nWrote {docs}")
    print(f"Wrote {forecast_path}; package: {FINAL_DIR}")
    print(f"Plots saved under {PLOT_DIR}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Evaluation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
