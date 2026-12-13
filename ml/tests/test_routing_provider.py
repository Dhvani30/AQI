import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ML = Path(__file__).resolve().parents[1]
if str(ML) not in sys.path:
    sys.path.insert(0, str(ML))

spec = importlib.util.spec_from_file_location("routing_under_test", ML / "30_routing.py")
routing = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = routing
spec.loader.exec_module(routing)


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "routes": [{
                "summary": {"lengthInMeters": 1000, "travelTimeInSeconds": 600},
                "legs": [{
                    "points": [
                        {"latitude": 19.1, "longitude": 72.8},
                        {"latitude": 19.2, "longitude": 72.9},
                    ],
                }],
            }],
        }


class FakeOsrmResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "code": "Ok",
            "routes": [{
                "distance": 1000,
                "duration": 600,
                "geometry": {
                    "coordinates": [
                        [72.8, 19.1],
                        [72.9, 19.2],
                    ],
                },
                "legs": [{
                    "annotation": {"duration": [600]},
                }],
            }],
        }


class RoutingProviderTests(unittest.TestCase):
    def test_routes_use_tomtom_traffic_provider(self):
        with (
            patch.dict(os.environ, {"TOMTOM_API_KEY": "test-key"}),
            patch.object(routing.httpx, "get", return_value=FakeResponse()) as get,
        ):
            routes = routing.get_routes((19.1, 72.8), (19.2, 72.9), "now")

        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0]["provider"], "tomtom")
        self.assertTrue(routes[0]["traffic_aware"])
        self.assertTrue(get.call_args.args[0].startswith(routing.TOMTOM_ENDPOINT))
        self.assertEqual(get.call_args.kwargs["params"]["traffic"], "true")
        self.assertEqual(get.call_args.kwargs["params"]["key"], "test-key")

    def test_missing_tomtom_key_falls_back_to_osrm(self):
        with (
            patch.dict(os.environ, {"TOMTOM_API_KEY": ""}),
            patch.object(routing.httpx, "get", return_value=FakeOsrmResponse()) as get,
        ):
            routes = routing.get_routes((19.1, 72.8), (19.2, 72.9), "now")

        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0]["provider"], "osrm")
        self.assertFalse(routes[0]["traffic_aware"])
        self.assertEqual(routes[0]["total_distance_m"], 1000)
        self.assertTrue(get.call_args.args[0].startswith(f"{routing.OSRM_ENDPOINT}/driving/"))

    def test_tomtom_failure_falls_back_to_osrm(self):
        with (
            patch.dict(os.environ, {"TOMTOM_API_KEY": "test-key"}),
            patch.object(
                routing.httpx,
                "get",
                side_effect=[routing.httpx.ConnectError("TomTom unavailable"), FakeOsrmResponse()],
            ) as get,
        ):
            routes = routing.get_routes((19.1, 72.8), (19.2, 72.9), "now")

        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0]["provider"], "osrm")
        self.assertEqual(get.call_count, 2)

    def test_both_routing_providers_unavailable_raises_safe_error(self):
        api_key = "private-test-key"
        with (
            patch.dict(os.environ, {"TOMTOM_API_KEY": api_key}),
            patch.object(
                routing.httpx,
                "get",
                side_effect=[
                    routing.httpx.ConnectError("TomTom unavailable"),
                    routing.httpx.ConnectError("OSRM unavailable"),
                ],
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "TomTom and OSRM") as error:
                routing.get_routes((19.1, 72.8), (19.2, 72.9), "now")
        self.assertNotIn(api_key, str(error.exception))

    def test_walking_mode_maps_to_tomtom_pedestrian_mode(self):
        with (
            patch.dict(os.environ, {"TOMTOM_API_KEY": "test-key"}),
            patch.object(routing.httpx, "get", return_value=FakeResponse()) as get,
        ):
            routing.get_routes(
                (19.1, 72.8),
                (19.2, 72.9),
                "now",
                travel_mode="walking",
            )

        self.assertEqual(get.call_args.kwargs["params"]["travelMode"], "pedestrian")


if __name__ == "__main__":
    unittest.main()
