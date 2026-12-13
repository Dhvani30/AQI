"""Persistent hourly station readings and shared OpenAQ request pacing."""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from services.storage_paths import LIVE_CACHE_DIR, PROJECT_DIR

ROOT = PROJECT_DIR
DB_PATH = LIVE_CACHE_DIR / "hourly.sqlite"
_INIT_LOCK = threading.Lock()
_INITIALIZED = False


class RateLimitReached(RuntimeError):
    """Raised when a caller cannot wait for the shared API request budget."""


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=10000")
    return connection


@contextmanager
def _db():
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    with _INIT_LOCK:
        if _INITIALIZED:
            return
        with _db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
            """
            CREATE TABLE IF NOT EXISTS hourly (
                station_id INTEGER NOT NULL,
                hour_utc TEXT NOT NULL,
                pm25 REAL,
                temperature REAL,
                humidity REAL,
                aqi_pm25 REAL,
                fetched_at TEXT NOT NULL,
                UNIQUE(station_id, hour_utc)
            );
            CREATE INDEX IF NOT EXISTS hourly_station_hour ON hourly(station_id, hour_utc);
            CREATE TABLE IF NOT EXISTS refresh_meta (
                station_id INTEGER PRIMARY KEY,
                started_at TEXT,
                finished_at TEXT,
                status TEXT NOT NULL,
                reason TEXT,
                newest_hour TEXT,
                complete_hours_24 INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS cache_meta (
                name TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS recent_places (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                searched_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS recent_places_time ON recent_places(searched_at DESC);
            CREATE TABLE IF NOT EXISTS api_requests (
                requested_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS api_requests_time ON api_requests(requested_at);
            """
            )
        _INITIALIZED = True


def _utc_hour(value) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    else:
        timestamp = timestamp.tz_convert("UTC")
    return timestamp.floor("h")


def _iso(value) -> str:
    return _utc_hour(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def upsert_hours(station_id: int, records: list[dict], fetched_at: datetime | None = None) -> int:
    initialize()
    fetched = (fetched_at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    values = []
    for record in records:
        values.append((
            int(station_id), _iso(record["hour_utc"]),
            _number(record.get("pm25")), _number(record.get("temperature")),
            _number(record.get("humidity")), _number(record.get("aqi_pm25")), fetched,
        ))
    if not values:
        return 0
    with _db() as db:
        db.executemany(
            """INSERT INTO hourly(station_id,hour_utc,pm25,temperature,humidity,aqi_pm25,fetched_at)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(station_id,hour_utc) DO UPDATE SET
                 pm25=excluded.pm25, temperature=excluded.temperature,
                 humidity=excluded.humidity, aqi_pm25=excluded.aqi_pm25,
                 fetched_at=excluded.fetched_at""",
            values,
        )
    return len(values)


def _number(value):
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if pd.notna(number) else None


def begin_refresh(station_id: int) -> str:
    initialize()
    started = datetime.now(timezone.utc).isoformat()
    with _db() as db:
        db.execute(
            """INSERT INTO refresh_meta(station_id,started_at,status) VALUES(?,?,'running')
               ON CONFLICT(station_id) DO UPDATE SET started_at=excluded.started_at,
                 status='running', reason=NULL""",
            (int(station_id), started),
        )
    return started


def finish_refresh(station_id: int, status: str, reason: str | None = None,
                   newest_hour: str | None = None, complete_hours_24: int = 0) -> None:
    initialize()
    finished = datetime.now(timezone.utc).isoformat()
    with _db() as db:
        db.execute(
            """INSERT INTO refresh_meta(station_id,finished_at,status,reason,newest_hour,complete_hours_24)
               VALUES(?,?,?,?,?,?) ON CONFLICT(station_id) DO UPDATE SET
                 finished_at=excluded.finished_at,status=excluded.status,reason=excluded.reason,
                 newest_hour=excluded.newest_hour,complete_hours_24=excluded.complete_hours_24""",
            (int(station_id), finished, status, reason, newest_hour, int(complete_hours_24)),
        )
        db.execute("INSERT INTO cache_meta(name,value) VALUES('last_refresh',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value", (finished,))


def get_refresh_meta(station_id: int) -> dict | None:
    initialize()
    with _db() as db:
        row = db.execute("SELECT * FROM refresh_meta WHERE station_id=?", (int(station_id),)).fetchone()
    return dict(row) if row else None


def get_station_window(station_id: int, as_of=None) -> dict:
    initialize()
    end = _utc_hour(as_of or datetime.now(timezone.utc))
    start = end - pd.Timedelta(hours=23)
    grid = pd.date_range(start=start, end=end, freq="h", tz="UTC")
    with _db() as db:
        rows = db.execute(
            "SELECT hour_utc,pm25,temperature,humidity,aqi_pm25,fetched_at FROM hourly "
            "WHERE station_id=? AND hour_utc>=? AND hour_utc<=? ORDER BY hour_utc",
            (int(station_id), _iso(start), _iso(end)),
        ).fetchall()
    frame = pd.DataFrame([dict(row) for row in rows], columns=["hour_utc", "pm25", "temperature", "humidity", "aqi_pm25", "fetched_at"])
    if frame.empty:
        frame = pd.DataFrame({"hour_utc": pd.Series(dtype="datetime64[ns, UTC]"), "pm25": [], "temperature": [], "humidity": [], "aqi_pm25": [], "fetched_at": []})
    else:
        frame["hour_utc"] = pd.to_datetime(frame["hour_utc"], utc=True, errors="coerce")
        for column in ("pm25", "temperature", "humidity", "aqi_pm25"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame.drop_duplicates("hour_utc", keep="last").set_index("hour_utc").reindex(grid).rename_axis("hour_utc").reset_index()
    complete_pm25 = frame["pm25"].notna() & frame["aqi_pm25"].notna()
    newest = frame.loc[complete_pm25, "hour_utc"].max() if complete_pm25.any() else pd.NaT
    complete_count = int(complete_pm25.sum())
    return {
        "station_id": int(station_id), "frame": frame, "newest_hour": None if pd.isna(newest) else newest,
        "complete_hours_24": complete_count, "is_complete": len(frame) == 24 and complete_count == 24,
    }


def get_latest_complete_window(station_id: int, as_of=None, lookback_hours: int = 72) -> dict:
    """Find the newest forecastable 24-hour PM2.5 window in the lookback period.

    At least 18 hours must be observed, both endpoints must be real readings, and
    any interior gaps must be short enough for the forecast service to interpolate.
    """
    initialize()
    now_hour = _utc_hour(as_of or datetime.now(timezone.utc))
    earliest_end = now_hour - pd.Timedelta(hours=int(lookback_hours))
    query_start = earliest_end - pd.Timedelta(hours=23)
    with _db() as db:
        rows = db.execute(
            "SELECT hour_utc,pm25,temperature,humidity,aqi_pm25,fetched_at FROM hourly "
            "WHERE station_id=? AND hour_utc>=? AND hour_utc<=? ORDER BY hour_utc",
            (int(station_id), _iso(query_start), _iso(now_hour)),
        ).fetchall()
    frame = pd.DataFrame([dict(row) for row in rows], columns=[
        "hour_utc", "pm25", "temperature", "humidity", "aqi_pm25", "fetched_at"
    ])
    if frame.empty:
        return {"station_id": int(station_id), "frame": frame, "data_as_of": None,
                "newest_hour": None, "complete_hours_24": 0, "is_complete": False}
    frame["hour_utc"] = pd.to_datetime(frame["hour_utc"], utc=True, errors="coerce")
    for column in ("pm25", "temperature", "humidity", "aqi_pm25"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["hour_utc"]).drop_duplicates("hour_utc", keep="last").sort_values("hour_utc")
    usable = frame.loc[frame["pm25"].notna() & frame["aqi_pm25"].notna()]
    newest = usable["hour_utc"].max() if not usable.empty else pd.NaT
    full_hours = pd.date_range(start=query_start, end=now_hour, freq="h", tz="UTC")
    hourly = frame.set_index("hour_utc").reindex(full_hours)
    hourly.index.name = "hour_utc"
    for end_index in range(len(hourly) - 1, 22, -1):
        end = hourly.index[end_index]
        if end < earliest_end:
            continue
        block = hourly.iloc[end_index - 23:end_index + 1]
        observed = block["pm25"].notna() & block["aqi_pm25"].notna()
        observed_count = int(observed.sum())
        if observed_count < 18 or not observed.iloc[0] or not observed.iloc[-1]:
            continue
        interpolated = block[["pm25", "aqi_pm25"]].interpolate(
            method="time", limit=6, limit_area="inside"
        )
        if interpolated.isna().any().any():
            continue
        return {"station_id": int(station_id), "frame": block.reset_index().copy(),
                "data_as_of": end,
                "newest_hour": None if pd.isna(newest) else newest,
                "complete_hours_24": observed_count, "is_complete": observed_count == 24,
                "usable_for_forecast": True, "interpolated_hours": 24 - observed_count}
    return {"station_id": int(station_id), "frame": frame, "data_as_of": None,
            "newest_hour": None if pd.isna(newest) else newest,
            "complete_hours_24": int(len(usable)), "is_complete": False,
            "usable_for_forecast": False, "interpolated_hours": 0}


def cache_is_stale(station_id: int, max_age_seconds: float = 1800) -> bool:
    meta = get_refresh_meta(station_id)
    if not meta or meta.get("status") != "ok" or not meta.get("finished_at"):
        return True
    try:
        completed = datetime.fromisoformat(meta["finished_at"])
        if completed.tzinfo is None:
            completed = completed.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - completed.astimezone(timezone.utc)).total_seconds() > max_age_seconds
    except (TypeError, ValueError):
        return True


def record_recent_place(name: str, latitude: float, longitude: float) -> None:
    """Record a searched place so the refresh job can include its nearby stations."""
    initialize()
    now = datetime.now(timezone.utc).isoformat()
    with _db() as db:
        db.execute("INSERT INTO recent_places(name,latitude,longitude,searched_at) VALUES(?,?,?,?)",
                   (str(name)[:160], float(latitude), float(longitude), now))
        db.execute("DELETE FROM recent_places WHERE searched_at < ?", ((datetime.now(timezone.utc) - pd.Timedelta(days=30)).isoformat(),))


def get_recent_places(limit: int = 30) -> list[dict]:
    initialize()
    with _db() as db:
        rows = db.execute("SELECT name,latitude,longitude,searched_at FROM recent_places ORDER BY searched_at DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(row) for row in rows]


def reserve_api_request(max_wait_seconds: float | None = None) -> None:
    """Reserve a global OpenAQ request slot: <=48/min paced, <=1500/hour."""
    initialize()
    deadline = None if max_wait_seconds is None else time.monotonic() + max(0.0, max_wait_seconds)
    while True:
        now = time.time()
        wait_for = 0.0
        with _db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM api_requests WHERE requested_at < ?", (now - 3600,))
            rows = db.execute("SELECT requested_at FROM api_requests ORDER BY requested_at").fetchall()
            times = [float(row[0]) for row in rows]
            if len(times) >= 1500:
                db.rollback()
                raise RateLimitReached("hourly OpenAQ request cap reached")
            recent = [value for value in times if value > now - 60]
            # Leave headroom below 50/min, and serialize concurrent callers.
            if len(recent) >= 48:
                wait_for = max(wait_for, recent[-48] + 60.0 - now)
            if times:
                wait_for = max(wait_for, times[-1] + 1.25 - now)
            if wait_for <= 0:
                db.execute("INSERT INTO api_requests(requested_at) VALUES(?)", (now,))
                db.commit()
                return
            db.rollback()
        if deadline is not None and time.monotonic() + wait_for > deadline:
            raise RateLimitReached("OpenAQ request pacing exceeds the on-demand refresh budget")
        time.sleep(max(0.01, wait_for))


def cache_status() -> dict:
    initialize()
    now = pd.Timestamp.now(tz="UTC")
    with _db() as db:
        station_rows = db.execute("SELECT DISTINCT station_id FROM hourly ORDER BY station_id").fetchall()
        last = db.execute("SELECT value FROM cache_meta WHERE name='last_refresh'").fetchone()
    fresh = 0
    for row in station_rows:
        station_id = int(row[0])
        window = get_station_window(station_id, now)
        newest = window["newest_hour"]
        if window["is_complete"] and newest is not None and now.floor("h") - newest <= pd.Timedelta(hours=3) and not cache_is_stale(station_id):
            fresh += 1
    return {"stations_in_store": len(station_rows), "stations_with_fresh_24h_windows": fresh,
            "last_refresh_time": last[0] if last else None}


initialize()
