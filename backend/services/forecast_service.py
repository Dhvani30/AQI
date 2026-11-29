"""Load and serve the packaged India AQI forecast ensembles."""
from __future__ import annotations

import json
import math
import sys
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[2]
ML_DIR = ROOT / "ml"
FINAL_DIR = ML_DIR / "outputs" / "models_india" / "final"
SCALERS_PATH = ML_DIR / "outputs" / "india_scalers.json"
STATION_TABLE_PATH = ROOT / "data" / "india" / "station_table.csv"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

from models import GRUForecaster, LSTMForecaster  # noqa: E402
from registry import get_champion, version_dir, list_versions  # noqa: E402
from services.health_service import classify_aqi  # noqa: E402
from services.recent_data import get_recent_window  # noqa: E402

_SERVICE = None
_SERVICE_LOCK = threading.Lock()


def _utc(value) -> pd.Timestamp:
    result = pd.Timestamp(value)
    return result.tz_localize("UTC") if result.tzinfo is None else result.tz_convert("UTC")


class ForecastService:
    def __init__(self) -> None:
        champion = get_champion()
        if champion is None:
            raise RuntimeError("No champion model is registered")
        self.champion = champion
        self.package_dir = version_dir(champion["version"])
        self.config = json.loads((self.package_dir / "config.json").read_text(encoding="utf-8"))
        v1_path = self.package_dir / "intervals.json"
        v2_path = self.package_dir / "intervals_v2.json"
        if v2_path.exists():
            v2_candidate = json.loads(v2_path.read_text(encoding="utf-8"))
            use_v2 = bool(v2_candidate.get("november_comparison", {}).get("use_v2", False))
            self.intervals = v2_candidate if use_v2 else json.loads(v1_path.read_text(encoding="utf-8"))
            self.interval_version = "v2" if use_v2 else "v1"
        else:
            self.intervals = json.loads(v1_path.read_text(encoding="utf-8"))
            self.interval_version = "v1"
        scaler_path = self.package_dir / "india_scalers.json"
        if not scaler_path.exists(): scaler_path = SCALERS_PATH
        self.scalers = json.loads(scaler_path.read_text(encoding="utf-8"))["feature_sets"]
        self.model_version = champion["version"]
        self.seeds = tuple(int(seed) for seed in self.config["seeds"])
        self.selected = self.config["selected_model"]
        self.device = torch.device("cpu")
        self.models: dict[tuple[str, int], tuple[torch.nn.Module, dict]] = {}
        torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
        self._load_model(self.selected, "B", seed=None)
        self._load_model("gru", "A", seed=42)
        self.stations = pd.read_csv(STATION_TABLE_PATH)
        self.stations["station_id"] = pd.to_numeric(self.stations["station_id"], errors="coerce")
        self.stations["latitude"] = pd.to_numeric(self.stations["latitude"], errors="coerce")
        self.stations["longitude"] = pd.to_numeric(self.stations["longitude"], errors="coerce")
        self.stations = self.stations.dropna(subset=["station_id", "latitude", "longitude"]).copy()
        self.stations["station_id"] = self.stations["station_id"].astype(int)

    def _load_model(self, kind: str, feature: str, seed: int | None):
        seeds = self.seeds if seed is None else (int(seed),)
        for item_seed in seeds:
            key = (feature, item_seed)
            if key in self.models:
                continue
            if feature == "B":
                path = self.package_dir / f"{kind}_B_delta_s{item_seed}.pt"
            else:
                path = self.package_dir / f"{kind}_A_delta_s{item_seed}.pt"
                if not path.exists():
                    path = ML_DIR / "outputs" / "models_india" / f"{kind}_A_delta_s{item_seed}.pt"
            checkpoint = torch.load(path, map_location="cpu", weights_only=False)
            model_cls = GRUForecaster if kind == "gru" else LSTMForecaster
            model = model_cls(len(checkpoint["feature_mean"]), hidden_size=int(checkpoint["hidden_size"]),
                              output_steps=24, dropout=float(checkpoint["dropout"]))
            model.load_state_dict(checkpoint["model_state_dict"])
            model.eval()
            self.models[key] = (model, checkpoint)

    def _features(self, frame: pd.DataFrame, feature: str) -> tuple[np.ndarray, list[str]]:
        scaler = self.scalers[feature]
        names = scaler["feature_names"]
        times = pd.DatetimeIndex(pd.to_datetime(frame["timestamp"], utc=True))
        hour = times.hour.to_numpy(dtype=np.float32)
        month = times.month.to_numpy(dtype=np.float32)
        def numeric_column(name: str) -> np.ndarray:
            source = frame[name] if name in frame else pd.Series(np.nan, index=frame.index)
            return pd.to_numeric(source, errors="coerce").to_numpy(dtype=np.float32)
        values = {
            "aqi_pm25": numeric_column("aqi_pm25"),
            "hour_sin": np.sin(2 * np.pi * hour / 24.0),
            "hour_cos": np.cos(2 * np.pi * hour / 24.0),
            "month_sin": np.sin(2 * np.pi * (month - 1) / 12.0),
            "month_cos": np.cos(2 * np.pi * (month - 1) / 12.0),
            "temperature": numeric_column("temperature"),
            "humidity": numeric_column("humidity"),
        }
        return np.column_stack([values[name] for name in names]).astype(np.float32), names

    def _predict(self, window: pd.DataFrame, feature: str) -> np.ndarray:
        x, _ = self._features(window, feature)
        last_aqi = float(x[-1, 0])
        prediction_list = []
        seeds = self.seeds if feature == "B" else (42,)
        for seed in seeds:
            model, checkpoint = self.models[(feature, seed)]
            scaled = x.copy()
            mean = np.asarray(checkpoint["feature_mean"], dtype=np.float32)
            std = np.maximum(np.asarray(checkpoint["feature_std"], dtype=np.float32), 1e-8)
            scaled -= mean
            scaled /= std
            with torch.inference_mode():
                delta_scaled = model(torch.from_numpy(scaled[None, :, :])).cpu().numpy()[0]
            prediction_list.append(delta_scaled * float(checkpoint["target_std"]) +
                                   float(checkpoint["target_mean"]) + last_aqi)
        return np.mean(np.stack(prediction_list), axis=0)

    def _nearest_candidates(self, lat: float, lon: float) -> pd.DataFrame:
        from spatial import haversine_km
        stations = self.stations.copy()
        stations["distance_km"] = haversine_km(lat, lon, stations["latitude"].to_numpy(), stations["longitude"].to_numpy())
        return stations.loc[stations["distance_km"] <= 50].sort_values("distance_km", kind="stable")

    def forecast(self, lat: float, lon: float, hours: int, as_of, mode: str, personal_threshold: int | None = None) -> dict:
        cutoff = _utc(as_of).floor("h")
        candidates = self._nearest_candidates(lat, lon)
        selected = []
        reasons = []
        for row in candidates.itertuples(index=False):
            recent = get_recent_window(int(row.station_id), cutoff, mode=mode)
            if recent.get("status") != "ok":
                reasons.append(f"Station {int(row.station_id)}: {recent.get('reason', 'insufficient data')}" )
                continue
            window = recent["window"]
            has_weather = ("temperature" in window and "humidity" in window and
                           window["temperature"].notna().all() and window["humidity"].notna().all())
            variant = "B" if has_weather else "A"
            prediction = self._predict(window, variant)
            latest_aqi = float(window["aqi_pm25"].iloc[-1])
            band_index = int(np.digitize([latest_aqi], [50, 100, 200], right=True)[0])
            band_key = ["0-50", "51-100", "101-200", ">200"][band_index]
            calibrated_key = self.intervals["band_mapping"][band_key]
            quantiles = self.intervals["bands"][calibrated_key]["horizons"]
            scale = float(self.intervals.get("interval_scale", 1.0))
            lower = np.array([prediction[h] - float(quantiles[str(h + 1)]["q90"]) * scale for h in range(24)])
            upper = np.array([prediction[h] - float(quantiles[str(h + 1)]["q10"]) * scale for h in range(24)])
            selected.append({"station_id": int(row.station_id), "station_name": str(row.station_name),
                             "latitude": float(row.latitude), "longitude": float(row.longitude),
                             "distance_km": float(row.distance_km), "variant": variant,
                             "prediction": prediction, "lower": lower, "upper": upper,
                             "last_input_aqi": latest_aqi, "latest_observed": recent["latest_observed"]})
            if len(selected) == 3:
                break
        base = {"location": {"lat": lat, "lon": lon}, "request_time": datetime.now(timezone.utc).isoformat(),
                "as_of": cutoff.isoformat(), "data_source": mode, "model_version": self.model_version,
                "stations_used": [], "forecast": [], "latest_observed": None,
                "method": "inverse_distance_weighting (power=2)"}
        if not selected:
            base.update({"status": "no_forecast", "reason": "; ".join(reasons[:3]) if reasons else
                         "No station is within 50 km of the requested location."})
            return base
        base["stations_used"] = [{"id": item["station_id"], "name": item["station_name"],
                                  "distance_km": round(item["distance_km"], 3), "model_variant": item["variant"]}
                                 for item in selected]
        nearest = selected[0]
        observed = nearest["latest_observed"]
        base["latest_observed"] = {"station_id": nearest["station_id"], "timestamp": _utc(observed["timestamp"]).isoformat(),
                                   "source": "observed", "values": {name: (None if pd.isna(observed.get(name)) else float(observed[name]))
                                                                         for name in ("pm25", "pm10", "no2", "o3", "co")}}
        from spatial import idw_estimate
        observed_time = _utc(observed["timestamp"])
        age_hours = max(0.0, (cutoff - observed_time).total_seconds() / 3600.0)
        nearest_distance = float(nearest["distance_km"])
        confidence = "high" if age_hours < 2 and nearest_distance < 10 else (
            "medium" if age_hours < 6 and nearest_distance < 25 else "low")
        base["confidence"] = confidence
        for h in range(1, hours + 1):
            point = {}
            for field in ("prediction", "lower", "upper"):
                station_values = pd.DataFrame([{"latitude": item["latitude"], "longitude": item["longitude"],
                                                "aqi_pm25": float(item[field][h - 1])} for item in selected])
                point[field] = float(idw_estimate(lat, lon, station_values, power=2, k=3, max_radius_km=50))
            aqi = int(np.clip(np.floor(point["prediction"] + 0.5), 0, 500))
            lower = int(np.clip(np.floor(point["lower"] + 0.5), 0, 500))
            upper = int(np.clip(np.floor(point["upper"] + 0.5), 0, 500))
            health = classify_aqi(aqi)
            forecast_point = {"timestamp": (cutoff + pd.Timedelta(hours=h)).isoformat(), "hour_ahead": h,
                              "aqi": aqi, "lower": min(lower, upper), "upper": max(lower, upper), **health}
            if personal_threshold is not None:
                forecast_point["exceeds_personal_threshold"] = aqi > int(personal_threshold)
            base["forecast"].append(forecast_point)
        base.update({"status": "ok", "reason": None})
        return base


def initialize_forecast_service() -> ForecastService:
    global _SERVICE
    with _SERVICE_LOCK:
        if _SERVICE is None:
            _SERVICE = ForecastService()
    return _SERVICE


def get_forecast_service() -> ForecastService:
    return _SERVICE if _SERVICE is not None else initialize_forecast_service()

