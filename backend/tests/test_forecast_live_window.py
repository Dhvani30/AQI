import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from router.forecast import forecast_aqi
from services.forecast_service import ForecastService


class ForecastLiveWindowTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = pd.Timestamp("2026-12-01T14:00:00Z")
        self.hours = pd.date_range(end=self.cutoff - pd.Timedelta(hours=5), periods=24, freq="h")

    def cached(self, missing_indexes):
        frame = pd.DataFrame({
            "hour_utc": self.hours,
            "pm25": [None if index in missing_indexes else float(index + 1) for index in range(24)],
            "aqi_pm25": [None if index in missing_indexes else float(index + 2) for index in range(24)],
            "temperature": [None] * 24,
            "humidity": [None] * 24,
        })
        return {"frame": frame}

    def test_interpolates_bounded_gap_and_keeps_real_data_timestamp(self):
        result = ForecastService._live_window_from_cache(self.cached(range(5, 11)), self.cutoff)

        self.assertIsNotNone(result)
        self.assertEqual(result["interpolated_hours"], 6)
        self.assertEqual(result["data_as_of"], self.hours[-1])
        self.assertEqual(len(result["window"]), 24)
        self.assertTrue(result["window"]["aqi_pm25"].notna().all())

    def test_rejects_insufficient_coverage(self):
        result = ForecastService._live_window_from_cache(self.cached(range(7)), self.cutoff)

        self.assertIsNone(result)

    def test_uses_recent_complete_cached_window_as_stale_fallback(self):
        data_as_of = self.cutoff - pd.Timedelta(hours=5)
        timestamps = pd.date_range(end=data_as_of, periods=24, freq="h")
        frame = pd.DataFrame({
            "timestamp": timestamps,
            "pm25": [float(value) for value in range(24)],
            "aqi_pm25": [float(value + 1) for value in range(24)],
        })

        result = ForecastService._stale_live_window_from_cache(
            {"usable_for_forecast": True, "data_as_of": data_as_of, "frame": frame},
            self.cutoff,
        )

        self.assertIsNotNone(result)
        self.assertTrue(result["is_stale"])
        self.assertEqual(result["data_as_of"], data_as_of)
        self.assertEqual(len(result["window"]), 24)

    def test_rejects_cached_window_at_stale_age_limit(self):
        data_as_of = self.cutoff - pd.Timedelta(hours=72)
        frame = pd.DataFrame({
            "timestamp": pd.date_range(end=data_as_of, periods=24, freq="h"),
            "pm25": [float(value) for value in range(24)],
            "aqi_pm25": [float(value + 1) for value in range(24)],
        })

        result = ForecastService._stale_live_window_from_cache(
            {"usable_for_forecast": True, "data_as_of": data_as_of, "frame": frame},
            self.cutoff,
        )

        self.assertIsNone(result)

    def test_stale_forecast_rolls_model_forward_and_returns_full_horizon(self):
        service = ForecastService.__new__(ForecastService)
        service.model_version = "test-model"
        service.intervals = {
            "band_mapping": {
                "51-100": "51-100",
                "101-200": "101-200",
            },
            "bands": {
                "51-100": {
                    "horizons": {
                        str(hour): {"q90": 10, "q10": -10}
                        for hour in range(1, 25)
                    },
                },
                "101-200": {
                    "horizons": {
                        str(hour): {"q90": 10, "q10": -10}
                        for hour in range(1, 25)
                    },
                },
            },
            "interval_scale": 1,
        }
        data_as_of = self.cutoff - pd.Timedelta(hours=30)
        window = pd.DataFrame({
            "timestamp": pd.date_range(end=data_as_of, periods=24, freq="h"),
            "aqi_pm25": [100.0] * 24,
            "temperature": [None] * 24,
            "humidity": [None] * 24,
        })
        recent = {
            "status": "ok",
            "window": window,
            "data_as_of": data_as_of,
            "latest_observed": {
                "timestamp": data_as_of,
                "pm25": 10,
                "aqi_pm25": 100,
                "pm10": None,
                "no2": None,
                "o3": None,
                "co": None,
            },
            "interpolated_hours": 0,
            "is_stale": True,
        }
        candidates = pd.DataFrame([{
            "station_id": 1,
            "station_name": "Test station",
            "latitude": 28.6,
            "longitude": 77.2,
            "distance_km": 0.0,
        }])

        with (
            patch.object(service, "_nearest_candidates", return_value=candidates),
            patch.object(service, "_cached_live_window", return_value=recent),
            patch.object(service, "_predict", return_value=np.arange(24, dtype=float) + 100) as predict,
        ):
            result = service.forecast(28.6, 77.2, 24, self.cutoff, "live", fallback_aqi=142)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["method"], "single_station_model_roll_forward")
        self.assertEqual(result["hours_old"], 30)
        self.assertEqual(len(result["forecast"]), 24)
        self.assertEqual(result["forecast"][0]["hour_ahead"], 1)
        self.assertEqual(result["forecast"][0]["timestamp"], (self.cutoff + pd.Timedelta(hours=1)).isoformat())
        self.assertEqual(result["forecast"][0]["aqi"], 100)
        self.assertEqual(result["forecast"][-1]["hour_ahead"], 24)
        self.assertEqual(result["forecast"][-1]["aqi"], 123)
        self.assertTrue(all(point["is_estimate"] for point in result["forecast"]))
        self.assertTrue(result["forecast"][-1]["is_estimate"])
        self.assertEqual(result["confidence"], "low")
        self.assertEqual(predict.call_count, 3)

    def test_model_uses_current_aqi_seed_when_no_local_station_window_exists(self):
        service = ForecastService.__new__(ForecastService)
        service.model_version = "test-model"
        candidates = pd.DataFrame(columns=[
            "station_id", "station_name", "latitude", "longitude", "distance_km",
        ])

        with (
            patch.object(service, "_nearest_candidates", return_value=candidates),
            patch.object(
                service,
                "_predict",
                return_value=np.linspace(143.5, 139.5, 24),
            ) as predict,
        ):
            result = service.forecast(
                19.2, 72.85, 24, self.cutoff, "live", fallback_aqi=142
            )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["method"], "current_aqi_model_seeded_fallback")
        self.assertEqual(result["model_version"], "test-model")
        self.assertTrue(result["is_estimate"])
        self.assertEqual(result["confidence"], "low")
        self.assertEqual(len(result["forecast"]), 24)
        self.assertEqual(result["forecast"][0]["aqi"], 144)
        self.assertEqual(result["forecast"][-1]["aqi"], 140)
        self.assertNotEqual(result["forecast"][0]["aqi"], result["forecast"][-1]["aqi"])
        self.assertEqual(result["forecast"][-1]["hour_ahead"], 24)
        self.assertIsNone(result["forecast"][-1]["lower"])
        self.assertIsNone(result["forecast"][-1]["upper"])
        seed_window, feature_set = predict.call_args.args
        self.assertEqual(feature_set, "A")
        self.assertTrue((seed_window["aqi_pm25"] == 142).all())

    def test_live_endpoint_uses_project_forecast_service(self):
        expected = {"status": "ok", "forecast": []}

        with patch("services.forecast_service.get_forecast_service") as get_service:
            get_service.return_value.forecast.return_value = expected
            result = forecast_aqi(
                lat=28.6, lon=77.2, hours=24, as_of=None, fallback_aqi=142, credentials=None
            )

        self.assertEqual(result, expected)
        call = get_service.return_value.forecast.call_args
        self.assertEqual(call.args[0:3], (28.6, 77.2, 24))
        self.assertEqual(call.args[4], "live")
        self.assertEqual(call.args[6], 142)

    def test_uses_validation_calibration_not_comparison_selected_v2(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary)
            (package / "intervals.json").write_text(json.dumps({"source": "validation"}), encoding="utf-8")
            (package / "intervals_v2.json").write_text(
                json.dumps({"november_comparison": {"use_v2": True}}),
                encoding="utf-8",
            )

            intervals, version = ForecastService._load_intervals(package)

        self.assertEqual(intervals["source"], "validation")
        self.assertEqual(version, "v1")


if __name__ == "__main__":
    unittest.main()
