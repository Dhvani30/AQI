"""Audit cleaned OpenAQ coverage by station; input is data/processed/train_clean.csv, output is docs/archive/mumbai_first_pass/station_audit.md."""
from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pandas as pd

RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data" / "processed" / "train_clean.csv"
OUTPUT = ROOT / "docs" / "archive" / "mumbai_first_pass" / "station_audit.md"
MEASUREMENTS = ("pm25", "pm10", "no2", "o3", "co", "temperature", "humidity", "wind_speed")


def progress(message: str) -> None:
    print(f"[02a_station_audit] {message}", flush=True)


def longest_true_run(values: np.ndarray) -> int:
    best = current = 0
    for value in values:
        if value:
            current += 1
            best = max(best, current)
        else:
            current = 0
    return best


def markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |" for row in rows)
    return "\n".join(lines)


def main() -> None:
    if not INPUT.exists():
        raise FileNotFoundError(f"Run ml/02_clean_data.py first: {INPUT}")
    progress(f"Reading {INPUT.relative_to(ROOT)}")
    data = pd.read_csv(INPUT)
    required = {"station_id", "timestamp", "aqi_pm25", "pm25", *MEASUREMENTS}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Unexpected training columns; missing {sorted(missing)}")
    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce", utc=True)
    for column in (*MEASUREMENTS, "aqi_pm25"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    records: list[dict[str, object]] = []
    progress(f"Calculating completeness and hourly gaps for {data['station_id'].nunique()} stations")
    for station_id, group in data.dropna(subset=["timestamp"]).groupby("station_id", sort=True):
        group = group.sort_values("timestamp").drop_duplicates("timestamp")
        timestamps = pd.DatetimeIndex(group["timestamp"])
        hourly_index = pd.date_range(timestamps.min(), timestamps.max(), freq="h", tz="UTC")
        observed = pd.Series(True, index=timestamps).reindex(hourly_index, fill_value=False).to_numpy(dtype=bool)
        date_range = f"{timestamps.min().date().isoformat()} to {timestamps.max().date().isoformat()}"
        item: dict[str, object] = {
            "station_id": int(station_id),
            "station_name": str(group["station_name"].dropna().iloc[0]) if "station_name" in group and group["station_name"].notna().any() else "unknown",
            "rows": len(group),
            "date_range": date_range,
            "longest_missing_hours": longest_true_run(~observed),
        }
        for column in MEASUREMENTS:
            item[f"{column}_nonmissing_pct"] = 100 * group[column].notna().mean()
        aqi = group["aqi_pm25"].dropna()
        item["aqi_mean"] = aqi.mean() if len(aqi) else np.nan
        item["aqi_median"] = aqi.median() if len(aqi) else np.nan
        item["aqi_max"] = aqi.max() if len(aqi) else np.nan
        item["pm25_above_500"] = int((group["pm25"] > 500).sum())
        records.append(item)
    audit = pd.DataFrame(records).sort_values("station_id")
    headers = ["station_id", "station_name", "rows", "date_range", *[f"{c} non-missing %" for c in MEASUREMENTS], "AQI mean", "AQI median", "AQI max", "PM2.5 >500 count", "longest absent-hour run"]
    rows: list[list[object]] = []
    for row in audit.itertuples(index=False):
        values = [row.station_id, row.station_name, row.rows, row.date_range]
        values.extend(f"{getattr(row, column + '_nonmissing_pct'):.2f}%" for column in MEASUREMENTS)
        values.extend(["n/a" if pd.isna(row.aqi_mean) else f"{row.aqi_mean:.2f}", "n/a" if pd.isna(row.aqi_median) else f"{row.aqi_median:.2f}", "n/a" if pd.isna(row.aqi_max) else f"{row.aqi_max:.2f}", row.pm25_above_500, row.longest_missing_hours])
        rows.append(values)
    report = [
        "# OpenAQ station audit", "",
        f"Source: {INPUT.relative_to(ROOT)} ({len(data):,} rows; {len(audit)} stations). Completeness percentages use each station's rows in the cleaned input. The longest missing-hour run counts absent timestamps in the station's hourly UTC grid from its first through last row; it does not count a present row whose PM2.5 field is NaN.", "",
        markdown_table(headers, rows), "",
        "AQI statistics use nonmissing aqi_pm25. PM2.5 exceedance counts are measured values strictly above 500 µg/m³. This audit describes data quality and coverage; it does not by itself establish sensor failure.", "",
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(report), encoding="utf-8")
    rendered = "\n".join(report)
    print(rendered)
    progress(f"Saved {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
