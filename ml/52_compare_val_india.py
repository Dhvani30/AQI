"""Compare saved India forecasters and baselines on validation windows only."""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from models import GRUForecaster, LSTMForecaster

ROOT = Path(__file__).resolve().parents[1]
SEQ = ROOT / "data" / "india" / "seq"
MODELS = ROOT / "ml" / "outputs" / "models_india"
REPORT = ROOT / "ml" / "outputs" / "reports" / "india_val_comparison.md"
PLOTS = ROOT / "ml" / "outputs" / "plots"
BATCH = 2048
HORIZONS = {"1h": 0, "3h": 2, "6h": 5, "12h": 11, "24h": 23}


def metrics(actual: np.ndarray, prediction: np.ndarray) -> dict[str, float]:
    error = np.asarray(prediction, dtype=np.float64) - np.asarray(actual, dtype=np.float64)
    mae = float(np.mean(np.abs(error)))
    rmse = float(np.sqrt(np.mean(np.square(error))))
    variance = float(np.sum(np.square(actual - np.mean(actual))))
    r2 = 1.0 - float(np.sum(np.square(error))) / variance if variance > 0 else float("nan")
    return {"mae": mae, "rmse": rmse, "r2": r2, "bias": float(np.mean(error))}


def fmt(value: float) -> str:
    return "—" if not np.isfinite(value) else f"{value:.3f}"


def metric_row(actual: np.ndarray, pred: np.ndarray, horizon: int) -> dict[str, float]:
    if horizon < 0:
        return metrics(actual.reshape(-1), pred.reshape(-1))
    return metrics(actual[:, horizon], pred[:, horizon])


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    return "| " + " | ".join(headers) + " |\n|" + "|".join(["---"] * len(headers)) + "|\n" + "\n".join(
        "| " + " | ".join(row) + " |" for row in rows
    )


def load_predict(model_name: str, feature: str, x_path: Path, ckpt_path: Path) -> np.ndarray:
    x = np.load(x_path, mmap_mode="r")
    checkpoint = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    cls = GRUForecaster if model_name == "gru" else LSTMForecaster
    model = cls(len(checkpoint["feature_mean"]), hidden_size=int(checkpoint["hidden_size"]),
                output_steps=24, dropout=float(checkpoint["dropout"]))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    mean = np.asarray(checkpoint["feature_mean"], dtype=np.float32)
    std = np.maximum(np.asarray(checkpoint["feature_std"], dtype=np.float32), 1e-8)
    last = pd.read_parquet(SEQ / f"{feature}_val_meta.parquet", columns=["last_input_aqi"])[
        "last_input_aqi"].to_numpy(dtype=np.float32)
    prediction = np.empty((len(x), 24), dtype=np.float32)
    target_mean, target_std = float(checkpoint["target_mean"]), float(checkpoint["target_std"])
    with torch.inference_mode():
        for start in range(0, len(x), BATCH):
            end = min(start + BATCH, len(x))
            xb = np.array(x[start:end], dtype=np.float32, copy=True)
            xb -= mean
            xb /= std
            raw = model(torch.from_numpy(xb)).numpy()
            prediction[start:end] = raw * target_std + target_mean + last[start:end, None]
    del model, checkpoint, x
    return prediction


def main() -> None:
    torch.set_num_threads(max(1, (torch.get_num_threads())))
    models = [(m, f) for f in ("A", "B") for m in ("gru", "lstm")]
    result_by_feature: dict[str, dict[str, np.ndarray]] = {}
    meta_by_feature: dict[str, pd.DataFrame] = {}
    actual_by_feature: dict[str, np.ndarray] = {}
    for feature in ("A", "B"):
        print(f"Loading validation set {feature}...", flush=True)
        x = np.load(SEQ / f"{feature}_val_X.npy", mmap_mode="r")
        actual = np.asarray(np.load(SEQ / f"{feature}_val_Y.npy", mmap_mode="r"), dtype=np.float32)
        meta = pd.read_parquet(SEQ / f"{feature}_val_meta.parquet")
        if len(x) != len(meta) or len(actual) != len(meta):
            raise ValueError(f"Validation arrays and metadata lengths do not match for {feature}")
        result: dict[str, np.ndarray] = {
            "Persistence": np.repeat(np.asarray(x[:, -1, 0], dtype=np.float32)[:, None], 24, axis=1),
            "Same-hour-yesterday": np.asarray(x[:, :, 0], dtype=np.float32).copy(),
        }
        result["Blend"] = result["Same-hour-yesterday"].copy()
        result["Blend"][:, :3] = result["Persistence"][:, :3]
        for model_name in ("gru", "lstm"):
            label = model_name.upper()
            ckpt = MODELS / f"{model_name}_{feature}_delta_s42.pt"
            if not ckpt.exists():
                raise FileNotFoundError(ckpt)
            print(f"Predicting {label}/{feature} in batches of {BATCH}...", flush=True)
            result[label] = load_predict(model_name, feature, SEQ / f"{feature}_val_X.npy", ckpt)
        result_by_feature[feature] = result
        meta_by_feature[feature] = meta
        actual_by_feature[feature] = actual
        del x

    summaries: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    report = ["# India validation comparison", "",
              "Validation windows only; no test arrays or test metadata were opened. Predictions were made in batches of 2,048. "
              "AQI errors are prediction minus actual. The `Mean h1–h24` row is the arithmetic mean of the 24 horizon-specific metric values. "
              "Improvement percentages are reductions in RMSE; positive values indicate lower RMSE than the comparator.", ""]
    plot_series = []
    for feature in ("A", "B"):
        actual, predictions = actual_by_feature[feature], result_by_feature[feature]
        summaries[feature] = {}
        report.extend([f"## Feature set {feature}", ""])
        methods = ["GRU", "LSTM", "Persistence", "Same-hour-yesterday", "Blend"]
        summaries[feature] = {name: {} for name in methods}
        horizon_indices: list[tuple[str, int]] = list(HORIZONS.items()) + [("Mean h1–h24", -1)]
        rows = []
        for method in methods:
            pred = predictions[method]
            for h_name, h_idx in horizon_indices:
                m = metric_row(actual, pred, h_idx)
                summaries[feature][method][h_name] = m
                persistence_rmse = metric_row(actual, predictions["Persistence"], h_idx)["rmse"]
                baseline_name = min(("Persistence", "Same-hour-yesterday", "Blend"),
                                    key=lambda n: metric_row(actual, predictions[n], h_idx)["rmse"])
                best_baseline_rmse = metric_row(actual, predictions[baseline_name], h_idx)["rmse"]
                imp_p = 100 * (persistence_rmse - m["rmse"]) / persistence_rmse
                imp_b = 100 * (best_baseline_rmse - m["rmse"]) / best_baseline_rmse
                rows.append([method, h_name, fmt(m["mae"]), fmt(m["rmse"]), fmt(m["r2"]), fmt(m["bias"]),
                             baseline_name if method in ("GRU", "LSTM") else "—",
                             f"{imp_p:+.2f}%" if method in ("GRU", "LSTM") else "—",
                             f"{imp_b:+.2f}%" if method in ("GRU", "LSTM") else "—"])
            plot_series.append((f"{method} ({feature})", [summaries[feature][method][h]["mae"] for h, _ in list(HORIZONS.items())]))
        report.append(markdown_table(["Method", "Horizon", "MAE", "RMSE", "R²", "Bias", "Best baseline", "RMSE improvement vs persistence", "RMSE improvement vs best baseline"], rows))
        report.append("")

    # Select the global model with the lowest mean h1–h24 RMSE on its own feature set.
    candidate_models = [(summaries[f][m]["Mean h1–h24"]["rmse"], f, m) for f in ("A", "B") for m in ("GRU", "LSTM")]
    _, best_feature, best_model = min(candidate_models)
    best_label = f"{best_model} ({best_feature})"
    best_pred = result_by_feature[best_feature][best_model]
    best_actual = actual_by_feature[best_feature]
    best_meta = meta_by_feature[best_feature].copy()
    best_meta["first_target_timestamp"] = pd.to_datetime(best_meta["first_target_timestamp"], utc=True)
    errors = best_pred.astype(np.float64) - best_actual.astype(np.float64)
    baseline_rmse = {h: min(metric_row(best_actual, result_by_feature[best_feature][b], hidx)["rmse"]
                            for b in ("Persistence", "Same-hour-yesterday", "Blend"))
                     for h, hidx in HORIZONS.items()}
    report.extend(["## Best model versus best baseline by horizon", "",
                   f"The breakdown model is **{best_label}**, selected as the model with the lowest mean h1–h24 RMSE among the four checkpoints (each evaluated on its own feature-set validation windows).", ""])
    verdict_rows = []
    for h, idx in HORIZONS.items():
        rmse = metric_row(best_actual, best_pred, idx)["rmse"]
        verdict_rows.append([h, fmt(rmse), fmt(baseline_rmse[h]), "Yes" if rmse < baseline_rmse[h] else "No"])
    report.append(markdown_table(["Horizon", f"{best_label} RMSE", "Best baseline RMSE", "Model beats baseline?"], verdict_rows))
    report.append("")

    report.extend(["## Best-model breakdown", "", "Monthly groups use each window's first target timestamp; station error aggregates all 24 target horizons. "
                   "Highest-error stations are ranked by mean absolute error over their windows and horizons.", ""])
    month_rows = []
    timestamps = best_meta["first_target_timestamp"]
    for month in (7, 8, 9):
        mask = timestamps.dt.month.to_numpy() == month
        label = f"2026-{month:02d}"
        m = metrics(best_actual[mask], best_pred[mask]) if mask.any() else {"mae": np.nan, "rmse": np.nan}
        month_rows.append([label, str(int(mask.sum())), fmt(m["mae"]), fmt(m["rmse"])])
    report.extend(["### Jul–Sep 2026", "", markdown_table(["Month (first target)", "Windows", "MAE", "RMSE"], month_rows), ""])

    station_ids = best_meta["station_id"].to_numpy()
    station_groups = []
    for station_id in pd.unique(station_ids):
        mask = station_ids == station_id
        station_groups.append({"station_id": station_id, "city": str(best_meta.loc[mask, "city"].iloc[0]),
                               "windows": int(mask.sum()), "mae": float(np.mean(np.abs(errors[mask]))),
                               "rmse": float(np.sqrt(np.mean(np.square(errors[mask]))))})
    by_windows = sorted(station_groups, key=lambda s: (-s["windows"], str(s["station_id"])))[:10]
    by_error = sorted(station_groups, key=lambda s: (-s["mae"], str(s["station_id"])))[:10]
    for title, selected in (("10 stations with the most windows", by_windows), ("10 stations with the highest MAE", by_error)):
        rows = [[str(s["station_id"]), s["city"], str(s["windows"]), fmt(s["mae"]), fmt(s["rmse"])] for s in selected]
        report.extend([f"### {title}", "", markdown_table(["Station ID", "City", "Windows", "MAE", "RMSE"], rows), ""])

    city = best_meta["city"].fillna("Unknown").astype(str).str.strip().str.casefold()
    city_rows = []
    for label, names in (("Mumbai", {"mumbai"}), ("Delhi", {"delhi", "new delhi"})):
        mask = city.isin(names).to_numpy()
        if mask.any():
            m = metrics(best_actual[mask], best_pred[mask])
            station_count = best_meta.loc[mask, "station_id"].nunique()
            city_rows.append([label, str(station_count), str(int(mask.sum())), fmt(m["mae"]), fmt(m["rmse"])])
        else:
            city_rows.append([label, "0", "0", "—", "—"])
    report.extend(["### Mumbai versus Delhi", "", markdown_table(["City", "Stations", "Windows", "MAE", "RMSE"], city_rows), ""])

    # Average MAE across models/baselines for matching feature windows; curves retain individual lines.
    PLOTS.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(10, 6))
    xs = list(HORIZONS.keys())
    for label, values in plot_series:
        plt.plot(xs, values, marker="o", linewidth=1.7, label=label)
    plt.xlabel("Forecast horizon")
    plt.ylabel("MAE (AQI units)")
    plt.title("India validation MAE by horizon")
    plt.grid(alpha=0.25)
    plt.legend(ncol=2, fontsize=8)
    plt.tight_layout()
    mae_plot = PLOTS / "india_val_mae_by_horizon.png"
    plt.savefig(mae_plot, dpi=160)
    plt.close()

    plt.figure(figsize=(9, 5))
    plt.hist(errors.reshape(-1), bins=70, color="#3976a8", alpha=0.85)
    plt.axvline(0, color="black", linewidth=1)
    plt.xlabel("Prediction − actual AQI")
    plt.ylabel("Target count")
    plt.title(f"Validation residuals: {best_label}")
    plt.tight_layout()
    residual_plot = PLOTS / "india_val_best_residual_histogram.png"
    plt.savefig(residual_plot, dpi=160)
    plt.close()

    report.extend(["## Plots", "", f"- MAE by horizon: `{mae_plot.relative_to(ROOT).as_posix()}`",
                   f"- Best-model residual histogram: `{residual_plot.relative_to(ROOT).as_posix()}`", ""])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(report), encoding="utf-8")
    print(f"Best mean-horizon RMSE model: {best_label}", flush=True)
    print("Best model vs best baseline by horizon:", flush=True)
    for row in verdict_rows:
        print(f"  {row[0]}: model RMSE={row[1]}, baseline RMSE={row[2]}, beats={row[3]}", flush=True)
    print(f"Report: {REPORT}; plots: {mae_plot}, {residual_plot}", flush=True)


if __name__ == "__main__":
    main()
