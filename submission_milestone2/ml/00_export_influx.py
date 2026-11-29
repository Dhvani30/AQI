"""Export app readings from configured InfluxDB; inputs are backend .env settings and bucket records, output is data/raw/environmental_data.csv."""

from pathlib import Path
import os
import sys

import pandas as pd
from dotenv import load_dotenv
from influxdb_client import InfluxDBClient


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "backend" / ".env")

url = os.getenv("INFLUXDB_URL")
token = os.getenv("INFLUXDB_TOKEN")
org = os.getenv("INFLUXDB_ORG")
bucket = os.getenv("INFLUXDB_BUCKET")
if not all((url, token, org, bucket)):
    raise SystemExit("Export failed: INFLUXDB_URL, INFLUXDB_TOKEN, INFLUXDB_ORG, or INFLUXDB_BUCKET is missing.")

query = f'''from(bucket: "{bucket}")
  |> range(start: 0)
  |> filter(fn: (r) => r["_measurement"] == "environmental_readings")
  |> pivot(rowKey: ["_time", "location"], columnKey: ["_field"], valueColumn: "_value")
  |> sort(columns: ["_time"])
'''

try:
    with InfluxDBClient(url=url, token=token, org=org, timeout=30000) as client:
        tables = client.query_api().query_data_frame(query, org=org)
except Exception as exc:
    # Keep credentials out of the terminal even if the client includes request details.
    message = str(exc).replace(token, "[REDACTED]").replace(url, "[REDACTED_URL]")
    raise SystemExit(f"InfluxDB export failed: {type(exc).__name__}: {message}") from None

if isinstance(tables, list):
    frames = [frame for frame in tables if isinstance(frame, pd.DataFrame) and not frame.empty]
    data = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
else:
    data = tables if isinstance(tables, pd.DataFrame) else pd.DataFrame()

if data.empty:
    raise SystemExit("InfluxDB export failed: query returned no environmental_readings records.")

data = data.drop(columns=[column for column in ("result", "table", "_start", "_stop", "_measurement") if column in data])
data = data.rename(columns={"_time": "timestamp", "aqi": "AQI", "pm2_5": "PM2.5", "pm10": "PM10", "no2": "NO2", "o3": "O3", "co": "CO", "wind_speed": "wind_speed", "traffic_index": "traffic_info"})

if "location" in data:
    coordinates = data["location"].astype("string").str.split(",", n=1, expand=True)
    if coordinates.shape[1] == 2:
        data["latitude"] = pd.to_numeric(coordinates[0], errors="coerce")
        data["longitude"] = pd.to_numeric(coordinates[1], errors="coerce")
else:
    data["location"] = pd.NA

for column in ("latitude", "longitude"):
    if column not in data:
        data[column] = pd.NA

data = data.drop_duplicates(subset=[column for column in ("timestamp", "location") if column in data])
output = ROOT / "data" / "raw" / "environmental_data.csv"
output.parent.mkdir(parents=True, exist_ok=True)
data.to_csv(output, index=False)
print(f"Exported {len(data)} real records to {output}")
