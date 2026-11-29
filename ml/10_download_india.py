"""Download Indian OpenAQ archive records by location into resumable hourly shards.

Inputs: OpenAQ v3 API key in backend/.env and public s3://openaq-data-archive.
Outputs: data/india/locations.csv, shards/loc_<id>.parquet, progress/failure JSON and log.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import math
import os
import re
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path

import boto3
import httpx
import numpy as np
import pandas as pd
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
INDIA_DIR = ROOT / "data" / "india"
SHARD_DIR = INDIA_DIR / "shards"
LOCATIONS_PATH = INDIA_DIR / "locations.csv"
PROGRESS_PATH = INDIA_DIR / "progress.json"
FAILED_PATH = INDIA_DIR / "failed.json"
LOG_PATH = INDIA_DIR / "download.log"
API_URL = "https://api.openaq.org/v3/locations"
BUCKET = "openaq-data-archive"
PARAMETERS = {"pm25", "pm10", "no2", "o3", "co", "temperature", "relativehumidity", "wind_speed"}
OUTPUT_PARAMETERS = ("pm25", "pm10", "no2", "o3", "co", "temperature", "humidity", "wind_speed")
START_DATE = date(2024, 11, 27)
END_DATE = date(2026, 11, 26)
TRANSIENT_BACKOFF = (1, 2, 4, 8, 16)
S3_CLIENT = None
LOG_LOCK = threading.Lock()


def log(message: str) -> None:
    text = f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {message}"
    print(text, flush=True)
    INDIA_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_LOCK, LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(text + "\n")


def atomic_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, path)


def load_locations() -> pd.DataFrame:
    if LOCATIONS_PATH.exists():
        frame = pd.read_csv(LOCATIONS_PATH, dtype={"location_id": "int64"})
        log(f"Reusing cached Indian PM2.5 location list: {len(frame)} locations")
        return frame
    env = dotenv_values(ROOT / "backend" / ".env")
    key = env.get("OPENAQ_API_KEY")
    if not key:
        raise RuntimeError("OPENAQ_API_KEY is missing or empty in backend/.env")
    headers = {"X-API-Key": str(key)}
    records = []
    page = 1
    with httpx.Client(headers=headers, timeout=60.0) as client:
        while True:
            response = None
            for attempt in range(6):
                try:
                    response = client.get(API_URL, params={
                        "iso": "IN", "parameters_id": 2, "limit": 1000, "page": page,
                        "order_by": "id", "sort_order": "desc",
                    })
                    if response.status_code in {408, 429, 500, 502, 503, 504} and attempt < 5:
                        time.sleep(TRANSIENT_BACKOFF[attempt])
                        continue
                    response.raise_for_status()
                    break
                except httpx.TransportError:
                    if attempt >= 5:
                        raise RuntimeError(f"OpenAQ locations request failed after 5 retries on page {page}") from None
                    time.sleep(TRANSIENT_BACKOFF[attempt])
            if response is None:
                raise RuntimeError(f"OpenAQ locations request returned no response on page {page}")
            body = response.json()
            results = body.get("results") or []
            for item in results:
                sensors = item.get("sensors") or []
                supported = sorted({str((sensor.get("parameter") or {}).get("name", "")).lower()
                                    for sensor in sensors} & PARAMETERS)
                # A filtered API result is authoritative when sensor details are omitted.
                if sensors and "pm25" not in supported:
                    continue
                coordinates = item.get("coordinates") or {}
                records.append({
                    "location_id": int(item["id"]),
                    "station_name": item.get("name") or f"Location {item['id']}",
                    "city": item.get("city") or item.get("locality"),
                    "state": item.get("state"),
                    "latitude": coordinates.get("latitude"),
                    "longitude": coordinates.get("longitude"),
                    "available_parameters": ",".join(supported) if supported else "pm25 (API filter)",
                })
            log(f"Fetched OpenAQ location-list page {page}: {len(results)} records")
            if len(results) < 1000:
                break
            page += 1
    frame = pd.DataFrame.from_records(records).drop_duplicates("location_id", keep="last")
    if frame.empty:
        raise RuntimeError("OpenAQ returned no India locations with PM2.5")
    frame.to_csv(LOCATIONS_PATH, index=False)
    log(f"Cached {len(frame)} Indian PM2.5 locations at {LOCATIONS_PATH}")
    return frame


def _retryable_s3_error(exc: Exception) -> bool:
    if isinstance(exc, ClientError):
        code = str(exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", ""))
        return code in {"408", "429", "500", "502", "503", "504"} or exc.response.get("Error", {}).get("Code") in {
            "RequestTimeout", "SlowDown", "InternalError", "ServiceUnavailable", "Throttling",
        }
    return isinstance(exc, (BotoCoreError, OSError, TimeoutError, ConnectionError))


def _s3_call(operation, **kwargs):
    for attempt in range(6):
        try:
            return operation(**kwargs)
        except Exception as exc:
            if attempt >= 5 or not _retryable_s3_error(exc):
                raise
            time.sleep(TRANSIENT_BACKOFF[attempt])
    raise RuntimeError("S3 retry loop exhausted")


def archive_keys(location_id: int) -> list[str]:
    keys = []
    for year in range(START_DATE.year, END_DATE.year + 1):
        token = None
        while True:
            request = {"Bucket": BUCKET,
                       "Prefix": f"records/csv.gz/locationid={location_id}/year={year}/"}
            if token:
                request["ContinuationToken"] = token
            page = _s3_call(S3_CLIENT.list_objects_v2, **request)
            for entry in page.get("Contents", []):
                key = entry["Key"]
                match = re.search(r"location-\d{1,}-([0-9]{8})\.csv\.gz$", key)
                if not match:
                    continue
                try:
                    file_day = datetime.strptime(match.group(1), "%Y%m%d").date()
                except ValueError:
                    continue
                if START_DATE <= file_day <= END_DATE:
                    keys.append(key)
            if not page.get("IsTruncated"):
                break
            token = page.get("NextContinuationToken")
    return sorted(keys)


def _normal_parameter(value: str) -> str | None:
    name = str(value).strip().lower()
    if name == "relativehumidity":
        return "humidity"
    return name if name in OUTPUT_PARAMETERS else None


def read_file_aggregates(key: str) -> dict[tuple[str, str], tuple[float, int]]:
    """Stream one gzip CSV in chunks and return just its hourly sums/counts."""
    for attempt in range(6):
        sums: dict[tuple[str, str], float] = defaultdict(float)
        counts: dict[tuple[str, str], int] = defaultdict(int)
        body = None
        try:
            response = S3_CLIENT.get_object(Bucket=BUCKET, Key=key)
            body = response["Body"]
            with gzip.GzipFile(fileobj=body, mode="rb") as stream:
                for chunk in pd.read_csv(stream, chunksize=50_000):
                    needed = {"datetime", "parameter", "value"}
                    if not needed.issubset(chunk.columns):
                        raise ValueError(f"Archive CSV {key} missing required columns")
                    chunk["_parameter"] = chunk["parameter"].map(_normal_parameter)
                    chunk["_time"] = pd.to_datetime(chunk["datetime"], utc=True, errors="coerce").dt.floor("h")
                    chunk["_value"] = pd.to_numeric(chunk["value"], errors="coerce")
                    chunk = chunk.loc[chunk["_parameter"].notna() & chunk["_time"].notna() & chunk["_value"].notna()]
                    if chunk.empty:
                        continue
                    dates = chunk["_time"].dt.date
                    chunk = chunk.loc[(dates >= START_DATE) & (dates <= END_DATE)]
                    if chunk.empty:
                        continue
                    grouped = chunk.groupby(["_time", "_parameter"], sort=False)["_value"].agg(["sum", "count"])
                    for (timestamp, parameter), item in grouped.iterrows():
                        k = (timestamp.isoformat(), str(parameter))
                        sums[k] += float(item["sum"])
                        counts[k] += int(item["count"])
                    del chunk, grouped
            body.close()
            return {k: (sums[k], counts[k]) for k in counts}
        except Exception as exc:
            if body is not None:
                body.close()
            if attempt >= 5 or not _retryable_s3_error(exc):
                raise
            time.sleep(TRANSIENT_BACKOFF[attempt])
    raise RuntimeError("File retry loop exhausted")


def _empty_shard(location: dict) -> pd.DataFrame:
    columns = ["timestamp", "station_id", "station_name", "city", "state", "latitude", "longitude"]
    columns += list(OUTPUT_PARAMETERS) + [f"{name}_count" for name in OUTPUT_PARAMETERS]
    return pd.DataFrame({name: pd.Series(dtype="object") for name in columns})


def process_location(location: dict) -> tuple[int, int]:
    location_id = int(location["location_id"])
    accum: dict[tuple[str, str], list[float]] = {}
    keys = archive_keys(location_id)
    for key in keys:
        for pair, (value_sum, count) in read_file_aggregates(key).items():
            target = accum.setdefault(pair, [0.0, 0.0])
            target[0] += value_sum
            target[1] += count
    if not accum:
        frame = _empty_shard(location)
    else:
        by_time: dict[str, dict] = {}
        for (timestamp, parameter), (value_sum, count) in accum.items():
            row = by_time.setdefault(timestamp, {"timestamp": pd.Timestamp(timestamp),
                "station_id": location_id, "station_name": location.get("station_name"),
                "city": location.get("city"), "state": location.get("state"),
                "latitude": location.get("latitude"), "longitude": location.get("longitude")})
            row[parameter] = value_sum / count
            row[f"{parameter}_count"] = count
        frame = pd.DataFrame.from_records(list(by_time.values()))
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
        for name in OUTPUT_PARAMETERS:
            if name not in frame:
                frame[name] = np.nan
            if f"{name}_count" not in frame:
                frame[f"{name}_count"] = 0
        frame = frame[["timestamp", "station_id", "station_name", "city", "state", "latitude", "longitude"]
                      + list(OUTPUT_PARAMETERS) + [f"{name}_count" for name in OUTPUT_PARAMETERS]]
        frame = frame.sort_values("timestamp").reset_index(drop=True)
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    destination = SHARD_DIR / f"loc_{location_id}.parquet"
    temporary = destination.with_name(destination.stem + ".tmp.parquet")
    frame.to_parquet(temporary, index=False)
    os.replace(temporary, destination)
    rows = len(frame)
    del frame, accum
    return rows, len(keys)


def main(argv=None) -> int:
    global START_DATE, END_DATE, S3_CLIENT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-locations", type=int, default=None,
                        help="process only the first N cached/API locations (for a small test)")
    parser.add_argument("--threads", type=int, default=8, help="worker threads, maximum 8 (default 8)")
    parser.add_argument("--start-date", type=date.fromisoformat, default=START_DATE)
    parser.add_argument("--end-date", type=date.fromisoformat, default=END_DATE)
    args = parser.parse_args(argv)
    if args.threads < 1 or args.threads > 8:
        parser.error("--threads must be between 1 and 8")
    if args.max_locations is not None and args.max_locations < 1:
        parser.error("--max-locations must be positive")
    if args.start_date > args.end_date:
        parser.error("--start-date must be on or before --end-date")
    START_DATE, END_DATE = args.start_date, args.end_date
    INDIA_DIR.mkdir(parents=True, exist_ok=True)
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    locations = load_locations()
    if args.max_locations is not None:
        locations = locations.head(args.max_locations)
    records = locations.to_dict(orient="records")
    progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8")) if PROGRESS_PATH.exists() else {}
    if progress.get("start_date") != START_DATE.isoformat() or progress.get("end_date") != END_DATE.isoformat():
        progress = {"start_date": START_DATE.isoformat(), "end_date": END_DATE.isoformat(),
                    "completed_locations": []}
    completed = set(map(int, progress.get("completed_locations", [])))
    failures = json.loads(FAILED_PATH.read_text(encoding="utf-8")) if FAILED_PATH.exists() else []
    todo = [loc for loc in records if int(loc["location_id"]) not in completed
            or not (SHARD_DIR / f"loc_{int(loc['location_id'])}.parquet").exists()]
    if not todo:
        log("All selected locations already have completed shards; nothing to download")
        return 0
    S3_CLIENT = boto3.client("s3", region_name="us-east-1", config=Config(
        signature_version=UNSIGNED, max_pool_connections=max(8, args.threads),
        retries={"max_attempts": 3, "mode": "standard"}))
    log(f"Downloading {len(todo)} of {len(records)} locations for {START_DATE} through {END_DATE}; threads={args.threads}")
    started = time.monotonic()
    done = 0
    with ThreadPoolExecutor(max_workers=args.threads, thread_name_prefix="openaq-india") as pool:
        futures = {pool.submit(process_location, loc): loc for loc in todo}
        for future in as_completed(futures):
            loc = futures[future]
            location_id = int(loc["location_id"])
            done += 1
            elapsed = time.monotonic() - started
            eta = elapsed / done * (len(todo) - done) if done else 0.0
            try:
                rows, file_count = future.result()
                completed.add(location_id)
                failures = [item for item in failures if int(item.get("location_id", -1)) != location_id]
                progress.update({"start_date": START_DATE.isoformat(), "end_date": END_DATE.isoformat(),
                                 "completed_locations": sorted(completed), "updated_at_utc": datetime.now(timezone.utc).isoformat()})
                atomic_json(PROGRESS_PATH, progress)
                atomic_json(FAILED_PATH, failures)
                message = (f"{done}/{len(todo)} {loc.get('station_name')} (id={location_id}) rows={rows} "
                           f"files={file_count} elapsed={elapsed/60:.1f} min ETA={eta/60:.1f} min")
            except Exception as exc:
                detail = {"location_id": location_id, "station_name": loc.get("station_name"),
                          "error": f"{type(exc).__name__}: archive/API processing failed"}
                failures = [x for x in failures if int(x.get("location_id", -1)) != location_id] + [detail]
                atomic_json(FAILED_PATH, failures)
                message = (f"{done}/{len(todo)} {loc.get('station_name')} (id={location_id}) FAILED "
                           f"{type(exc).__name__} elapsed={elapsed/60:.1f} min ETA={eta/60:.1f} min")
            log(message)
    log(f"Download pass complete. completed={len(completed)} failed={len(failures)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Error class and message are safe; never include request headers or API key.
        print(f"Download stopped: {type(exc).__name__}; see data/india/download.log and failed.json",
              file=sys.stderr, flush=True)
        raise SystemExit(1)
