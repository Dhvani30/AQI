import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from services import station_cache


class StationCacheForecastWindowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.db_path_patch = patch.object(
            station_cache, "DB_PATH", Path(self.temporary.name) / "hourly.sqlite"
        )
        self.initialized_patch = patch.object(station_cache, "_INITIALIZED", False)
        self.db_path_patch.start()
        self.initialized_patch.start()
        station_cache.initialize()
        self.cutoff = pd.Timestamp("2026-12-01T14:00:00Z")

    def tearDown(self):
        self.initialized_patch.stop()
        self.db_path_patch.stop()
        self.temporary.cleanup()

    def _insert_hours(self, missing_indexes):
        hours = pd.date_range(end=self.cutoff, periods=24, freq="h")
        records = [
            {
                "hour_utc": hour,
                "pm25": None if index in missing_indexes else float(index + 1),
                "aqi_pm25": None if index in missing_indexes else float(index + 2),
            }
            for index, hour in enumerate(hours)
        ]
        station_cache.upsert_hours(123, records)

    def test_accepts_short_interior_gap_for_forecast_interpolation(self):
        self._insert_hours({8, 9, 10})

        result = station_cache.get_latest_complete_window(123, self.cutoff)

        self.assertTrue(result["usable_for_forecast"])
        self.assertFalse(result["is_complete"])
        self.assertEqual(result["complete_hours_24"], 21)
        self.assertEqual(result["interpolated_hours"], 3)
        self.assertEqual(len(result["frame"]), 24)

    def test_rejects_window_with_more_than_six_missing_hours(self):
        self._insert_hours(set(range(8, 15)))

        result = station_cache.get_latest_complete_window(123, self.cutoff)

        self.assertFalse(result["usable_for_forecast"])
        self.assertIsNone(result["data_as_of"])


if __name__ == "__main__":
    unittest.main()
