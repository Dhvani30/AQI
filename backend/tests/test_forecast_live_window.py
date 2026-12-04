import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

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
