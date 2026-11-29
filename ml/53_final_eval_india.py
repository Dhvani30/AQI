"""Select a model on validation, then evaluate the selected ensemble once on test."""
from __future__ import annotations

import json
import math
import shutil
import time
from collections import defaultdict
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
CLEAN = ROOT / "data" / "india" / "clean"
MODEL_DIR = ROOT / "ml" / "outputs" / "models_india"
FINAL_DIR = MODEL_DIR / "final"
SCALERS_PATH = ROOT / "ml" / "outputs" / "india_scalers.json"
PLOTS = ROOT / "ml" / "outputs" / "plots"
REPORT = ROOT / "ml" / "outputs" / "reports" / "india_model_evaluation.md"
SEEDS = (42, 43, 44)
BATCH = 2048
HORIZONS = {"1h": 0, "3h": 2, "6h": 5, "12h": 11, "24h": 23}
FEATURE_NAMES = ["aqi_pm25", "hour_sin", "hour_cos", "month_sin", "month_cos", "temperature", "humidity"]


def metrics(actual: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    a = np.asarray(actual, dtype=np.float64).reshape(-1)
    e = np.asarray(pred, dtype=np.float64).reshape(-1) - a
    ss_tot = float(np.square(a - a.mean()).sum()) if a.size else 0.0
    return {"mae": float(np.abs(e).mean()), "rmse": float(np.sqrt(np.square(e).mean())),
            "r2": 1.0 - float(np.square(e).sum()) / ss_tot if ss_tot else float("nan"),
            "bias": float(e.mean())}


def fmt(x: float) -> str:
    return f"{x:.3f}" if np.isfinite(x) else "—"


def row_metrics(actual: np.ndarray, pred: np.ndarray, h: int) -> dict[str, float]:
    if h < 0:
        result = [row_metrics(actual, pred, i) for i in range(24)]
        return {name: float(np.mean([x[name] for x in result])) for name in ("mae", "rmse", "r2", "bias")}
    return metrics(actual[:, h], pred[:, h])


def make_model(kind: str, checkpoint: dict):
    cls = GRUForecaster if kind == "gru" else LSTMForecaster
    model = cls(len(checkpoint["feature_mean"]), hidden_size=int(checkpoint["hidden_size"]),
                output_steps=24, dropout=float(checkpoint["dropout"]))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    return model


def predict_batch(model, xb: np.ndarray, checkpoint: dict, last: np.ndarray) -> np.ndarray:
    mean = np.asarray(checkpoint["feature_mean"], dtype=np.float32)
    std = np.maximum(np.asarray(checkpoint["feature_std"], dtype=np.float32), 1e-8)
    data = np.array(xb, dtype=np.float32, copy=True)
    data -= mean
    data /= std
    with torch.inference_mode():
        delta_scaled = model(torch.from_numpy(data)).cpu().numpy()
    return delta_scaled * float(checkpoint["target_std"]) + float(checkpoint["target_mean"]) + last[:, None]


def predict_memmap(model: torch.nn.Module, checkpoint: dict, x: np.ndarray, last: np.ndarray) -> tuple[np.ndarray, float]:
    result = np.empty((len(x), 24), dtype=np.float32)
    started = time.perf_counter()
    for start in range(0, len(x), BATCH):
        end = min(start + BATCH, len(x))
        result[start:end] = predict_batch(model, x[start:end], checkpoint, last[start:end])
    return result, time.perf_counter() - started


def markdown(headers: list[str], rows: list[list[str]]) -> str:
    return "| " + " | ".join(headers) + " |\n|" + "|".join(["---"] * len(headers)) + "|\n" + "\n".join(
        "| " + " | ".join(row) + " |" for row in rows)


def main() -> None:
    torch.set_num_threads(max(1, (torch.get_num_threads())))
    val_x = np.load(SEQ / "B_val_X.npy", mmap_mode="r")
    val_y = np.load(SEQ / "B_val_Y.npy", mmap_mode="r")
    val_meta = pd.read_parquet(SEQ / "B_val_meta.parquet", columns=["last_input_aqi"])
    val_last = val_meta["last_input_aqi"].to_numpy(dtype=np.float32)
    val_actual = np.asarray(val_y, dtype=np.float32)

    val_by_model: dict[str, dict[int, dict]] = {"gru": {}, "lstm": {}}
    timings = {"gru": [], "lstm": []}
    report: list[str] = ["# India final model evaluation", "",
        "Model selection used validation data only. The B test arrays and metadata are opened once, below; no test values inform selection. "
        "AQI error is prediction minus actual. The mean horizon row is the arithmetic mean of the individual h1–h24 metrics. RMSE improvements are percentages relative to the named baseline.", ""]

    for kind in ("gru", "lstm"):
        for seed in SEEDS:
            path = MODEL_DIR / f"{kind}_B_delta_s{seed}.pt"
            checkpoint = torch.load(path, map_location="cpu", weights_only=False)
            model = make_model(kind, checkpoint)
            prediction, seconds = predict_memmap(model, checkpoint, val_x, val_last)
            val_rmse = metrics(val_actual, prediction)["rmse"]
            val_by_model[kind][seed] = {"rmse": val_rmse, "prediction": prediction, "checkpoint": path}
            timings[kind].append(seconds)
            print(f"Validation {kind.upper()} seed {seed}: RMSE={val_rmse:.4f}, inference={seconds:.1f}s", flush=True)
            del model, checkpoint
        values = [val_by_model[kind][seed]["rmse"] for seed in SEEDS]
        report.append(f"- {kind.upper()} validation RMSE by seed: " + ", ".join(f"{s}: {v:.4f}" for s, v in zip(SEEDS, values)) +
                      f"; mean {np.mean(values):.4f}, population standard deviation {np.std(values):.4f}.")
    gru_vals = np.array([val_by_model["gru"][s]["rmse"] for s in SEEDS])
    lstm_vals = np.array([val_by_model["lstm"][s]["rmse"] for s in SEEDS])
    means = {"gru": float(gru_vals.mean()), "lstm": float(lstm_vals.mean())}
    spreads = {"gru": float(gru_vals.std()), "lstm": float(lstm_vals.std())}
    difference = abs(means["gru"] - means["lstm"])
    tie = difference < max(spreads.values())
    faster = min(("gru", "lstm"), key=lambda name: float(np.mean(timings[name])))
    chosen = faster if tie else min(means, key=means.get)
    sorted_seeds = sorted(SEEDS, key=lambda s: val_by_model[chosen][s]["rmse"])
    median_seed = sorted_seeds[1]
    report.extend(["", f"Mean-RMSE difference (GRU vs LSTM): {difference:.4f}; maximum within-type seed spread (population SD): {max(spreads.values()):.4f}.",
                   f"Decision: **{chosen.upper()}** selected by lower mean validation RMSE." if not tie else
                   f"Decision: validation difference is smaller than the seed-to-seed spread, so this is a tie; **{chosen.upper()}** selected as faster by measured validation inference time.",
                   f"Median validation seed for {chosen.upper()}: **{median_seed}** (middle of the three seed RMSEs).", ""])
    selection_rows = []
    for kind in ("gru", "lstm"):
        values = [val_by_model[kind][s]["rmse"] for s in SEEDS]
        selection_rows.append([kind.upper(), ", ".join(f"{x:.4f}" for x in values), f"{np.mean(values):.4f}", f"{np.std(values):.4f}", f"{np.mean(timings[kind]):.2f}"])
    report.extend([markdown(["Model", "Validation RMSE by seed 42/43/44", "Mean", "Seed SD", "Mean inference seconds"], selection_rows), ""])

    # Single opening of the test arrays and metadata. No later stage reads these paths.
    print("Opening B test arrays and metadata once for final evaluation...", flush=True)
    test_x = np.load(SEQ / "B_test_X.npy", mmap_mode="r")
    test_y = np.load(SEQ / "B_test_Y.npy", mmap_mode="r")
    test_meta = pd.read_parquet(SEQ / "B_test_meta.parquet")
    if len(test_x) != len(test_y) or len(test_x) != len(test_meta):
        raise ValueError("B test arrays and metadata have inconsistent row counts")
    test_meta["first_target_timestamp"] = pd.to_datetime(test_meta["first_target_timestamp"], utc=True)
    cities = test_meta["city"].fillna("Unknown").astype(str).to_numpy()
    station_ids = test_meta["station_id"].to_numpy()
    first_times = test_meta["first_target_timestamp"].to_numpy()
    station_names: dict[int, str] = {}
    station_table = ROOT / "data" / "india" / "station_table.csv"
    if station_table.exists():
        st = pd.read_csv(station_table, usecols=["station_id", "station_name"])
        station_names = dict(zip(st.station_id.astype(int), st.station_name.astype(str)))

    selected_val = val_by_model[chosen]
    ensemble_valpred = np.mean(np.stack([selected_val[s]["prediction"] for s in SEEDS]), axis=0)
    val_baseline_rmse = {"gru": metrics(val_actual, np.mean(np.stack([val_by_model["gru"][s]["prediction"] for s in SEEDS]), axis=0))["rmse"],
                         "lstm": metrics(val_actual, np.mean(np.stack([val_by_model["lstm"][s]["prediction"] for s in SEEDS]), axis=0))["rmse"]}

    # Pick three covered stations: Mumbai, Delhi/New Delhi, and the highest-coverage remaining city.
    station_city = test_meta.groupby("station_id", sort=False)["city"].first().fillna("Unknown").astype(str)
    counts = test_meta.groupby("station_id", sort=False).size()
    candidates: list[int] = []
    for wanted in ("mumbai", "delhi"):
        options = [(int(sid), int(counts.loc[sid])) for sid, city in station_city.items()
                   if str(city).strip().casefold() == wanted or (wanted == "delhi" and str(city).strip().casefold() == "new delhi")]
        if options:
            candidates.append(max(options, key=lambda z: z[1])[0])
    remaining = [(int(sid), int(count)) for sid, count in counts.items() if int(sid) not in candidates]
    if remaining:
        candidates.append(max(remaining, key=lambda z: z[1])[0])
    plot_station_ids = candidates[:3]
    plot_rows: dict[int, list[tuple[pd.Timestamp, float, float, float, float]]] = {sid: [] for sid in plot_station_ids}

    method_names = ["Ensemble", f"Median seed {median_seed}", "Persistence", "Same-hour-yesterday", "Blend"]
    # Each metric accumulator keeps sufficient statistics for individual horizons.
    def empty_acc():
        return {key: {"n": 0, "abs": 0.0, "sq": 0.0, "err": 0.0, "actual": 0.0, "actual_sq": 0.0} for key in range(24)}
    acc = {name: empty_acc() for name in method_names}
    month_acc = {month: empty_acc() for month in (10, 11)}
    city_acc = {name: empty_acc() for name in ("Mumbai", "Delhi")}
    station_err_parts: dict[int, list[np.ndarray]] = defaultdict(list)
    histogram_edges = np.linspace(-500, 500, 201)
    residual_hist = np.zeros(len(histogram_edges) - 1, dtype=np.int64)
    residual_under = residual_over = 0
    print(f"Evaluating {len(test_x):,} test windows in batches of {BATCH}...", flush=True)

    def add_acc(target_acc, actual, pred):
        err = pred.astype(np.float64) - actual.astype(np.float64)
        for h in range(24):
            e = err[:, h]
            a = actual[:, h].astype(np.float64)
            slot = target_acc[h]
            slot["n"] += len(e)
            slot["abs"] += float(np.abs(e).sum())
            slot["sq"] += float(np.square(e).sum())
            slot["err"] += float(e.sum())
            slot["actual"] += float(a.sum())
            slot["actual_sq"] += float(np.square(a).sum())

    for start in range(0, len(test_x), BATCH):
        end = min(start + BATCH, len(test_x))
        xb = test_x[start:end]
        actual = np.asarray(test_y[start:end], dtype=np.float32)
        last = np.asarray(xb[:, -1, 0], dtype=np.float32)
        seed_predictions: dict[int, np.ndarray] = {}
        for seed in SEEDS:
            checkpoint = torch.load(MODEL_DIR / f"{chosen}_B_delta_s{seed}.pt", map_location="cpu", weights_only=False)
            # Cache instantiated models across the test pass; checkpoint payload is released immediately.
            if "_test_models" not in locals():
                _test_models = {}
            if seed not in _test_models:
                _test_models[seed] = make_model(chosen, checkpoint)
            seed_predictions[seed] = predict_batch(_test_models[seed], xb, checkpoint, last).astype(np.float32)
            del checkpoint
        ensemble = np.mean(np.stack([seed_predictions[s] for s in SEEDS]), axis=0).astype(np.float32)
        median_prediction = seed_predictions[median_seed]
        persistence = np.repeat(last[:, None], 24, axis=1)
        yesterday = np.asarray(xb[:, :, 0], dtype=np.float32)
        blend = yesterday.copy()
        blend[:, :3] = persistence[:, :3]
        batch_preds = {"Ensemble": ensemble, f"Median seed {median_seed}": median_prediction,
                       "Persistence": persistence, "Same-hour-yesterday": yesterday, "Blend": blend}
        for name, pred in batch_preds.items():
            add_acc(acc[name], actual, pred)
        row_slice = test_meta.iloc[start:end]
        months = row_slice["first_target_timestamp"].dt.month.to_numpy()
        for month in (10, 11):
            mask = months == month
            if mask.any():
                add_acc(month_acc[month], actual[mask], ensemble[mask])
        city_batch = row_slice["city"].fillna("Unknown").astype(str).str.strip().str.casefold().to_numpy()
        for city_name, keys in (("Mumbai", {"mumbai"}), ("Delhi", {"delhi", "new delhi"})):
            mask = np.isin(city_batch, list(keys))
            if mask.any():
                add_acc(city_acc[city_name], actual[mask], ensemble[mask])
        error = ensemble.astype(np.float64) - actual.astype(np.float64)
        h = np.histogram(error, bins=histogram_edges)[0]
        residual_hist += h
        residual_under += int((error < histogram_edges[0]).sum())
        residual_over += int((error >= histogram_edges[-1]).sum())
        for sid in np.unique(station_ids[start:end]):
            mask = station_ids[start:end] == sid
            station_err_parts[int(sid)].append(error[mask].astype(np.float32, copy=True).reshape(-1))
        for sid in plot_station_ids:
            mask = station_ids[start:end] == sid
            if not mask.any():
                continue
            local = np.flatnonzero(mask)
            for j in local:
                ts = pd.Timestamp(first_times[start + j]).tz_convert("UTC")
                if pd.Timestamp("2026-10-02", tz="UTC") <= ts < pd.Timestamp("2026-10-09", tz="UTC"):
                    plot_rows[sid].append((ts, float(actual[j, 0]), float(ensemble[j, 0]),
                                           float(actual[j, 23]), float(ensemble[j, 23])))
        del seed_predictions, batch_preds, actual, ensemble, median_prediction, persistence, yesterday, blend, error

    def acc_metrics(one):
        vals = []
        for h in range(24):
            z = one[h]
            n = z["n"]
            mean_a = z["actual"] / n if n else 0.0
            varsum = z["actual_sq"] - 2 * mean_a * z["actual"] + n * mean_a * mean_a
            vals.append({"mae": z["abs"] / n if n else float("nan"),
                         "rmse": math.sqrt(z["sq"] / n) if n else float("nan"),
                         "bias": z["err"] / n if n else float("nan"),
                         "r2": 1 - z["sq"] / varsum if n and varsum > 0 else float("nan")})
        aggregate = {key: float(np.mean([v[key] for v in vals])) for key in ("mae", "rmse", "bias", "r2")}
        return vals, aggregate

    methods_summary = {name: acc_metrics(acc[name]) for name in method_names}
    report.extend(["## Final test results", "", "Test split: B feature windows, with all input and target hours within 2026-10-02 through 2026-11-24 UTC. "
        "Ensemble predictions average the selected model type across seeds 42, 43, and 44. The separate single-seed result is the seed with median validation RMSE.", ""])
    result_rows = []
    horizon_names = list(HORIZONS.items()) + [("Mean h1–h24", -1)]
    test_metrics_json = {}
    for method in method_names:
        horizon_values, mean_values = methods_summary[method]
        test_metrics_json[method] = {}
        for label, h in horizon_names:
            metric = mean_values if h < 0 else horizon_values[h]
            test_metrics_json[method][label] = metric
            if method in ("Ensemble", f"Median seed {median_seed}"):
                improvements = []
                for baseline in ("Persistence", "Same-hour-yesterday", "Blend"):
                    base_m = methods_summary[baseline][1] if h < 0 else methods_summary[baseline][0][h]
                    improvement = 100 * (base_m["rmse"] - metric["rmse"]) / base_m["rmse"] if base_m["rmse"] else float("nan")
                    improvements.append(f"{improvement:+.2f}%")
            else:
                improvements = ["—"] * 3
            result_rows.append([method, label, fmt(metric["mae"]), fmt(metric["rmse"]), fmt(metric["r2"]), fmt(metric["bias"]), *improvements])
    report.extend([markdown(["Predictor", "Horizon", "MAE", "RMSE", "R²", "Bias", "RMSE Δ vs persistence", "vs yesterday", "vs blend"], result_rows), ""])

    # Breakdowns are computed on the ensemble only.
    breakdown_rows = []
    for month in (10, 11):
        _, m = acc_metrics(month_acc[month])
        breakdown_rows.append([f"2026-{month:02d}", fmt(m["mae"]), fmt(m["rmse"]), fmt(m["bias"])])
    report.extend(["### By month", "", markdown(["Month (first target timestamp)", "MAE", "RMSE", "Bias"], breakdown_rows), ""])
    city_rows = []
    for name in ("Mumbai", "Delhi"):
        _, m = acc_metrics(city_acc[name])
        mask = test_meta["city"].fillna("Unknown").astype(str).str.strip().str.casefold().isin(
            {"mumbai"} if name == "Mumbai" else {"delhi", "new delhi"})
        city_rows.append([name, str(test_meta.loc[mask, "station_id"].nunique()), str(int(mask.sum())), fmt(m["mae"]), fmt(m["rmse"])])
    report.extend(["### Mumbai versus Delhi", "", markdown(["City", "Stations", "Windows", "MAE", "RMSE"], city_rows), ""])

    station_rows = []
    station_details = {}
    for sid, parts in station_err_parts.items():
        residual = np.concatenate(parts).astype(np.float64, copy=False)
        rmse = float(np.sqrt(np.mean(np.square(residual))))
        mae = float(np.mean(np.abs(residual)))
        n = residual.size
        top_n = max(1, int(math.ceil(n * 0.01)))
        top_sq_sum = float(np.square(np.partition(np.abs(residual), n - top_n)[-top_n:]).sum())
        total_sq = float(np.square(residual).sum())
        trimmed = np.partition(np.square(residual), n - top_n)[:n - top_n] if n > top_n else np.array([], dtype=np.float64)
        trimmed_rmse = float(np.sqrt(trimmed.mean())) if trimmed.size else 0.0
        station_details[sid] = {"mae": mae, "rmse": rmse, "values": n, "top_1pct_squared_error_share": top_sq_sum / total_sq if total_sq else 0.0,
                                "rmse_without_top_1pct": trimmed_rmse, "above_60": rmse > 60}
        station_city_name = str(station_city.get(sid, "Unknown"))
        station_rows.append({"station_id": sid, "name": station_names.get(sid, ""), "city": station_city_name,
                             "windows": int(counts.get(sid, 0)), "mae": mae, "rmse": rmse,
                             "top_share": station_details[sid]["top_1pct_squared_error_share"],
                             "trimmed_rmse": trimmed_rmse})
    station_rows.sort(key=lambda x: (-x["rmse"], x["station_id"]))
    worst_rows = [[str(s["station_id"]), s["name"] or "—", s["city"], str(s["windows"]), fmt(s["mae"]), fmt(s["rmse"]),
                   (f">60; top 1% errors account for {s['top_share']:.1%} squared error; RMSE without them {s['trimmed_rmse']:.2f}"
                    if s["rmse"] > 60 else "No")] for s in station_rows[:10]]
    report.extend(["### 10 highest-error stations", "", "Ranked by RMSE over all station-window-horizon residuals. For stations above RMSE 60, spike impact is assessed by removing the largest 1% of absolute residuals; a drop below 60 means those largest errors account for the threshold exceedance.", "",
                   markdown(["Station ID", "Station", "City", "Windows", "MAE", "RMSE", "RMSE > 60 / spike check"], worst_rows), ""])

    # Plots: test ensemble and baseline MAE by horizon; station week series; residual histogram.
    PLOTS.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(9, 5.5))
    x_labels = list(HORIZONS.keys())
    for name in ("Ensemble", "Persistence", "Same-hour-yesterday", "Blend"):
        values = methods_summary[name][0]
        plt.plot(x_labels, [values[h]["mae"] for h in HORIZONS.values()], marker="o", label=name)
    plt.xlabel("Forecast horizon")
    plt.ylabel("MAE (AQI)")
    plt.title(f"India test MAE by horizon ({chosen.upper()} 3-seed ensemble)")
    plt.grid(alpha=0.25)
    plt.legend()
    plt.tight_layout()
    mae_plot = PLOTS / "india_test_mae_by_horizon.png"
    plt.savefig(mae_plot, dpi=160)
    plt.close()

    fig, axes = plt.subplots(max(1, len(plot_station_ids)), 2, figsize=(14, max(4, 3.2 * len(plot_station_ids))), squeeze=False)
    for row_idx, sid in enumerate(plot_station_ids):
        data = sorted(plot_rows[sid], key=lambda r: r[0])
        station_label = f"{sid} {station_names.get(sid, station_city.get(sid, ''))}"
        for col, (actual_idx, pred_idx, horizon) in enumerate(((1, 2, "1h"), (3, 4, "24h"))):
            ax = axes[row_idx, col]
            if data:
                times = [r[0] if horizon == "1h" else r[0] + pd.Timedelta(hours=23) for r in data]
                ax.plot(times, [r[actual_idx] for r in data], label="Actual", linewidth=1.4)
                ax.plot(times, [r[pred_idx] for r in data], label="Predicted", linewidth=1.4)
            ax.set_title(f"{station_label} — {horizon}, Oct 2–8 UTC")
            ax.set_ylabel("AQI")
            ax.grid(alpha=0.25)
            if row_idx == 0:
                ax.legend()
    fig.tight_layout()
    station_plot = PLOTS / "india_test_actual_vs_predicted_stations.png"
    fig.savefig(station_plot, dpi=160)
    plt.close(fig)

    plt.figure(figsize=(9, 5))
    centers = (histogram_edges[:-1] + histogram_edges[1:]) / 2
    plt.bar(centers, residual_hist, width=histogram_edges[1] - histogram_edges[0], color="#497da5")
    plt.axvline(0, color="black", linewidth=1)
    plt.xlabel("Ensemble prediction − actual AQI")
    plt.ylabel("Target count")
    plt.title(f"India test residuals ({chosen.upper()} ensemble); outside ±500: {residual_under + residual_over:,}")
    plt.tight_layout()
    residual_plot = PLOTS / "india_test_residual_histogram.png"
    plt.savefig(residual_plot, dpi=160)
    plt.close()
    report.extend(["### Plots", "", f"- Test MAE by horizon: `{mae_plot.relative_to(ROOT).as_posix()}`",
                   f"- Actual vs predicted for selected stations: `{station_plot.relative_to(ROOT).as_posix()}`",
                   f"- Ensemble residual histogram: `{residual_plot.relative_to(ROOT).as_posix()}`", ""])

    report.extend(["## Plain baseline verdict by horizon", "", "The 3-seed ensemble beats each of the three baselines at a horizon only when its test RMSE is lower. See the RMSE improvement columns above; positive values are wins, negative values are losses.", ""])
    verdict = []
    for label, idx in HORIZONS.items():
        model_rmse = methods_summary["Ensemble"][0][idx]["rmse"]
        wins = [methods_summary[b][0][idx]["rmse"] > model_rmse for b in ("Persistence", "Same-hour-yesterday", "Blend")]
        verdict.append([label, "Yes" if all(wins) else "No", ", ".join(b for b, win in zip(("Persistence", "Yesterday", "Blend"), wins) if win) or "None"])
    report.append(markdown(["Horizon", "Beats all baselines?", "Baselines beaten"], verdict))
    report.append("")

    # Configuration and final distribution package.
    scalers = json.loads(SCALERS_PATH.read_text(encoding="utf-8"))
    config = {"features": "B", "feature_names": FEATURE_NAMES, "input_window_hours": 24,
              "model_version": "india-aqi-gru-b-delta-ensemble-2026-11-28",
              "output_horizon_hours": 24, "reported_horizons_hours": [1, 3, 6, 12, 24],
              "target_type": "delta", "target_definition": "future AQI minus last input AQI",
              "seeds": list(SEEDS), "selected_model": chosen, "median_validation_seed": median_seed,
              "selected_validation_mean_rmse": means[chosen], "selected_validation_rmse_sd": spreads[chosen],
              "test_split_utc": {"start": "2026-10-02", "end": "2026-11-24"},
              "window_timestamp_convention": "as_of is inclusive last input hour; outputs are next 24 hourly UTC timestamps"}
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    for seed in SEEDS:
        shutil.copy2(MODEL_DIR / f"{chosen}_B_delta_s{seed}.pt", FINAL_DIR / f"{chosen}_B_delta_s{seed}.pt")
    shutil.copy2(SCALERS_PATH, FINAL_DIR / "india_scalers.json")
    (FINAL_DIR / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    metrics_json = {"validation_selection": {"gru": {"seed_rmse": {str(s): float(val_by_model["gru"][s]["rmse"]) for s in SEEDS}, "mean": means["gru"], "std": spreads["gru"]},
                                              "lstm": {"seed_rmse": {str(s): float(val_by_model["lstm"][s]["rmse"]) for s in SEEDS}, "mean": means["lstm"], "std": spreads["lstm"]},
                                              "selected": chosen, "tie_by_seed_spread": tie, "faster_model": faster,
                                              "median_seed": median_seed},
                    "test": {"windows": int(len(test_x)), "ensemble_type": chosen, "ensemble_metrics": test_metrics_json["Ensemble"],
                             "median_seed": median_seed, "median_seed_metrics": test_metrics_json[f"Median seed {median_seed}"],
                             "baseline_metrics": {name: test_metrics_json[name] for name in ("Persistence", "Same-hour-yesterday", "Blend")},
                             "monthly": {str(m): acc_metrics(month_acc[m])[1] for m in (10, 11)},
                             "cities": {name: acc_metrics(city_acc[name])[1] for name in ("Mumbai", "Delhi")},
                             "worst_stations": station_details,
                             "baseline_verdict": {row[0]: {"beats_all": row[1] == "Yes", "beats": row[2]} for row in verdict}}}
    (FINAL_DIR / "metrics.json").write_text(json.dumps(metrics_json, indent=2, allow_nan=True), encoding="utf-8")
    readme = (f"India PM2.5 AQI 24-hour forecast package\n\nSelected model: {chosen.upper()} three-seed ensemble (seeds 42, 43, 44).\n"
              f"Median-validation single seed: {median_seed}.\nInput: last 24 contiguous hourly UTC rows, feature set B. Target: 24 future AQI values represented as deltas from the last input AQI.\n"
              "The included checkpoints are model weights and scaling metadata; arrays are not pre-scaled. See config.json and metrics.json.\n"
              "Run from the repository root with: python -c \"from ml.predict_india import predict_next_24h; print(predict_next_24h(STATION_ID, '2026-11-24T23:00:00Z'))\"\n")
    (FINAL_DIR / "README.txt").write_text(readme, encoding="utf-8")

    # Sample live-format forecasts from the most recent clean timestamp per selected station.
    from predict_india import predict_next_24h
    sample_records = []
    sample_station_ids = list(plot_station_ids)
    # A test-window station may have missing measurements at the end of its clean
    # partition. Search backward for the latest complete operational input window.
    if station_table.exists():
        all_ids = pd.read_csv(station_table, usecols=["station_id"])["station_id"].dropna().astype(int).tolist()
        for sid in all_ids:
            if sid not in sample_station_ids:
                sample_station_ids.append(sid)
    successful_stations = 0
    for sid in sample_station_ids:
        if successful_stations >= 3:
            break
        path = CLEAN / f"station_id={sid}" / "part-0.parquet"
        if path.exists():
            frame = pd.read_parquet(path, columns=["timestamp", "aqi_pm25", "temperature", "humidity"])
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
            frame = frame.dropna(subset=["timestamp"]).drop_duplicates("timestamp", keep="last").set_index("timestamp").sort_index()
            valid_cutoff = None
            latest = frame.index.max()
            for candidate in reversed(frame.loc[latest - pd.Timedelta(days=31):].index):
                grid = pd.date_range(end=candidate, periods=24, freq="h", tz="UTC")
                block = frame.reindex(grid)[["aqi_pm25", "temperature", "humidity"]]
                if block.notna().all(axis=None):
                    valid_cutoff = candidate
                    break
            if valid_cutoff is not None:
                forecast = predict_next_24h(sid, valid_cutoff)
                successful_stations += 1
                for rec in forecast.to_dict("records"):
                    sample_records.append({"station_id": sid, **rec})
    pd.DataFrame(sample_records, columns=["station_id", "timestamp", "aqi"]).to_csv(ROOT / "ml" / "outputs" / "forecast_sample_india.csv", index=False)

    limitations = ["only one winter training season", "monsoon validation versus post-monsoon test", "spiky station errors", "uses only the station's own recent history", "does not use weather forecasts"]
    report.extend(["## Limitations", ""] + [f"- {x.capitalize()}." for x in limitations] + [""])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(report), encoding="utf-8")
    print(f"Selected {chosen.upper()} (median validation seed {median_seed}); test windows={len(test_x):,}", flush=True)
    print("Test ensemble RMSE and baseline verdict:", flush=True)
    for row in verdict:
        print(f"  {row[0]}: RMSE={methods_summary['Ensemble'][0][HORIZONS[row[0]]]['rmse']:.3f}; beats all={row[1]}; beats={row[2]}", flush=True)
    print(f"Report={REPORT}; package={FINAL_DIR}; sample forecasts={ROOT / 'ml' / 'outputs' / 'forecast_sample_india.csv'}", flush=True)


if __name__ == "__main__":
    main()
