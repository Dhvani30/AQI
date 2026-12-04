import unittest
from unittest.mock import patch

import httpx

from services import traffic_service


class FakeResponse:
    def __init__(self, segment=None, error=None):
        self.segment = segment
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return {"flowSegmentData": self.segment} if self.segment else {}


class FakeClient:
    responder = None
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, params):
        self.calls.append(params["point"])
        responder = vars(type(self))["responder"]
        if isinstance(responder, staticmethod):
            responder = responder.__func__
        return responder(params["point"])


class TrafficServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        traffic_service._cache.clear()
        FakeClient.calls = []

    async def test_seven_segments_filter_and_cache(self):
        def respond(_point):
            n = len(FakeClient.calls)
            frc = "FRC4" if n == 1 else "FRC2"
            return FakeResponse({"frc": frc, "currentSpeed": 30, "freeFlowSpeed": 40, "jamFactor": 2, "speedLimit": 50})

        FakeClient.responder = staticmethod(respond)
        with patch.object(traffic_service.httpx, "AsyncClient", FakeClient), patch.dict("os.environ", {"TOMTOM_API_KEY": "test"}):
            result = await traffic_service.get_traffic_data(19.076, 72.878)
            cached = await traffic_service.get_traffic_data(19.0761, 72.8781)
        self.assertEqual(len(FakeClient.calls), 7)
        self.assertEqual(result["segments_used"], 6)
        self.assertEqual(result["label"], "Moderate")
        self.assertEqual(result["confidence"], "high")
        self.assertEqual(cached, result)

    async def test_local_roads_are_used_when_no_main_roads_are_available(self):
        FakeClient.responder = staticmethod(lambda _point: FakeResponse({"frc": "FRC4", "currentSpeed": 10, "freeFlowSpeed": 50}))
        with patch.object(traffic_service.httpx, "AsyncClient", FakeClient), patch.dict("os.environ", {"TOMTOM_API_KEY": "test"}):
            result = await traffic_service.get_traffic_data(28.61, 77.21)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["reason"], "Using local roads because fewer than two major roads were available.")
        self.assertEqual(result["confidence"], "low")
        self.assertEqual(result["label"], "Heavy")

    async def test_invalid_speed_data_uses_estimate(self):
        FakeClient.responder = staticmethod(lambda _point: FakeResponse({"frc": "FRC4", "currentSpeed": None, "freeFlowSpeed": 50}))
        with patch.object(traffic_service.httpx, "AsyncClient", FakeClient), patch.dict("os.environ", {"TOMTOM_API_KEY": "test"}):
            result = await traffic_service.get_traffic_data(28.61, 77.21)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["is_estimate"])
        self.assertEqual(result["segments_used"], 0)

    async def test_tomtom_error_uses_estimate(self):
        FakeClient.responder = staticmethod(lambda _point: FakeResponse(error=httpx.HTTPStatusError("bad", request=None, response=None)))
        with patch.object(traffic_service.httpx, "AsyncClient", FakeClient), patch.dict("os.environ", {"TOMTOM_API_KEY": "test"}):
            result = await traffic_service.get_traffic_data(28.612, 77.213)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["is_estimate"])

    async def test_missing_api_key_uses_estimate(self):
        with patch.dict("os.environ", {}, clear=True):
            result = await traffic_service.get_traffic_data(28.61, 77.21)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["is_estimate"])
        self.assertIn("not configured", result["reason"])

    async def test_empty_road_results_use_estimate(self):
        FakeClient.responder = staticmethod(lambda _point: FakeResponse())
        with patch.object(traffic_service.httpx, "AsyncClient", FakeClient), patch.dict("os.environ", {"TOMTOM_API_KEY": "test"}):
            result = await traffic_service.get_traffic_data(28.61, 77.21)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["is_estimate"])

    async def test_confidence_medium_for_two_or_three_roads(self):
        call_number = 0

        def respond(_point):
            nonlocal call_number
            call_number += 1
            frc = "FRC1" if call_number <= 2 else "FRC4"
            return FakeResponse({"frc": frc, "currentSpeed": 20, "freeFlowSpeed": 40})

        FakeClient.responder = staticmethod(respond)
        with patch.object(traffic_service.httpx, "AsyncClient", FakeClient), patch.dict("os.environ", {"TOMTOM_API_KEY": "test"}):
            result = await traffic_service.get_traffic_data(18.52, 73.86)
        self.assertEqual(result["segments_used"], 2)
        self.assertEqual(result["confidence"], "medium")


if __name__ == "__main__":
    unittest.main()
