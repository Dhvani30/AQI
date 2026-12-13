import asyncio
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from services import traffic_service


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        fixed = datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc)
        return fixed.astimezone(tz) if tz else fixed


class FakeTomTomResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"flowSegmentData": {"currentSpeed": 25, "freeFlowSpeed": 50}}


class TrafficServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        traffic_service._cache.clear()
        traffic_service._inflight.clear()

    async def test_uses_tomtom_live_segments_and_saves_observation(self):
        with (
            patch.object(traffic_service, "TOMTOM_API_KEY", "test-key"),
            patch.object(
                traffic_service.httpx.AsyncClient,
                "get",
                new_callable=AsyncMock,
                return_value=FakeTomTomResponse(),
            ) as get,
            patch.object(traffic_service, "_save_observation") as save,
        ):
            results = await asyncio.gather(
                traffic_service.get_traffic_data(19.2, 72.85),
                traffic_service.get_traffic_data(19.2, 72.85),
            )
            result = results[0]

        self.assertEqual(result["status"], "ok")
        self.assertEqual(results[0], results[1])
        self.assertFalse(result["is_estimate"])
        self.assertEqual(result["source"], "tomtom")
        self.assertEqual(result["segments_used"], 7)
        self.assertEqual(result["label"], "Heavy")
        self.assertEqual(get.await_count, 7)
        save.assert_called_once()

    async def test_falls_back_to_time_estimate_without_key_or_history(self):
        with (
            patch.object(traffic_service, "datetime", FixedDatetime),
            patch.object(traffic_service, "TOMTOM_API_KEY", None),
            patch.dict(os.environ, {"TOMTOM_API_KEY": ""}),
            patch.object(traffic_service, "_historical_estimate", return_value=None),
        ):
            result = await traffic_service.get_traffic_data(19.2, 72.85)

        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["is_estimate"])
        self.assertEqual(result["source"], "time_of_day_fallback")
        self.assertEqual(result["label"], "Moderate")
        self.assertEqual(result["segments_used"], 0)
        self.assertEqual(result["training_samples"], 0)
        self.assertIsNone(result["average_current_speed_kmh"])
        self.assertIsNone(result["reason"])

    async def test_learns_fallback_from_saved_tomtom_observations(self):
        with tempfile.TemporaryDirectory() as temporary:
            with (
                patch.object(traffic_service, "HISTORY_DB_PATH", Path(temporary) / "traffic.sqlite"),
                patch.object(traffic_service, "datetime", FixedDatetime),
                patch.object(traffic_service, "TOMTOM_API_KEY", None),
                patch.dict(os.environ, {"TOMTOM_API_KEY": ""}),
            ):
                traffic_service._save_observation(
                    19.2,
                    72.85,
                    72,
                    FixedDatetime.now(timezone.utc) - timedelta(days=1),
                )
                result = await traffic_service.get_traffic_data(19.2, 72.85)

        self.assertTrue(result["is_estimate"])
        self.assertEqual(result["source"], "historical_tomtom_model")
        self.assertEqual(result["index"], 72)
        self.assertEqual(result["training_samples"], 1)

    async def test_estimate_is_cached_for_rounded_location(self):
        with (
            patch.object(traffic_service, "TOMTOM_API_KEY", None),
            patch.dict(os.environ, {"TOMTOM_API_KEY": ""}),
            patch.object(traffic_service, "_estimate_traffic", wraps=traffic_service._estimate_traffic) as estimate,
        ):
            first = await traffic_service.get_traffic_data(19.2001, 72.8501)
            second = await traffic_service.get_traffic_data(19.2002, 72.8502)

        self.assertEqual(first, second)
        estimate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
