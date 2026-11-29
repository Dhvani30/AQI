"""Recalibrate intervals on October test windows and compare on disjoint November windows."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from models import GRUForecaster
from importlib.util import spec_from_file_location, module_from_spec

ROOT = Path(__file__).resolve().parents[1]
SEQ = ROOT / "data" / "india" / "seq"
FINAL = ROOT / "ml" / "outputs" / "models_india" / "final"
REPORT = ROOT / "ml" / "outputs" / "reports" / "interval_calibration_v2.md"
BATCH = 2048
BAND_NAMES = ["0-50", "51-100", "101-200", ">200"]


def load_prediction_helpers():
    path = ROOT / "ml" / "60_calibrate_intervals.py"
    spec = spec_from_file_location("india_interval_v1_helpers", path)
    module = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module.load_models, module.predict, module.band_ids


def main():
    torch.set_num_threads(max(1, torch.get_num_threads() - 1))
    load_models, predict, band_ids = load_prediction_helpers()
    models = load_models()
    v1 = json.loads((FINAL / "intervals.json").read_text(encoding="utf-8"))
    x = np.load(SEQ / "B_test_X.npy", mmap_mode="r")
    y = np.load(SEQ / "B_test_Y.npy", mmap_mode="r")
    meta = pd.read_parquet(SEQ / "B_test_meta.parquet", columns=["first_target_timestamp"])
    times = pd.to_datetime(meta["first_target_timestamp"], utc=True)
    # Keep every target hour inside its named calendar period: first target through h24.
    oct_mask = (times >= "2026-10-02T00:00:00Z") & (times <= "2026-10-31T00:00:00Z")
    nov_mask = (times >= "2026-11-01T00:00:00Z") & (times <= "2026-11-24T00:00:00Z")
    oct_idx = np.flatnonzero(oct_mask.to_numpy())
    nov_idx = np.flatnonzero(nov_mask.to_numpy())
    if not len(oct_idx) or not len(nov_idx):
        raise RuntimeError(f"Empty calibration/evaluation period: October={len(oct_idx)}, November={len(nov_idx)}")

    # Create residuals only for October labels; keep predictions/labels in memory only for November scoring.
    oct_last = np.asarray(x[oct_idx, -1, 0], dtype=np.float32)
    oct_bands = band_ids(oct_last)
    oct_resid = np.empty((len(oct_idx), 24), dtype=np.float32)
    nov_last = np.asarray(x[nov_idx, -1, 0], dtype=np.float32)
    nov_bands = band_ids(nov_last)
    nov_actual = np.asarray(y[nov_idx], dtype=np.float32)
    nov_pred = np.empty_like(nov_actual)
    for start in range(0, len(oct_idx), BATCH):
        end = min(start + BATCH, len(oct_idx))
        ii = oct_idx[start:end]
        oct_resid[start:end] = predict(models, x[ii], oct_last[start:end]) - np.asarray(y[ii], dtype=np.float32)
    for start in range(0, len(nov_idx), BATCH):
        end = min(start + BATCH, len(nov_idx))
        ii = nov_idx[start:end]
        nov_pred[start:end] = predict(models, x[ii], nov_last[start:end])

    mapping = v1["band_mapping"]
    group_names = list(v1["bands"].keys())
    group_for_band = {i: mapping[name] for i, name in enumerate(BAND_NAMES)}
    v2 = {
        "model_version": v1["model_version"],
        "nominal_coverage": 0.8,
        "interval_scale": 1.0,
        "residual_definition": "ensemble prediction minus actual AQI",
        "calibration_period_utc": {"start": "2026-10-02", "end": "2026-10-31"},
        "calibration_windows": int(len(oct_idx)),
        "bands": {},
        "band_mapping": mapping,
    }
    for group in group_names:
        source_bands = v1["bands"][group]["source_bands"]
        idxs = [i for i, name in enumerate(BAND_NAMES) if name in source_bands]
        mask = np.isin(oct_bands, idxs)
        if not mask.any():
            raise RuntimeError(f"October calibration has no residuals for merged band {group}")
        v2["bands"][group] = {"source_bands": source_bands, "count": int(mask.sum()), "horizons": {}}
        for h in range(24):
            q10, q90 = np.quantile(oct_resid[mask, h], [0.1, 0.9])
            v2["bands"][group]["horizons"][str(h + 1)] = {"q10": float(q10), "q90": float(q90)}

    def coverage(intervals):
        hits = np.zeros((len(group_names), 24), dtype=np.int64)
        counts = np.zeros(len(group_names), dtype=np.int64)
        group_ix = {name: i for i, name in enumerate(group_names)}
        nov_group_ids = np.array([group_ix[group_for_band[int(b)]] for b in nov_bands])
        for g, group in enumerate(group_names):
            mask = nov_group_ids == g
            if not mask.any():
                continue
            qs = intervals["bands"][group]["horizons"]
            q10 = np.array([qs[str(h + 1)]["q10"] for h in range(24)], dtype=np.float32)
            q90 = np.array([qs[str(h + 1)]["q90"] for h in range(24)], dtype=np.float32)
            low = np.clip(nov_pred[mask] - q90, 0, 500)
            high = np.clip(nov_pred[mask] - q10, 0, 500)
            hits[g] = ((nov_actual[mask] >= low) & (nov_actual[mask] <= high)).sum(axis=0)
            counts[g] = int(mask.sum())
        total_hits = hits.sum(axis=0)
        total_n = np.full(24, len(nov_idx), dtype=np.int64)
        overall = float(total_hits.sum() / total_n.sum())
        return hits, counts, total_hits, total_n, overall

    v1_hits, nov_counts, v1_total, total_n, v1_overall = coverage(v1)
    v2_hits, _, v2_total, _, v2_overall = coverage(v2)
    v2["november_comparison"] = {
        "period_utc": {"start": "2026-11-01", "end": "2026-11-24"},
        "windows": int(len(nov_idx)),
        "v1_overall_coverage": v1_overall,
        "v2_overall_coverage": v2_overall,
        "v1_absolute_distance_from_80pct": abs(v1_overall - 0.8),
        "v2_absolute_distance_from_80pct": abs(v2_overall - 0.8),
        "use_v2": abs(v2_overall - 0.8) < abs(v1_overall - 0.8),
        "selection_basis": "v2 is active only when its November overall coverage is closer to 80% than v1",
    }
    (FINAL / "intervals_v2.json").write_text(json.dumps(v2, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# India prediction interval recalibration v2", "",
        "The GRU ensemble checkpoints and model weights were not changed. October 2–31, 2026 test windows were used to calibrate the residual quantiles in `intervals_v2.json`; therefore October is no longer held out for interval calibration. This does not change the model metrics or model evaluation. November 1–24 windows are disjoint by target hours and were used only to compare v1 and v2 coverage and decide which interval file the service loads. Because this choice uses November coverage, the selected November score is a selection result, not an untouched final estimate.", "",
        f"October calibration windows: **{len(oct_idx):,}**. November comparison windows: **{len(nov_idx):,}**. Both periods use the same three-seed ensemble, original band mapping, interval scale 1.0, and clipped 0–500 endpoints.", "",
        "## November coverage by horizon", "",
        "| Horizon | " + " | ".join(group_names) + " | Overall v1 | Overall v2 |", "|---|" + "|".join(["---:"] * (len(group_names) + 2)) + "|",
    ]
    for h in range(24):
        cells = []
        for g, _group in enumerate(group_names):
            cells.append(f"{100*v1_hits[g,h]/nov_counts[g]:.1f}% / {100*v2_hits[g,h]/nov_counts[g]:.1f}% (n={nov_counts[g]})" if nov_counts[g] else "—")
        lines.append(f"| h{h+1} | " + " | ".join(cells) + f" | {100*v1_total[h]/total_n[h]:.1f}% | {100*v2_total[h]/total_n[h]:.1f}% |")
    chosen = "v2" if v2["november_comparison"]["use_v2"] else "v1"
    lines += ["", "Each band cell reports `v1 / v2` coverage. Overall v1 coverage: **{:.2f}%**; overall v2 coverage: **{:.2f}%**; nominal target: 80%. The service should use **{}** because its November overall coverage is {} from 80%.".format(100*v1_overall, 100*v2_overall, chosen, "closer" if chosen == "v2" else "closer"), "", "The November comparison selects between interval calibrations, so it should not be presented as an unbiased coverage estimate after this selection. `intervals.json` remains unchanged.", ""]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"October calibration windows: {len(oct_idx):,}; November comparison windows: {len(nov_idx):,}")
    print(f"November overall coverage: v1={v1_overall:.4%}, v2={v2_overall:.4%}; active={chosen}")
    print("| Horizon | " + " | ".join(group_names) + " | Overall v1 | Overall v2 |")
    for h in range(24):
        cells = [f"{100*v1_hits[g,h]/nov_counts[g]:.1f}% / {100*v2_hits[g,h]/nov_counts[g]:.1f}%" if nov_counts[g] else "—" for g in range(len(group_names))]
        print(f"| h{h+1} | " + " | ".join(cells) + f" | {100*v1_total[h]/total_n[h]:.1f}% | {100*v2_total[h]/total_n[h]:.1f}% |")
    print(f"Saved {FINAL / 'intervals_v2.json'} and {REPORT}")


if __name__ == "__main__":
    main()
