"""Forecast the next 24 hours; inputs are station_id/as_of plus cleaned station history, scaler and packaged weights, output is UTC timestamps with AQI values or an error."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch

from models import GRUForecaster, LSTMForecaster


ROOT = Path(__file__).resolve().parents[1]
TRAIN_PATH = ROOT / "data" / "processed" / "train_clean.csv"
PACKAGE_DIR = ROOT / "ml" / "outputs" / "models" / "final"
SCALERS_PATH = ROOT / "ml" / "outputs" / "seq_scalers.joblib"


def _as_utc(value: str | pd.Timestamp) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    else:
        timestamp = timestamp.tz_convert("UTC")
    return timestamp


def _features_for_index(index: pd.DatetimeIndex, frame: pd.DataFrame) -> pd.DataFrame:
    features = pd.DataFrame(index=index)
    features["aqi_pm25"] = pd.to_numeric(frame["aqi_pm25"], errors="coerce").to_numpy(dtype=float)
    hour = index.hour.to_numpy(dtype=float)
    month = index.month.to_numpy(dtype=float)
    features["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    features["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    features["month_sin"] = np.sin(2 * np.pi * (month - 1) / 12)
    features["month_cos"] = np.cos(2 * np.pi * (month - 1) / 12)
    for column in ("temperature", "humidity"):
        features[column] = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=float)
    return features


def predict_next_24h(station_id: int, as_of: str | pd.Timestamp) -> pd.DataFrame | str:
    """Forecast 24 next-hour AQI points from the latest contiguous window ending at as_of.

    The function returns a DataFrame with UTC timestamps and AQI values, or an
    error string if the requested station/window has missing or non-hourly data.
    A naive as_of value is interpreted as UTC; it must match an hourly grid point.
    """
    try:
        config_path = PACKAGE_DIR / "seq_config.json"
        if not config_path.exists():
            return f"Error: final model package not found at {config_path}. Run ml/07_evaluate.py first."
        config = json.loads(config_path.read_text(encoding="utf-8"))
        model_name = config["chosen_model"]
        feature_set = config["features"]
        feature_names = config["feature_sets"][feature_set]["features"]
        requested_as_of = _as_utc(as_of)
        if not TRAIN_PATH.exists():
            return f"Error: training history file not found: {TRAIN_PATH}"
        data = pd.read_csv(TRAIN_PATH)
        data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce", utc=True)
        station = data.loc[data["station_id"] == station_id].dropna(subset=["timestamp"]).copy()
        if station.empty:
            return f"Error: station_id {station_id} is not present in train_clean.csv."
        station = station.sort_values("timestamp").drop_duplicates("timestamp", keep="first").set_index("timestamp")
        hourly_index = pd.date_range(station.index.min(), station.index.max(), freq="h", tz="UTC", name="timestamp")
        hourly = station.reindex(hourly_index)
        if requested_as_of not in hourly.index:
            return f"Error: as_of {requested_as_of.isoformat()} is not on station {station_id}'s hourly UTC grid."
        end = hourly.index.get_loc(requested_as_of)
        if not isinstance(end, (int, np.integer)):
            return f"Error: requested timestamp is ambiguous for station {station_id}."
        start = end - int(config["input_window_hours"]) + 1
        if start < 0:
            return f"Error: station {station_id} has fewer than {config['input_window_hours']} history hours at {requested_as_of.isoformat()}."
        window = hourly.iloc[start:end + 1]
        if len(window) != config["input_window_hours"] or (window.index.to_series().diff().dropna() != pd.Timedelta(hours=1)).any():
            return f"Error: station {station_id} has a gap in the requested input window."
        feature_frame = _features_for_index(window.index, window)
        values = feature_frame[feature_names].to_numpy(dtype=np.float64)
        if not np.isfinite(values).all():
            missing = [column for column in feature_names if not np.isfinite(feature_frame[column].to_numpy(dtype=float)).all()]
            return f"Error: station {station_id} input window has missing required feature values: {', '.join(missing)}."

        scaler_bundle = joblib.load(SCALERS_PATH)[feature_set]
        feature_scaler = scaler_bundle["feature_scaler"]
        target_mean = float(scaler_bundle["target_mean_aqi"])
        target_std = float(scaler_bundle["target_std_aqi"])
        scaled = feature_scaler.transform(values).astype(np.float32)
        checkpoint_path = PACKAGE_DIR / config["chosen_model_weights"]
        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        network_type = LSTMForecaster if model_name == "lstm" else GRUForecaster
        model = network_type(n_features=len(feature_names), hidden_size=64, output_steps=24, dropout=0.2)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        torch.set_num_threads(1)
        with torch.no_grad():
            prediction_scaled = model(torch.from_numpy(scaled[None, ...])).squeeze(0).numpy()
        prediction_aqi = prediction_scaled * target_std + target_mean
        forecast_times = pd.date_range(requested_as_of + pd.Timedelta(hours=1), periods=24, freq="h", tz="UTC")
        return pd.DataFrame({"station_id": int(station_id), "timestamp": forecast_times, "aqi": prediction_aqi.astype(float)})
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}"
