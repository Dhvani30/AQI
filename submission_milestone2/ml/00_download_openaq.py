"""Download hourly OpenAQ station data; inputs are API credentials and request settings, outputs are raw/hourly CSVs plus progress and failure JSON in data/raw/."""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import csv
import json
import os
import sys
import time

import httpx
import pandas as pd
from dotenv import load_dotenv


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
RAW_PATH = RAW_DIR / "openaq_raw.csv"
PROGRESS_PATH = RAW_DIR / "openaq_progress.json"
FAILED_PATH = RAW_DIR / "openaq_failed.json"
HOURLY_PATH = RAW_DIR / "openaq_hourly.csv"
load_dotenv(ROOT / "backend" / ".env")
BASE_URL = "https://api.openaq.org/v3"
API_KEY = ""
HEADERS = {}
CENTER = (19.07, 72.87)
PARAMETERS = {"pm25", "pm10", "no2", "o3", "co", "temperature", "relativehumidity", "wind_speed"}
START_DATE = date(2026, 5, 20)
END_DATE = date(2026, 11, 20)  # Exclusive end: exactly the requested UTC window.
WINDOW_DAYS = 14
RAW_COLUMNS = [
    "location_id", "location_name", "latitude", "longitude", "sensor_id",
    "parameter", "units", "timestamp_utc", "value",
]
HOURLY_COLUMNS = [
    "timestamp", "station_id", "station_name", "latitude", "longitude",
    "pm25", "pm10", "no2", "o3", "co", "temperature", "humidity", "wind_speed",
]
RETRY_STATUSES = {408, 429, 500, 502, 503, 504}
BACKOFF_SECONDS = (2, 4, 8, 16, 32)
# Free API-key allowance is 60/min and 2,000/hour, so stay below both.
MIN_REQUEST_INTERVAL = 1.85
LAST_REQUEST_TIME = 0.0


def window_ranges():
    current = START_DATE
    while current < END_DATE:
        next_date = min(current + timedelta(days=WINDOW_DAYS), END_DATE)
        yield current.isoformat(), next_date.isoformat()
        current = next_date


WINDOWS = list(window_ranges())


def redact(message: str) -> str:
    return message.replace(API_KEY, "[REDACTED]") if API_KEY else message


def atomic_json(path: Path, payload) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for attempt, delay in enumerate((0.25, 0.5, 1, 2, 4), start=1):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(delay)


def read_json(path: Path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def initialize_raw_csv() -> None:
    """Create the append-only raw CSV/header without touching existing rows."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if not RAW_PATH.exists() or RAW_PATH.stat().st_size == 0:
        with RAW_PATH.open("a", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow(RAW_COLUMNS)
            file.flush()
            os.fsync(file.fileno())
        return

    # Keep any existing data intact; reject an incompatible schema explicitly.
    with RAW_PATH.open("r", newline="", encoding="utf-8-sig") as file:
        existing_header = next(csv.reader(file), [])
    if existing_header != RAW_COLUMNS:
        raise ValueError(f"{RAW_PATH} already exists with a different header; it was left unchanged.")


def request_json(client: httpx.Client, path: str, params: dict | None = None) -> dict:
    global LAST_REQUEST_TIME
    url = f"{BASE_URL}{path}"
    for attempt in range(len(BACKOFF_SECONDS) + 1):
        delay = MIN_REQUEST_INTERVAL - (time.monotonic() - LAST_REQUEST_TIME)
        if delay > 0:
            time.sleep(delay)
        response = client.get(url, params=params)
        LAST_REQUEST_TIME = time.monotonic()
        if response.status_code in RETRY_STATUSES:
            if attempt < len(BACKOFF_SECONDS):
                time.sleep(BACKOFF_SECONDS[attempt])
                continue
            detail = redact(response.text[:500])
            raise RuntimeError(f"HTTP {response.status_code} for {path} after 5 retries: {detail}")
        if response.is_error:
            detail = redact(response.text[:500])
            raise RuntimeError(f"HTTP {response.status_code} for {path}: {detail}")
        return response.json()
    raise RuntimeError(f"Request failed after 5 retries for {path}.")


def paged_results(client: httpx.Client, path: str, params: dict):
    page = 1
    while True:
        payload = request_json(client, path, {**params, "limit": 1000, "page": page})
        results = payload.get("results", [])
        yield from results
        if len(results) < 1000:
            break
        page += 1


def coordinates(location: dict):
    values = location.get("coordinates") or {}
    return values.get("latitude"), values.get("longitude")


def location_sensors(client: httpx.Client, location: dict):
    sensors = location.get("sensors") or []
    if sensors:
        return sensors
    payload = request_json(client, f"/locations/{location['id']}")
    results = payload.get("results") or []
    return results[0].get("sensors", []) if results else []


def fetch_window(client: httpx.Client, location: dict, sensor: dict, start: str, end: str):
    parameter = (sensor.get("parameter") or {}).get("name", "").lower()
    sensor_id = int(sensor["id"])
    path = f"/sensors/{sensor_id}/hours"
    # The v3 /hours endpoint accepts ISO datetime bounds (date_from/date_to
    # are for day/year aggregations); use UTC midnight bounds for each window.
    params = {
        "datetime_from": f"{start}T00:00:00Z",
        "datetime_to": f"{end}T00:00:00Z",
    }
    records = []
    for item in paged_results(client, path, params):
        period = item.get("period") or {}
        end_datetime = period.get("datetimeTo") or {}
        start_datetime = period.get("datetimeFrom") or {}
        timestamp = end_datetime.get("utc") or start_datetime.get("utc")
        if not timestamp:
            continue
        records.append({
            "location_id": int(location["id"]),
            "location_name": location.get("name") or f"Location {location['id']}",
            "latitude": coordinates(location)[0],
            "longitude": coordinates(location)[1],
            "sensor_id": sensor_id,
            "parameter": parameter,
            "units": (item.get("parameter") or {}).get("units") or (sensor.get("parameter") or {}).get("units"),
            "timestamp_utc": pd.Timestamp(timestamp).tz_convert("UTC").isoformat(),
            "value": item.get("value"),
        })
    return records


def pair_key(sensor_id: int, start: str, end: str) -> str:
    return f"{int(sensor_id)}|{start}|{end}"


def record_failure(failures: list, detail: dict) -> None:
    detail["error"] = redact(str(detail.get("error", "")))
    failures[:] = [
        item for item in failures
        if not all(item.get(key) == detail.get(key) for key in ("sensor_id", "date_from", "date_to", "phase"))
    ]
    failures.append(detail)
    atomic_json(FAILED_PATH, failures)


def clear_failure(failures: list, sensor_id: int, start: str, end: str) -> None:
    failures[:] = [
        item for item in failures
        if not (item.get("sensor_id") == int(sensor_id)
                and item.get("date_from") == start
                and item.get("date_to") == end
                and item.get("phase") != "selection")
    ]
    atomic_json(FAILED_PATH, failures)


def clear_selection_failure(failures: list, sensor_id: int, start: str, end: str) -> None:
    failures[:] = [
        item for item in failures
        if not (item.get("phase") == "selection"
                and item.get("sensor_id") == int(sensor_id)
                and item.get("date_from") == start
                and item.get("date_to") == end)
    ]
    atomic_json(FAILED_PATH, failures)


def load_raw_keys() -> set[tuple[int, int, str]]:
    if not RAW_PATH.exists() or RAW_PATH.stat().st_size == 0:
        return set()
    keys = set()
    with RAW_PATH.open("r", newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            try:
                if any(row.get(column) is None for column in RAW_COLUMNS):
                    continue
                keys.add((
                    int(row["location_id"]),
                    int(row["sensor_id"]),
                    pd.Timestamp(row["timestamp_utc"]).tz_convert("UTC").isoformat(),
                ))
            except (KeyError, TypeError, ValueError):
                continue
    return keys


def append_pair_records(records: list[dict], raw_keys: set[tuple[int, int, str]]) -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    write_rows = []
    for record in records:
        key = (int(record["location_id"]), int(record["sensor_id"]), record["timestamp_utc"])
        if key not in raw_keys:
            write_rows.append(record)
    needs_header = not RAW_PATH.exists() or RAW_PATH.stat().st_size == 0
    with RAW_PATH.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=RAW_COLUMNS, extrasaction="ignore")
        if needs_header:
            writer.writeheader()
        writer.writerows(write_rows)
        file.flush()
        os.fsync(file.fileno())
    for record in write_rows:
        raw_keys.add((
            int(record["location_id"]), int(record["sensor_id"]), record["timestamp_utc"],
        ))
    return len(write_rows)


def complete_pair(progress: dict, sensor_id: int, start: str, end: str) -> None:
    done = {pair_key(p["sensor_id"], p["date_from"], p["date_to"]) for p in progress["completed_pairs"]}
    key = pair_key(sensor_id, start, end)
    if key not in done:
        progress["completed_pairs"].append({"sensor_id": int(sensor_id), "date_from": start, "date_to": end})
    atomic_json(PROGRESS_PATH, progress)


def station_key(name: str, latitude, longitude):
    normalized_name = " ".join(str(name).casefold().split())
    lat = None if pd.isna(latitude) else round(float(latitude), 5)
    lon = None if pd.isna(longitude) else round(float(longitude), 5)
    return normalized_name, lat, lon


def build_hourly() -> pd.DataFrame:
    if RAW_PATH.exists() and RAW_PATH.stat().st_size:
        raw = pd.read_csv(RAW_PATH)
    else:
        raw = pd.DataFrame(columns=RAW_COLUMNS)
    if raw.empty:
        hourly = pd.DataFrame(columns=HOURLY_COLUMNS)
        hourly.to_csv(HOURLY_PATH, index=False)
        return hourly

    raw["timestamp_utc"] = pd.to_datetime(raw["timestamp_utc"], utc=True, errors="coerce")
    raw["value"] = pd.to_numeric(raw["value"], errors="coerce")
    raw = raw.loc[raw["timestamp_utc"].notna()].copy()
    raw["station_key"] = raw.apply(
        lambda row: station_key(row["location_name"], row["latitude"], row["longitude"]), axis=1,
    )
    station_ids = raw.groupby("station_key")["location_id"].min().astype(int).to_dict()
    raw["station_id"] = raw["station_key"].map(station_ids)

    name_map = raw.groupby("station_id")["location_name"].agg(lambda values: sorted(set(values))[0])
    latitude_map = raw.groupby("station_id")["latitude"].first()
    longitude_map = raw.groupby("station_id")["longitude"].first()
    raw["parameter"] = raw["parameter"].replace({"relativehumidity": "humidity"})
    wide = raw.pivot_table(
        index=["timestamp_utc", "station_id"],
        columns="parameter",
        values="value",
        aggfunc="mean",
        dropna=True,
    ).reset_index()
    wide.columns.name = None
    wide = wide.rename(columns={"timestamp_utc": "timestamp"})
    wide["station_name"] = wide["station_id"].map(name_map)
    wide["latitude"] = wide["station_id"].map(latitude_map)
    wide["longitude"] = wide["station_id"].map(longitude_map)
    for column in HOURLY_COLUMNS:
        if column not in wide.columns:
            wide[column] = pd.NA
    hourly = wide[HOURLY_COLUMNS].sort_values(["station_id", "timestamp"]).reset_index(drop=True)
    hourly.to_csv(HOURLY_PATH, index=False)
    return hourly


def main() -> None:
    global API_KEY, HEADERS
    # Ensure the raw file exists durably before the first network request.
    initialize_raw_csv()
    API_KEY = os.getenv("OPENAQ_API_KEY", "")
    if not API_KEY:
        raise RuntimeError("OPENAQ_API_KEY is missing or empty in backend/.env.")
    HEADERS = {"X-API-Key": API_KEY}
    progress = read_json(PROGRESS_PATH, {
        "start_date": START_DATE.isoformat(),
        "end_date": END_DATE.isoformat(),
        "completed_pairs": [],
        "chosen_sensors": [],
    })
    progress.setdefault("completed_pairs", [])
    progress.setdefault("chosen_sensors", [])
    failures = read_json(FAILED_PATH, [])
    raw_keys = load_raw_keys()

    print(f"OpenAQ window: {START_DATE}..{END_DATE} UTC; {len(WINDOWS)} windows of at most 14 days.")
    print(f"Already completed sensor-window pairs: {len(progress['completed_pairs'])}.")
    with httpx.Client(headers=HEADERS, timeout=60.0) as client:
        locations = list(paged_results(client, "/locations", {
            "coordinates": f"{CENTER[0]},{CENTER[1]}", "radius": 25000,
        }))
        if not locations:
            raise RuntimeError("OpenAQ returned no locations within 25 km.")

        groups = {}
        location_by_id = {}
        for location in locations:
            location_id = int(location["id"])
            location_by_id[location_id] = location
            try:
                sensors = location_sensors(client, location)
            except Exception as exc:
                record_failure(failures, {
                    "phase": "sensor_inventory", "location_id": location_id,
                    "date_from": None, "date_to": None, "error": f"{type(exc).__name__}: {exc}",
                })
                continue
            for sensor in sensors:
                parameter = (sensor.get("parameter") or {}).get("name", "").lower()
                if parameter not in PARAMETERS or not sensor.get("id"):
                    continue
                sensor_row = {"location_id": location_id, "parameter": parameter, "sensor": sensor}
                groups.setdefault((location_id, parameter), []).append(sensor_row)

        chosen = {
            (int(item["location_id"]), item["parameter"]): int(item["sensor_id"])
            for item in progress["chosen_sensors"]
        }
        cached_first_windows = {}
        selections = []
        for (location_id, parameter), candidates in sorted(groups.items()):
            location = location_by_id[location_id]
            candidates.sort(key=lambda item: int(item["sensor"]["id"]))
            previous = chosen.get((location_id, parameter))
            if previous in {int(item["sensor"]["id"]) for item in candidates}:
                selected = next(item for item in candidates if int(item["sensor"]["id"]) == previous)
            elif len(candidates) == 1:
                selected = candidates[0]
                chosen[(location_id, parameter)] = int(selected["sensor"]["id"])
            else:
                counts = []
                for candidate in candidates:
                    sensor_id = int(candidate["sensor"]["id"])
                    try:
                        rows = fetch_window(client, location, candidate["sensor"], *WINDOWS[0])
                        clear_selection_failure(failures, int(candidate["sensor"]["id"]), *WINDOWS[0])
                        cached_first_windows[(sensor_id, *WINDOWS[0])] = rows
                        counts.append((len(rows), sensor_id, candidate))
                    except Exception as exc:
                        record_failure(failures, {
                            "phase": "selection", "location_id": location_id,
                            "sensor_id": sensor_id, "parameter": parameter,
                            "date_from": WINDOWS[0][0], "date_to": WINDOWS[0][1],
                            "error": f"{type(exc).__name__}: {exc}",
                        })
                        print(f"Selection request failed for sensor {sensor_id} ({parameter}) {WINDOWS[0][0]}..{WINDOWS[0][1]}: {redact(str(exc))}")
                if not counts:
                    continue
                selected = sorted(counts, key=lambda item: (-item[0], item[1]))[0][2]
                chosen[(location_id, parameter)] = int(selected["sensor"]["id"])
                print(f"Selected sensor {selected['sensor']['id']} ({parameter}) for location {location_id}; candidate counts: "
                      + ", ".join(f"{sensor_id}={count}" for count, sensor_id, _ in counts))

            selected_id = int(selected["sensor"]["id"])
            selections.append((location, selected["sensor"], parameter))
            progress["chosen_sensors"] = [
                {"location_id": loc_id, "parameter": param, "sensor_id": sensor_id}
                for (loc_id, param), sensor_id in sorted(chosen.items())
            ]
            atomic_json(PROGRESS_PATH, progress)

        total = len(selections) * len(WINDOWS)
        completed = {pair_key(p["sensor_id"], p["date_from"], p["date_to"]) for p in progress["completed_pairs"]}
        done = len(completed)
        for location, sensor, parameter in selections:
            sensor_id = int(sensor["id"])
            for start, end in WINDOWS:
                key = pair_key(sensor_id, start, end)
                if key in completed:
                    continue
                try:
                    rows = cached_first_windows.pop((sensor_id, start, end), None)
                    if rows is None:
                        rows = fetch_window(client, location, sensor, start, end)
                    count = append_pair_records(rows, raw_keys)
                    complete_pair(progress, sensor_id, start, end)
                    completed.add(key)
                    done += 1
                    clear_failure(failures, sensor_id, start, end)
                    print(f"[{done}/{total}] sensor {sensor_id} ({parameter}) {start}..{end} -> {count} rows")
                except Exception as exc:
                    detail = {
                        "phase": "download", "location_id": int(location["id"]),
                        "sensor_id": sensor_id, "parameter": parameter,
                        "date_from": start, "date_to": end,
                        "error": f"{type(exc).__name__}: {redact(str(exc))}",
                    }
                    record_failure(failures, detail)
                    print(f"[{done}/{total}] sensor {sensor_id} ({parameter}) {start}..{end} FAILED: {redact(str(exc))}")

    hourly = build_hourly()
    atomic_json(FAILED_PATH, failures)
    print(f"Finished. locations={len(locations)} selected_sensors={len(selections)} completed_pairs={len(progress['completed_pairs'])}/{total} failed_entries={len(failures)}.")
    print(f"Raw rows: {RAW_PATH}; hourly rows: {len(hourly)} ({HOURLY_PATH}); progress: {PROGRESS_PATH}; failures: {FAILED_PATH}.")


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, RuntimeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"OpenAQ run setup failed: {type(exc).__name__}: {redact(str(exc))}", file=sys.stderr)
        raise SystemExit(1)
