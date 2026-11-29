"""Local India AQI forecaster backed by the packaged three-seed ensemble."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import torch

try:
    from .models import GRUForecaster, LSTMForecaster
except ImportError:  # direct execution from ml/ as well as ``import ml.predict_india``
    from models import GRUForecaster, LSTMForecaster

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "india" / "clean"
PACKAGE = ROOT / "ml" / "outputs" / "models_india" / "final"
FEATURES = ["aqi_pm25", "hour_sin", "hour_cos", "month_sin", "month_cos", "temperature", "humidity"]


@lru_cache(maxsize=1)
def _package_config() -> dict:
    import json
    return json.loads((PACKAGE / "config.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=3)
def _load_model(seed: int):
    config = _package_config()
    kind = config["selected_model"]
    path = PACKAGE / f"{kind}_B_delta_s{seed}.pt"
    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    cls = GRUForecaster if kind == "gru" else LSTMForecaster
    model = cls(len(checkpoint["feature_mean"]), hidden_size=int(checkpoint["hidden_size"]),
                output_steps=24, dropout=float(checkpoint["dropout"]))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    return model, checkpoint


def _utc(value) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC")
    return timestamp.tz_convert("UTC")


def _features(frame: pd.DataFrame, times: pd.DatetimeIndex) -> np.ndarray:
    hour = times.hour.to_numpy(dtype=np.float32)
    month = times.month.to_numpy(dtype=np.float32)
    values = np.column_stack([
        pd.to_numeric(frame["aqi_pm25"], errors="coerce").to_numpy(dtype=np.float32),
        np.sin(2 * np.pi * hour / 24.0), np.cos(2 * np.pi * hour / 24.0),
        np.sin(2 * np.pi * (month - 1) / 12.0), np.cos(2 * np.pi * (month - 1) / 12.0),
        pd.to_numeric(frame["temperature"], errors="coerce").to_numpy(dtype=np.float32),
        pd.to_numeric(frame["humidity"], errors="coerce").to_numpy(dtype=np.float32),
    ]).astype(np.float32, copy=False)
    return values


def predict_next_24h(station_id: int, as_of) -> pd.DataFrame:
    """Predict 24 hourly AQI values after ``as_of`` using the latest contiguous B window.

    ``as_of`` is inclusive and represents the timestamp of the last input hour.
    Raises ValueError with a specific gap/missing-value message when the clean
    station partition cannot supply all 24 consecutive input hours.
    """
    cutoff = _utc(as_of).floor("h")
    path = CLEAN / f"station_id={int(station_id)}" / "part-0.parquet"
    if not path.exists():
        raise ValueError(f"No cleaned hourly data found for station_id={station_id}")
    required = ["timestamp", "aqi_pm25", "temperature", "humidity"]
    frame = pd.read_parquet(path, columns=required)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp", kind="stable")
    frame = frame.drop_duplicates("timestamp", keep="last").set_index("timestamp")
    expected = pd.date_range(end=cutoff, periods=24, freq="h", tz="UTC")
    window = frame.reindex(expected)
    if len(window) != 24 or not window.index.equals(expected):
        raise ValueError(f"Station {station_id} does not have a contiguous 24-hour UTC window ending {cutoff.isoformat()}")
    numeric = window[["aqi_pm25", "temperature", "humidity"]].apply(pd.to_numeric, errors="coerce")
    bad_times = numeric.isna().any(axis=1)
    if bad_times.any():
        missing = [ts.isoformat() for ts in expected[bad_times.to_numpy()][:5]]
        raise ValueError(f"Station {station_id} has missing AQI/temperature/humidity in its 24-hour window at {', '.join(missing)}")
    x = _features(numeric, expected)
    if not np.isfinite(x).all():
        raise ValueError(f"Station {station_id} has non-finite values in its 24-hour input window")
    last_aqi = float(x[-1, 0])
    forecasts = []
    config = _package_config()
    for seed in config["seeds"]:
        model, checkpoint = _load_model(int(seed))
        scaled = x.copy()
        mean = np.asarray(checkpoint["feature_mean"], dtype=np.float32)
        std = np.maximum(np.asarray(checkpoint["feature_std"], dtype=np.float32), 1e-8)
        scaled -= mean
        scaled /= std
        with torch.inference_mode():
            delta = model(torch.from_numpy(scaled[None, :, :])).cpu().numpy()[0]
        forecasts.append(delta * float(checkpoint["target_std"]) + float(checkpoint["target_mean"]) + last_aqi)
    forecast_aqi = np.mean(np.stack(forecasts), axis=0).astype(np.float32)
    timestamps = pd.date_range(start=cutoff + pd.Timedelta(hours=1), periods=24, freq="h", tz="UTC")
    return pd.DataFrame({"timestamp": timestamps, "aqi": forecast_aqi})


__all__ = ["predict_next_24h"]
