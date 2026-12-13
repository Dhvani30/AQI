"""Integration and edge-case checks for route comparison (network cases are live)."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ML = Path(__file__).resolve().parents[1]
ROOT = ML.parent
if str(ML) not in sys.path:
    sys.path.insert(0, str(ML))

spec = importlib.util.spec_from_file_location("route_compare_under_test", ML / "32_route_compare.py")
route_compare = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = route_compare
spec.loader.exec_module(route_compare)


class RouteComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Seven sequential real route requests: three Mumbai pairs AM/PM and Mumbai–Pune.
        cls.examples = route_compare.run_example_matrix()
        cls.by_case_time = {(x["case"], x.get("depart_at")): x for x in cls.examples}
        route_compare.write_report(cls.examples)

    @classmethod
    def tearDownClass(cls):
        print("\n| Case | Departure UTC | Routes | Provider(s) | AQI coverage | Status |")
        print("|---|---|---:|---|---:|---|")
        for item in cls.examples:
            providers = sorted({r["provider"] for r in item.get("routes", [])})
            coverage = max((r["data_coverage_pct"] for r in item.get("routes", [])), default=0.0)
            print(f"| {item['case']} | {item.get('depart_at','—')} | {len(item.get('routes', []))} | "
                  f"{', '.join(providers) or '—'} | {coverage:.1f}% | {item['status']} |")

    def test_three_mumbai_pairs_at_morning_and_evening(self):
        expected = {"Bandra–Andheri", "Colaba–Powai", "Borivali–Sion"}
        departures = {"2026-11-28T08:30:00+00:00", "2026-11-28T18:30:00+00:00"}
        for name in expected:
            for departure in departures:
                with self.subTest(pair=name, departure=departure):
                    result = self.by_case_time[(name, departure)]
                    self.assertIn(result["status"], {"ok", "no_alternatives", "routing_unavailable", "exposure_unavailable"})
                    if result["status"] == "ok":
                        self.assertTrue(result["routes"])
                        self.assertTrue(result["reason"])
                        for route in result["routes"]:
                            self.assertIn("data_coverage_pct", route)
                            self.assertIn("extra_time_s_vs_fastest", route)
                            self.assertTrue(all("coverage_status" in s for s in route["segments"]))

    def test_mumbai_to_pune_is_clear_and_uncovered_segments_marked(self):
        result = self.by_case_time[("Mumbai–Pune", "2026-11-28T08:30:00+00:00")]
        self.assertIn(result["status"], {"ok", "no_alternatives", "routing_unavailable", "exposure_unavailable"})
        if result["status"] == "ok":
            for route in result["routes"]:
                for segment in route["segments"]:
                    if segment["aqi_estimate"] is None:
                        self.assertEqual(segment["coverage_status"], "no data")

    def test_same_origin_destination(self):
        result = route_compare.compare_routes((19.0, 72.0), (19.0, 72.0), "2026-11-28T08:00:00Z", "2026-11-18T00:30:00Z")
        self.assertEqual(result["status"], "same_origin_destination")
        self.assertTrue(result["reason"])

    def test_invalid_coordinates(self):
        result = route_compare.compare_routes((91, 72), (19, 72), "2026-11-28T08:00:00Z", "2026-11-18T00:30:00Z")
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("latitude", result["reason"])

    def test_no_alternatives_and_provider_down(self):
        with patch.object(route_compare.routing, "get_routes", return_value=[]):
            no_routes = route_compare.compare_routes((19, 72), (19.1, 72.1), "2026-11-28T08:00:00Z", "2026-11-18T00:30:00Z")
        self.assertEqual(no_routes["status"], "no_alternatives")
        with patch.object(route_compare.routing, "get_routes", side_effect=RuntimeError("offline")):
            down = route_compare.compare_routes((19, 72), (19.1, 72.1), "2026-11-28T08:00:00Z", "2026-11-18T00:30:00Z")
        self.assertEqual(down["status"], "routing_unavailable")
        self.assertIn("unavailable", down["reason"])
        self.assertIn("no route was estimated", down["message"])

    def test_unavailable_forecast_uses_observed_fallback(self):
        import forecast_source
        forecast_source._forecast_cache.clear()
        with patch.object(forecast_source, "_forecast_for_station", return_value="Error: model unavailable"):
            values = forecast_source.get_station_aqi("2026-11-10T08:30:00Z", "2026-11-10T09:30:00Z")
        self.assertTrue(values)
        self.assertTrue(all(item["source"] == "observed" for item in values.values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
