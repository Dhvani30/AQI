"""Small coverage and exact-station tests for reusable spatial estimates."""
from unittest import TestCase, main
from unittest.mock import patch

import pandas as pd

from ml import spatial


class EstimateAqiTests(TestCase):
    def setUp(self):
        self.hour = pd.Timestamp("2026-11-27T10:00:00Z")
        self.stations = pd.DataFrame([
            {"station_id": 1, "latitude": 19.07, "longitude": 72.87, "aqi_pm25": 80.0},
            {"station_id": 2, "latitude": 19.10, "longitude": 72.90, "aqi_pm25": 90.0},
            {"station_id": 3, "latitude": 19.04, "longitude": 72.83, "aqi_pm25": 70.0},
        ])

    def test_point_on_station_returns_observation(self):
        with patch.object(spatial, "_load_hour_stations", return_value=(self.stations, self.hour)):
            result = spatial.estimate_aqi(19.07, 72.87, self.hour, method="idw")
        self.assertEqual(result["value"], 80.0)
        self.assertLess(result["nearest_station_km"], 0.1)

    def test_far_outside_area_returns_no_estimate(self):
        with patch.object(spatial, "_load_hour_stations", return_value=(self.stations, self.hour)):
            result = spatial.estimate_aqi(0.0, 0.0, self.hour, method="idw")
        self.assertIsNone(result["value"])
        self.assertIn("25 km", result["message"])

    def test_hour_with_too_few_stations_returns_no_estimate(self):
        sparse = self.stations.iloc[:2].copy()
        with patch.object(spatial, "_load_hour_stations", return_value=(sparse, self.hour)):
            result = spatial.estimate_aqi(19.07, 72.87, self.hour, method="idw")
        self.assertIsNone(result["value"])
        self.assertIn("at least 3", result["message"])


if __name__ == "__main__":
    main()
