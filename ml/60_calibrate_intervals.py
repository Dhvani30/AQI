"""Calibrate AQI prediction intervals on validation and measure test coverage once."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch

from models import GRUForecaster

ROOT = Path(__file__).resolve().parents[1]
SEQ = ROOT / "data" / "india" / "seq"
FINAL = ROOT / "ml" / "outputs" / "models_india" / "final"
REPORT = ROOT / "ml" / "outputs" / "reports" / "interval_calibration.md"
BATCH = 2048
BANDS = [(0, 50, "0-50"), (50, 100, "51-100"), (100, 200, "101-200"), (200, float("inf"), ">200")]


def load_models():
    models = []
    for seed in (42, 43, 44):
        cp = torch.load(FINAL / f"gru_B_delta_s{seed}.pt", map_location="cpu", weights_only=False)
        model = GRUForecaster(len(cp["feature_mean"]), hidden_size=int(cp["hidden_size"]), output_steps=24,
                              dropout=float(cp["dropout"]))
        model.load_state_dict(cp["model_state_dict"])
        model.eval()
        models.append((model, cp))
    return models


def predict(models, x, last):
    predictions = []
    with torch.inference_mode():
        for model, cp in models:
            mean = np.asarray(cp["feature_mean"], dtype=np.float32)
            std = np.maximum(np.asarray(cp["feature_std"], dtype=np.float32), 1e-8)
            scaled = np.array(x, dtype=np.float32, copy=True)
            scaled -= mean
            scaled /= std
            delta = model(torch.from_numpy(scaled)).cpu().numpy()
            predictions.append(delta * float(cp["target_std"]) + float(cp["target_mean"]) + last[:, None])
    return np.mean(predictions, axis=0)


def band_ids(last):
    return np.digitize(np.asarray(last), [50, 100, 200], right=True)


def merge_bands(counts):
    # Undersized bands merge with the next higher band; the final tail merges down.
    groups = [[i] for i in range(4)]
    i = 0
    while i < len(groups):
        if sum(counts[j] for j in groups[i]) >= 300:
            i += 1
        elif i + 1 < len(groups):
            groups[i:i+2] = [groups[i] + groups[i+1]]
            i = max(0, i - 1)
        elif i > 0:
            groups[i-1:i+1] = [groups[i-1] + groups[i]]
            i -= 1
        else:
            break
    return groups


def main():
    torch.set_num_threads(max(1, torch.get_num_threads() - 1))
    models = load_models()
    val_x = np.load(SEQ / "B_val_X.npy", mmap_mode="r")
    val_y = np.load(SEQ / "B_val_Y.npy", mmap_mode="r")
    val_last = np.asarray(val_x[:, -1, 0], dtype=np.float32)
    val_resid = np.empty((len(val_y), 24), dtype=np.float32)
    for start in range(0, len(val_x), BATCH):
        end = min(start+BATCH, len(val_x))
        pred = predict(models, val_x[start:end], val_last[start:end])
        val_resid[start:end] = pred - np.asarray(val_y[start:end], dtype=np.float32)
    vb = band_ids(val_last)
    counts = np.bincount(vb, minlength=4).astype(int)
    groups = merge_bands(counts)
    group_labels = [" + ".join(BANDS[j][2] for j in group) for group in groups]
    merged_for = {band: g for g, group in enumerate(groups) for band in group}
    calibration = {
        "model_version": json.loads((FINAL / "config.json").read_text(encoding="utf-8"))["model_version"],
        "nominal_coverage": 0.8,
        "interval_scale": 1.0,
        "residual_definition": "ensemble prediction minus actual AQI",
        "validation_windows": int(len(val_y)),
        "bands": {},
    }
    for g, group in enumerate(groups):
        mask = np.isin(vb, group)
        calibration["bands"][group_labels[g]] = {"source_bands": [BANDS[j][2] for j in group], "count": int(mask.sum()), "horizons": {}}
        for h in range(24):
            q10, q90 = np.quantile(val_resid[mask, h], [0.1, 0.9])
            calibration["bands"][group_labels[g]]["horizons"][str(h+1)] = {"q10": float(q10), "q90": float(q90)}
    calibration["band_mapping"] = {BANDS[b][2]: group_labels[merged_for[b]] for b in range(4)}
    FINAL.mkdir(parents=True, exist_ok=True)
    (FINAL / "intervals.json").write_text(json.dumps(calibration, indent=2) + "\n", encoding="utf-8")
    del val_x, val_y, val_resid

    # Required one-time, read-only opening of test X/Y. Do not load test metadata.
    print("Opening test X/Y memmaps once for coverage only...", flush=True)
    test_x = np.load(SEQ / "B_test_X.npy", mmap_mode="r")
    test_y = np.load(SEQ / "B_test_Y.npy", mmap_mode="r")
    n = len(test_y)
    sums = np.zeros((len(groups), 24), dtype=np.int64)
    hits = np.zeros_like(sums)
    all_hits = np.zeros(24, dtype=np.int64)
    all_n = np.zeros(24, dtype=np.int64)
    for start in range(0, n, BATCH):
        end = min(start+BATCH, n)
        last = np.asarray(test_x[start:end, -1, 0], dtype=np.float32)
        actual = np.asarray(test_y[start:end], dtype=np.float32)
        pred = predict(models, test_x[start:end], last)
        bids = band_ids(last)
        for g, group in enumerate(groups):
            mask = np.isin(bids, group)
            if not mask.any():
                continue
            band = calibration["bands"][group_labels[g]]["horizons"]
            q10 = np.array([band[str(h+1)]["q10"] for h in range(24)], dtype=np.float32)
            q90 = np.array([band[str(h+1)]["q90"] for h in range(24)], dtype=np.float32)
            low = np.clip(pred[mask] - q90, 0, 500)
            high = np.clip(pred[mask] - q10, 0, 500)
            inside = (actual[mask] >= low) & (actual[mask] <= high)
            sums[g] += mask.sum()
            hits[g] += inside.sum(axis=0)
        q_all_low = np.empty_like(pred)
        q_all_high = np.empty_like(pred)
        for g, group in enumerate(groups):
            mask = np.isin(bids, group)
            band = calibration["bands"][group_labels[g]]["horizons"]
            q_all_low[mask] = pred[mask] - np.array([band[str(h+1)]["q90"] for h in range(24)], dtype=np.float32)
            q_all_high[mask] = pred[mask] - np.array([band[str(h+1)]["q10"] for h in range(24)], dtype=np.float32)
        inside_all = (actual >= np.clip(q_all_low, 0, 500)) & (actual <= np.clip(q_all_high, 0, 500))
        all_hits += inside_all.sum(axis=0)
        all_n += len(actual)

    lines = ["# India prediction interval calibration", "", "Intervals use the three-seed GRU B delta ensemble. Quantiles were estimated from validation residuals only (prediction minus actual), by last-input AQI band and horizon. Bands with fewer than 300 validation windows were merged with an adjacent higher band; the high-end remainder merges with the preceding band. `interval_scale=1.0`. Test data was opened once as read-only X/Y memmaps, used only to measure coverage; no tuning was performed.", "", "Nominal interval coverage is 80%. Coverage is the fraction of actual AQI values inside the clipped 10th/90th residual-quantile interval.", "", "## Test coverage by horizon and last-input AQI band", "", "| Horizon | " + " | ".join(group_labels) + " | Overall |", "|---|" + "|".join(["---:"]*(len(group_labels)+1)) + "|"]
    for h in range(24):
        cells = []
        for g in range(len(groups)):
            cells.append(f"{100*hits[g,h]/sums[g,h]:.1f}% (n={sums[g,h]})" if sums[g,h] else "—")
        lines.append(f"| h{h+1} | " + " | ".join(cells) + f" | {100*all_hits[h]/all_n[h]:.1f}% (n={all_n[h]}) |")
    overall = float(all_hits.sum()/all_n.sum())
    lines += ["", f"Overall test coverage across all horizons: **{100*overall:.2f}%** (nominal 80%). " + ("This is clearly below 80%; the interval is under-covering on this test period." if overall < .75 else "This is not clearly below 80% overall; individual horizons and bands still vary."), "", "Calibration is based on validation conditions and may not transfer to the post-monsoon test period.", ""]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {FINAL / 'intervals.json'} and {REPORT}")
    print(f"Overall test interval coverage: {overall:.4%} (nominal 80%)")
    print("| Horizon | " + " | ".join(group_labels) + " | Overall |")
    for h in range(24):
        cells = [f"{100*hits[g,h]/sums[g,h]:.1f}%" if sums[g,h] else "—" for g in range(len(groups))]
        print(f"| h{h+1} | " + " | ".join(cells) + f" | {100*all_hits[h]/all_n[h]:.1f}% |")


if __name__ == "__main__":
    main()
