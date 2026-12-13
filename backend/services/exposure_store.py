import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from services.storage_paths import USER_DB_PATH

DB_PATH = USER_DB_PATH


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with closing(_connect()) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS exposure_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    aqi REAL NOT NULL CHECK (aqi >= 0 AND aqi <= 500),
                    source_timestamp TEXT NOT NULL,
                    location_label TEXT,
                    quality_method TEXT,
                    confidence TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(username, latitude, longitude, source_timestamp)
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_exposure_history_user_time
                ON exposure_history(username, recorded_at DESC, id DESC)
                """
            )


def record_exposure(
    username: str,
    latitude: float,
    longitude: float,
    aqi: float,
    source_timestamp: str,
    location_label: str | None,
    quality_method: str | None,
    confidence: str | None,
) -> dict:
    recorded_at = datetime.now(timezone.utc).isoformat()
    with closing(_connect()) as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO exposure_history (
                    username, latitude, longitude, aqi, source_timestamp,
                    location_label, quality_method, confidence, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(username, latitude, longitude, source_timestamp)
                DO UPDATE SET
                    aqi = excluded.aqi,
                    location_label = excluded.location_label,
                    quality_method = excluded.quality_method,
                    confidence = excluded.confidence
                """,
                (
                    username,
                    latitude,
                    longitude,
                    aqi,
                    source_timestamp,
                    location_label,
                    quality_method,
                    confidence,
                    recorded_at,
                ),
            )
            row = connection.execute(
                """
                SELECT id, recorded_at, source_timestamp, latitude, longitude,
                       location_label, aqi, quality_method, confidence
                FROM exposure_history
                WHERE username = ? AND latitude = ? AND longitude = ?
                    AND source_timestamp = ?
                """,
                (username, latitude, longitude, source_timestamp),
            ).fetchone()
            if row is None:
                raise RuntimeError("The saved exposure record could not be retrieved")
    return dict(row)


def list_exposures(
    username: str,
    days: int = 30,
    limit: int = 100,
    offset: int = 0,
    personal_threshold: int | None = None,
) -> dict:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with closing(_connect()) as connection:
        aggregate = connection.execute(
            """
            SELECT COUNT(*) AS count, AVG(aqi) AS average_aqi, MAX(aqi) AS peak_aqi,
                   COALESCE(SUM(CASE WHEN ? IS NOT NULL AND aqi > ? THEN 1 ELSE 0 END), 0)
                       AS above_threshold_count
            FROM exposure_history
            WHERE username = ? AND recorded_at >= ?
            """,
            (personal_threshold, personal_threshold, username, since),
        ).fetchone()
        rows = connection.execute(
            """
            SELECT id, recorded_at, source_timestamp, latitude, longitude,
                   location_label, aqi, quality_method, confidence
            FROM exposure_history
            WHERE username = ? AND recorded_at >= ?
            ORDER BY recorded_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (username, since, limit, offset),
        ).fetchall()
        daily = connection.execute(
            """
            SELECT substr(recorded_at, 1, 10) AS date,
                   AVG(aqi) AS average_aqi, MAX(aqi) AS peak_aqi,
                   COUNT(*) AS samples
            FROM exposure_history
            WHERE username = ? AND recorded_at >= ?
            GROUP BY substr(recorded_at, 1, 10)
            ORDER BY date DESC
            """,
            (username, since),
        ).fetchall()
    records = [dict(row) for row in rows]
    summary = dict(aggregate)
    return {
        "records": records,
        "total": summary["count"],
        "summary": {
            "average_aqi": summary["average_aqi"],
            "peak_aqi": summary["peak_aqi"],
            "above_threshold_count": (
                summary["above_threshold_count"]
                if personal_threshold is not None
                else None
            ),
        },
        "daily": [dict(row) for row in daily],
        "days": days,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(records) < summary["count"],
    }


def delete_exposures(username: str) -> int:
    with closing(_connect()) as connection:
        with connection:
            cursor = connection.execute(
                "DELETE FROM exposure_history WHERE username = ?",
                (username,),
            )
            return cursor.rowcount


init_db()
