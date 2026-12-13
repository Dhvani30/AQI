import unittest
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

from services import profile_store
from services.profile_store import compute_threshold


class ProfileThresholdTests(unittest.TestCase):
    def test_selected_sensitivity_overrides_custom_threshold(self):
        self.assertEqual(
            compute_threshold({
                "is_asthmatic": False,
                "is_elderly": True,
                "has_children": False,
                "custom_threshold": 150,
            }),
            75,
        )

    def test_most_sensitive_selected_group_wins(self):
        self.assertEqual(
            compute_threshold({
                "is_asthmatic": True,
                "is_elderly": True,
                "has_children": False,
                "custom_threshold": 125,
            }),
            50,
        )

    def test_custom_threshold_is_used_when_no_sensitivity_is_selected(self):
        self.assertEqual(
            compute_threshold({
                "is_asthmatic": False,
                "is_elderly": False,
                "has_children": False,
                "custom_threshold": 125,
            }),
            125,
        )

    def test_account_username_update_preserves_exposure_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "users.db"
            with patch.object(profile_store, "DB_PATH", database):
                profile_store.init_db()
                profile_store.create_user("old_name", "old@example.com", "hash")
                connection = sqlite3.connect(database)
                try:
                    connection.execute(
                        "CREATE TABLE exposure_history (username TEXT NOT NULL)"
                    )
                    connection.execute(
                        "INSERT INTO exposure_history (username) VALUES (?)",
                        ("old_name",),
                    )
                    connection.commit()
                finally:
                    connection.close()

                self.assertTrue(
                    profile_store.update_account(
                        "old_name",
                        "new_name",
                        "new@example.com",
                    )
                )
                user = profile_store.get_user("new_name")
                connection = sqlite3.connect(database)
                try:
                    history_user = connection.execute(
                        "SELECT username FROM exposure_history"
                    ).fetchone()[0]
                finally:
                    connection.close()

        self.assertEqual(user["email"], "new@example.com")
        self.assertEqual(history_user, "new_name")


if __name__ == "__main__":
    unittest.main()
