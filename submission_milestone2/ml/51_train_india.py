"""Train one India AQI window model. Test windows are intentionally never opened."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

from models import GRUForecaster, LSTMForecaster


ROOT = Path(__file__).resolve().parents[1]
SEQ = ROOT / "data" / "india" / "seq"
SCALERS_PATH = ROOT / "ml" / "outputs" / "india_scalers.json"
OUT = ROOT / "ml" / "outputs" / "models_india"
BATCH_SIZE = 256


class WindowDataset(Dataset):
    def __init__(self, x_path: Path, y_path: Path, last_aqi: np.ndarray,
                 feature_mean: np.ndarray, feature_std: np.ndarray,
                 target: str, target_mean: float, target_std: float,
                 indices: np.ndarray | None = None):
        self.x = np.load(x_path, mmap_mode="r")
        self.y = np.load(y_path, mmap_mode="r")
        self.last_aqi = last_aqi.astype(np.float32, copy=False)
        self.feature_mean = feature_mean.astype(np.float32)
        self.feature_std = feature_std.astype(np.float32)
        self.target, self.target_mean, self.target_std = target, target_mean, target_std
        self.indices = indices

    def __len__(self):
        return len(self.indices) if self.indices is not None else len(self.x)

    def __getitem__(self, item):
        idx = int(self.indices[item]) if self.indices is not None else item
        x = np.array(self.x[idx], dtype=np.float32, copy=True)
        x -= self.feature_mean
        x /= np.maximum(self.feature_std, 1e-8)
        y = np.array(self.y[idx], dtype=np.float32, copy=True)
        if self.target == "delta":
            y -= self.last_aqi[idx]
        y -= self.target_mean
        y /= self.target_std
        return torch.from_numpy(x), torch.from_numpy(y), torch.tensor(self.last_aqi[idx], dtype=torch.float32)


def load_last_aqi(path: Path) -> np.ndarray:
    # Only this small metadata column is resident; window tensors remain memmapped.
    return pd.read_parquet(path, columns=["last_input_aqi"])["last_input_aqi"].to_numpy(dtype=np.float32)


def absolute_target_stats(y_path: Path) -> tuple[float, float]:
    y = np.load(y_path, mmap_mode="r")
    count, total, square = 0, 0.0, 0.0
    for start in range(0, len(y), 4096):
        chunk = np.asarray(y[start:start + 4096], dtype=np.float64)
        valid = chunk[np.isfinite(chunk)]
        count += valid.size
        total += float(valid.sum())
        square += float(np.square(valid).sum())
    mean = total / count
    std = math.sqrt(max(square / count - mean * mean, 1e-12))
    return mean, std


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, choices=("gru", "lstm"))
    parser.add_argument("--features", required=True, choices=("A", "B"))
    parser.add_argument("--target", required=True, choices=("delta", "absolute"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-epochs", type=int, default=30)
    parser.add_argument("--subset", type=int, default=None, help="deterministic number of training windows")
    parser.add_argument("--hidden", type=int, default=64)
    parser.add_argument("--seq-dir", type=Path, default=SEQ, help=argparse.SUPPRESS)
    parser.add_argument("--scalers", type=Path, default=SCALERS_PATH, help=argparse.SUPPRESS)
    parser.add_argument("--output-dir", type=Path, default=OUT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.max_epochs < 1 or args.hidden < 1 or (args.subset is not None and args.subset < 1):
        parser.error("max-epochs, hidden, and subset must be positive")

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    torch.set_num_threads(max(1, (os.cpu_count() or 1) - 1))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    seq_dir, scalers_path, output_dir = args.seq_dir, args.scalers, args.output_dir
    scalers = json.loads(scalers_path.read_text(encoding="utf-8"))["feature_sets"][args.features]
    feature_mean = np.asarray(scalers["feature_mean"], dtype=np.float32)
    feature_std = np.asarray(scalers["feature_std"], dtype=np.float32)
    tr_x, tr_y = seq_dir / f"{args.features}_train_X.npy", seq_dir / f"{args.features}_train_Y.npy"
    va_x, va_y = seq_dir / f"{args.features}_val_X.npy", seq_dir / f"{args.features}_val_Y.npy"
    tr_last = load_last_aqi(seq_dir / f"{args.features}_train_meta.parquet")
    va_last = load_last_aqi(seq_dir / f"{args.features}_val_meta.parquet")
    if args.target == "delta":
        target_mean, target_std = float(scalers["delta_target_mean"]), float(scalers["delta_target_std"])
    else:
        target_mean, target_std = absolute_target_stats(tr_y)
    target_std = max(target_std, 1e-8)

    train_count = len(tr_last)
    if args.subset is not None:
        if args.subset > train_count:
            parser.error(f"subset {args.subset} exceeds {train_count} available training windows")
        indices = np.random.default_rng(args.seed).choice(train_count, size=args.subset, replace=False)
    else:
        indices = None
    train_ds = WindowDataset(tr_x, tr_y, tr_last, feature_mean, feature_std, args.target,
                             target_mean, target_std, indices)
    val_ds = WindowDataset(va_x, va_y, va_last, feature_mean, feature_std, args.target,
                           target_mean, target_std)
    generator = torch.Generator().manual_seed(args.seed)
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, num_workers=0,
                              generator=generator, pin_memory=device.type == "cuda")
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0,
                            pin_memory=device.type == "cuda")

    klass = GRUForecaster if args.model == "gru" else LSTMForecaster
    model = klass(len(feature_mean), hidden_size=args.hidden, output_steps=24, dropout=0.2).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    criterion = nn.HuberLoss()
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=2)
    stem = f"{args.model}_{args.features}_{args.target}_s{args.seed}"
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path, csv_path, plot_path = output_dir / f"{stem}.pt", output_dir / f"{stem}_log.csv", output_dir / f"{stem}_loss.png"
    best_val, stale = float("inf"), 0
    history = []
    print(f"device={device}; torch_threads={torch.get_num_threads()}; train_windows={len(train_ds)}; val_windows={len(val_ds)}", flush=True)

    for epoch in range(1, args.max_epochs + 1):
        epoch_start = time.perf_counter()
        train_start = time.perf_counter()
        model.train()
        train_loss_sum, train_items = 0.0, 0
        for xb, yb, _ in train_loader:
            xb, yb = xb.to(device, dtype=torch.float32), yb.to(device, dtype=torch.float32)
            optimizer.zero_grad(set_to_none=True)
            pred = model(xb)
            loss = criterion(pred, yb)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_loss_sum += float(loss.detach()) * len(xb)
            train_items += len(xb)
        train_seconds = time.perf_counter() - train_start

        val_start = time.perf_counter()
        model.eval()
        abs_sum, square_sum, n_values = 0.0, 0.0, 0
        val_loss_sum, val_items = 0.0, 0
        with torch.no_grad():
            for xb, yb, last in val_loader:
                xb, yb = xb.to(device, dtype=torch.float32), yb.to(device, dtype=torch.float32)
                last = last.to(device, dtype=torch.float32)
                scaled_pred = model(xb)
                val_loss_sum += float(criterion(scaled_pred, yb)) * len(xb)
                val_items += len(xb)
                pred_scaled = scaled_pred.float()
                target_scaled = yb.float()
                if args.target == "delta":
                    pred_aqi = pred_scaled * target_std + target_mean + last[:, None]
                    true_aqi = target_scaled * target_std + target_mean + last[:, None]
                else:
                    pred_aqi = pred_scaled * target_std + target_mean
                    true_aqi = target_scaled * target_std + target_mean
                err = (pred_aqi - true_aqi).double()
                abs_sum += float(err.abs().sum())
                square_sum += float((err * err).sum())
                n_values += err.numel()
        val_seconds = time.perf_counter() - val_start
        train_loss = train_loss_sum / train_items
        val_loss = val_loss_sum / val_items
        val_mae, val_rmse = abs_sum / n_values, math.sqrt(square_sum / n_values)
        scheduler.step(val_loss)
        epoch_seconds = time.perf_counter() - epoch_start
        row = {"epoch": epoch, "train_loss": train_loss, "val_loss": val_loss,
               "val_mae_aqi": val_mae, "val_rmse_aqi": val_rmse,
               "train_seconds": train_seconds, "validation_seconds": val_seconds,
               "seconds": epoch_seconds, "learning_rate": optimizer.param_groups[0]["lr"]}
        history.append(row)
        print(f"epoch {epoch}/{args.max_epochs} train_loss={train_loss:.6f} val_MAE_AQI={val_mae:.3f} "
              f"val_RMSE_AQI={val_rmse:.3f} train_s={train_seconds:.2f} val_s={val_seconds:.2f} "
              f"epoch_s={epoch_seconds:.2f}", flush=True)
        if val_loss < best_val:
            best_val, stale = val_loss, 0
            torch.save({"model_state_dict": model.state_dict(), "model": args.model,
                        "features": args.features, "target": args.target, "seed": args.seed,
                        "hidden_size": args.hidden, "num_layers": 2, "dropout": 0.2,
                        "input_steps": 24, "output_steps": 24, "target_mean": target_mean,
                        "target_std": target_std, "feature_mean": feature_mean,
                        "feature_std": feature_std, "best_val_loss": best_val, "epoch": epoch}, checkpoint_path)
        else:
            stale += 1
        if len(history):
            with csv_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(history[0]))
                writer.writeheader()
                writer.writerows(history)
        if stale >= 5:
            print("early stopping: validation loss did not improve for 5 epochs", flush=True)
            break

    plt.figure(figsize=(8, 5))
    plt.plot([r["epoch"] for r in history], [r["train_loss"] for r in history], label="train")
    plt.plot([r["epoch"] for r in history], [r["val_loss"] for r in history], label="validation")
    plt.xlabel("Epoch")
    plt.ylabel("Huber loss (scaled target)")
    plt.title(stem)
    plt.legend()
    plt.tight_layout()
    plt.savefig(plot_path, dpi=140)
    plt.close()
    print(f"best_checkpoint={checkpoint_path}; log={csv_path}; loss_curve={plot_path}", flush=True)


if __name__ == "__main__":
    main()
