import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from services import exposure_store


class ExposureStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "users.db"
        self.db_path_patch = patch.object(exposure_store, "DB_PATH", self.database_path)
        self.db_path_patch.start()
        exposure_store.init_db()

    def tearDown(self):
        self.db_path_patch.stop()
        self.temp_dir.cleanup()

    def record(self, username, source_timestamp, aqi=72):
        return exposure_store.record_exposure(
            username=username,
            latitude=19.07,
            longitude=72.87,
            aqi=aqi,
            source_timestamp=source_timestamp,
            location_label="Test area",
            quality_method="idw_interpolated",
            confidence="medium",
        )

    def test_records_are_private_and_duplicate_source_readings_are_updated(self):
        first = self.record("alice", "2026-12-01T10:00:00Z", aqi=72)
        updated = self.record("alice", "2026-12-01T10:00:00Z", aqi=81)
        self.record("bob", "2026-12-01T10:00:00Z", aqi=40)

        history = exposure_store.list_exposures("alice", personal_threshold=80)

        self.assertEqual(first["id"], updated["id"])
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["records"][0]["aqi"], 81)
        self.assertEqual(history["summary"]["average_aqi"], 81)
        self.assertEqual(history["summary"]["above_threshold_count"], 1)
        self.assertEqual(history["daily"][0]["samples"], 1)
        self.assertEqual(exposure_store.list_exposures("bob")["total"], 1)

    def test_history_range_pagination_and_delete_are_user_scoped(self):
        old = self.record("alice", "2026-09-01T10:00:00Z")
        self.record("alice", "2026-12-01T10:00:00Z")
        self.record("alice", "2026-12-01T11:00:00Z", aqi=95)
        self.record("bob", "2026-12-01T10:00:00Z")
        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "UPDATE exposure_history SET recorded_at = ? WHERE id = ?",
                    ("2026-09-01T10:00:00+00:00", old["id"]),
                )

        recent = exposure_store.list_exposures("alice", days=30, limit=1, personal_threshold=70)
        next_page = exposure_store.list_exposures("alice", days=30, limit=1, offset=1)
        self.assertEqual(recent["total"], 2)
        self.assertTrue(recent["has_more"])
        self.assertFalse(next_page["has_more"])
        self.assertEqual(len(recent["records"]), 1)
        self.assertEqual(recent["summary"]["average_aqi"], 83.5)
        self.assertEqual(recent["summary"]["above_threshold_count"], 2)

        deleted = exposure_store.delete_exposures("alice")
        self.assertEqual(deleted, 3)
        self.assertEqual(exposure_store.list_exposures("alice")["total"], 0)
        self.assertEqual(exposure_store.list_exposures("bob")["total"], 1)


if __name__ == "__main__":
    unittest.main()
