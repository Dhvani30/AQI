"""Train an LSTM or GRU using sequence train/validation NPZs; outputs are checkpoints, epoch logs, and loss plots under ml/outputs/."""
from __future__ import annotations

import argparse
import csv
import random
import time
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from models import GRUForecaster, LSTMForecaster


ROOT = Path(__file__).resolve().parents[1]
SEQUENCE_DIR = ROOT / "data" / "processed" / "sequences"
SCALER_PATH = ROOT / "ml" / "outputs" / "seq_scalers.joblib"
MODEL_DIR = ROOT / "ml" / "outputs" / "models"
PLOT_DIR = ROOT / "ml" / "outputs" / "plots"
SEED = 42
BATCH_SIZE = 128
MAX_EPOCHS = 100
EARLY_STOPPING_PATIENCE = 10
GRADIENT_CLIP_NORM = 1.0
LEARNING_RATE = 1e-3


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)


def read_arrays(features: str, split: str) -> tuple[torch.Tensor, torch.Tensor]:
    path = SEQUENCE_DIR / f"{features}_{split}.npz"
    if not path.exists():
        raise FileNotFoundError(f"Sequence array missing: {path}")
    with np.load(path, allow_pickle=False) as data:
        x = np.asarray(data["X"], dtype=np.float32)
        y = np.asarray(data["y"], dtype=np.float32)
    if x.ndim != 3 or x.shape[1] != 24 or y.ndim != 2 or y.shape[1] != 24 or len(x) != len(y):
        raise ValueError(f"Unexpected sequence shapes in {path}: X={x.shape}, y={y.shape}")
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError(f"Non-finite value found in saved sequences: {path}")
    return torch.from_numpy(x), torch.from_numpy(y)


def model_class(name: str):
    return LSTMForecaster if name == "lstm" else GRUForecaster


def evaluate(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    target_mean: float,
    target_std: float,
    device: torch.device,
) -> tuple[float, float]:
    model.eval()
    total_loss = 0.0
    total_absolute_error = 0.0
    total_values = 0
    with torch.no_grad():
        for x_batch, y_batch in loader:
            x_batch, y_batch = x_batch.to(device), y_batch.to(device)
            prediction_scaled = model(x_batch)
            # Evaluate and optimize Huber loss in the unscaled EPA AQI index space.
            prediction_aqi = prediction_scaled * target_std + target_mean
            target_aqi = y_batch * target_std + target_mean
            loss = criterion(prediction_aqi, target_aqi)
            count = y_batch.numel()
            total_loss += float(loss.item()) * count
            total_absolute_error += float(torch.abs(prediction_aqi - target_aqi).sum().item())
            total_values += count
    if total_values == 0:
        raise ValueError("Validation loader is empty")
    return total_loss / total_values, total_absolute_error / total_values


def main() -> None:
    parser = argparse.ArgumentParser(description="Train an LSTM or GRU sequence AQI forecaster.")
    parser.add_argument("--model", choices=("lstm", "gru"), required=True)
    parser.add_argument("--features", choices=("A", "B", "C"), required=True)
    args = parser.parse_args()

    seed_everything(SEED)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    device = torch.device("cpu")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    scaler_sets = joblib.load(SCALER_PATH)
    if args.features not in scaler_sets:
        raise ValueError(f"Feature set {args.features} is absent from {SCALER_PATH}")
    target_mean = float(scaler_sets[args.features]["target_mean_aqi"])
    target_std = float(scaler_sets[args.features]["target_std_aqi"])

    train_x, train_y = read_arrays(args.features, "train")
    val_x, val_y = read_arrays(args.features, "val")
    if not len(train_x) or not len(val_x):
        raise ValueError(f"Training and validation must be non-empty; got train={len(train_x)}, val={len(val_x)}")
    train_loader_generator = torch.Generator(device="cpu").manual_seed(SEED)
    train_loader = DataLoader(
        TensorDataset(train_x, train_y), batch_size=BATCH_SIZE, shuffle=True,
        num_workers=0, generator=train_loader_generator,
    )
    val_loader = DataLoader(TensorDataset(val_x, val_y), batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

    network = model_class(args.model)(n_features=train_x.shape[2]).to(device)
    optimizer = torch.optim.Adam(network.parameters(), lr=LEARNING_RATE)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=4, min_lr=1e-6)
    criterion = nn.HuberLoss(delta=1.0)
    stem = f"{args.model}_{args.features}"
    checkpoint_path = MODEL_DIR / f"{stem}.pt"
    log_path = MODEL_DIR / f"{stem}_log.csv"
    plot_path = PLOT_DIR / f"{stem}_loss.png"
    epoch_logs: list[dict[str, float | int]] = []
    best_val_loss = float("inf")
    best_val_mae = float("nan")
    best_epoch = 0
    stale_epochs = 0

    print(f"Training {args.model.upper()} with feature set {args.features} on CPU; train={len(train_x):,}, val={len(val_x):,} windows; test data will not be loaded.", flush=True)
    for epoch in range(1, MAX_EPOCHS + 1):
        epoch_start = time.perf_counter()
        network.train()
        train_loss_sum = 0.0
        train_value_count = 0
        for x_batch, y_batch in train_loader:
            x_batch, y_batch = x_batch.to(device), y_batch.to(device)
            optimizer.zero_grad(set_to_none=True)
            prediction_scaled = network(x_batch)
            prediction_aqi = prediction_scaled * target_std + target_mean
            target_aqi = y_batch * target_std + target_mean
            loss = criterion(prediction_aqi, target_aqi)
            loss.backward()
            nn.utils.clip_grad_norm_(network.parameters(), GRADIENT_CLIP_NORM)
            optimizer.step()
            count = y_batch.numel()
            train_loss_sum += float(loss.item()) * count
            train_value_count += count

        train_loss = train_loss_sum / train_value_count
        val_loss, val_mae_aqi = evaluate(network, val_loader, criterion, target_mean, target_std, device)
        scheduler.step(val_loss)
        epoch_seconds = time.perf_counter() - epoch_start
        learning_rate = float(optimizer.param_groups[0]["lr"])
        epoch_logs.append({
            "epoch": epoch,
            "train_huber_aqi": train_loss,
            "val_huber_aqi": val_loss,
            "val_mae_aqi": val_mae_aqi,
            "seconds": epoch_seconds,
            "learning_rate": learning_rate,
        })

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_val_mae = val_mae_aqi
            best_epoch = epoch
            stale_epochs = 0
            torch.save({
                "model_state_dict": network.state_dict(),
                "model": args.model,
                "features": args.features,
                "input_steps": 24,
                "output_steps": 24,
                "n_features": int(train_x.shape[2]),
                "hidden_size": 64,
                "num_layers": 2,
                "dropout": 0.2,
                "seed": SEED,
                "best_epoch": best_epoch,
                "best_val_huber_aqi": best_val_loss,
                "best_val_mae_aqi": best_val_mae,
                "target_mean_aqi": target_mean,
                "target_std_aqi": target_std,
                "device": "cpu",
            }, checkpoint_path)
        else:
            stale_epochs += 1

        with log_path.open("w", newline="", encoding="utf-8") as log_file:
            writer = csv.DictWriter(log_file, fieldnames=list(epoch_logs[0].keys()))
            writer.writeheader()
            writer.writerows(epoch_logs)

        print(
            f"Epoch {epoch:03d}/{MAX_EPOCHS} | train Huber={train_loss:.4f} AQI | "
            f"val Huber={val_loss:.4f} AQI | val MAE={val_mae_aqi:.3f} AQI | "
            f"{epoch_seconds:.2f}s | lr={learning_rate:.2g}",
            flush=True,
        )
        if stale_epochs >= EARLY_STOPPING_PATIENCE:
            print(f"Early stopping after {EARLY_STOPPING_PATIENCE} epochs without validation-loss improvement.", flush=True)
            break

    train_curve = np.asarray([row["train_huber_aqi"] for row in epoch_logs], dtype=float)
    val_curve = np.asarray([row["val_huber_aqi"] for row in epoch_logs], dtype=float)
    if best_epoch < len(epoch_logs):
        after_best_train = train_curve[best_epoch:]
        after_best_val = val_curve[best_epoch:]
        diverges = (
            len(after_best_train) >= 2
            and train_curve[-1] < train_curve[best_epoch - 1] - 1e-4
            and val_curve[-1] > best_val_loss * 1.05
        )
    else:
        diverges = False
    overfit_report = "curves diverge after the best epoch (possible overfitting)" if diverges else "no clear train/validation divergence by the configured criterion"

    plt.figure(figsize=(9, 5))
    plt.plot([row["epoch"] for row in epoch_logs], train_curve, label="Train Huber (AQI scale)")
    plt.plot([row["epoch"] for row in epoch_logs], val_curve, label="Validation Huber (AQI scale)")
    plt.axvline(best_epoch, color="black", linestyle="--", linewidth=1, label=f"Best epoch {best_epoch}")
    plt.title(f"{args.model.upper()} feature set {args.features}: training curves")
    plt.xlabel("Epoch"); plt.ylabel("Huber loss in AQI index space"); plt.legend(); plt.tight_layout()
    plt.savefig(plot_path, dpi=150, bbox_inches="tight")
    plt.close()

    mean_epoch_seconds = float(np.mean([row["seconds"] for row in epoch_logs]))
    median_epoch_seconds = float(np.median([row["seconds"] for row in epoch_logs]))
    summary = (
        f"Training complete: {len(epoch_logs)} epochs; best epoch {best_epoch}; "
        f"best validation Huber {best_val_loss:.4f} (AQI scale); "
        f"best validation MAE {best_val_mae:.3f} AQI; {overfit_report}; "
        f"mean/median epoch time {mean_epoch_seconds:.2f}/{median_epoch_seconds:.2f}s."
    )
    print(summary, flush=True)
    print(f"Checkpoint: {checkpoint_path.relative_to(ROOT)}", flush=True)
    print(f"Epoch log: {log_path.relative_to(ROOT)}", flush=True)
    print(f"Loss curve: {plot_path.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
