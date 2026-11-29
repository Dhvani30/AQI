"""Estimate route AQI exposure by segment using forecasted or observed stations."""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = Path(__file__).resolve().parent
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

import forecast_source
import spatial
from route_utils import haversine_m, split_route

AS_OF = pd.Timestamp("2026-11-10T08:30:00Z")
ROUTE_FILE = ROOT / "ml" / "outputs" / "route_example.json"
SEGMENT_CSV = ROOT / "ml" / "outputs" / "route_segments_example.csv"
SUMMARY_JSON = ROOT / "ml" / "outputs" / "route_exposure_example.json"


def _source_near_point(midpoint, station_values) -> tuple[str, int, int]:
    stations = spatial._stations_with_values(station_values)
    if stations.empty:
        return "none", 0, 0
    distances = spatial.haversine_km(midpoint[0], midpoint[1],
                                    stations["latitude"].to_numpy(), stations["longitude"].to_numpy())
    close_ids = set(int(sid) for sid in stations.loc[distances <= 25, "station_id"])
    sources = {str(item.get("source", "observed")) for sid, item in station_values.items() if int(sid) in close_ids}
    if not sources:
        return "none", 0, 0
    forecast_count = sum(1 for sid in close_ids if station_values.get(sid, {}).get("source") == "forecast")
    observed_count = sum(1 for sid in close_ids if station_values.get(sid, {}).get("source") == "observed")
    source = next(iter(sources)) if len(sources) == 1 else "mixed"
    return source, forecast_count, observed_count


def _estimate_route(route_data: dict, as_of=AS_OF, verbose: bool = False, station_cache=None) -> tuple[pd.DataFrame, dict]:
    route = route_data["route"]
    cutoff = pd.Timestamp(as_of)
    if cutoff.tzinfo is None:
        cutoff = cutoff.tz_localize("UTC")
    else:
        cutoff = cutoff.tz_convert("UTC")
    # Preserve the saved route's provider departure and time profile exactly.
    # Its arrival is outside this as_of's 24-hour forecast window, so the
    # source wrapper correctly applies its observed-value fallback.
    forecast_departure = pd.Timestamp(route["depart_at"])
    route_for_segments = dict(route)
    route_for_segments["depart_at"] = forecast_departure.isoformat()
    segments = split_route(route_for_segments, segment_m=500)
    output_rows = []
    for segment in segments:
        arrival = forecast_departure + pd.Timedelta(seconds=float(segment["cumulative_time_s"]))
        target_hour = arrival.round("h")
        station_values = (station_cache.get(target_hour.isoformat(), {}) if station_cache is not None
                          else forecast_source.get_station_aqi(cutoff, target_hour))
        estimate = spatial.estimate_aqi(segment["midpoint"][0], segment["midpoint"][1],
                                        timestamp=target_hour, method="auto", station_values=station_values)
        value = estimate["value"]
        source, forecast_count, observed_count = (
            _source_near_point(segment["midpoint"], station_values) if value is not None else ("none", 0, 0)
        )
        travel_minutes = float(segment["estimated_travel_time_s"]) / 60.0
        exposure = float(value) * travel_minutes if value is not None else None
        row = {
            "route_id": route["route_id"],
            "provider": route["provider"],
            "as_of_utc": cutoff.isoformat(),
            "segment_id": segment["segment_id"],
            "start_lat": segment["start"][0], "start_lon": segment["start"][1],
            "end_lat": segment["end"][0], "end_lon": segment["end"][1],
            "midpoint_lat": segment["midpoint"][0], "midpoint_lon": segment["midpoint"][1],
            "length_m": segment["length_m"],
            "travel_time_s": segment["estimated_travel_time_s"],
            "travel_time_min": travel_minutes,
            "cumulative_time_s": segment["cumulative_time_s"],
            "expected_arrival_at": arrival.isoformat(),
            "expected_arrival_hour_utc": target_hour.isoformat(),
            "aqi_estimate": value,
            "method_used": estimate["method"],
            "stations_used": estimate["n_stations_used"],
            "nearest_station_km": estimate["nearest_station_km"],
            "confidence": estimate["confidence"],
            "data_source": source,
            "coverage_status": "covered" if value is not None else "no data",
            "forecast_stations_used": forecast_count,
            "observed_stations_used": observed_count,
            "estimate_reason": estimate["message"] if value is None else "",
            "exposure_aqi_minutes": exposure,
        }
        output_rows.append(row)
        if verbose:
            print(f"segment {segment['segment_id']:02d}/{len(segments)} target={target_hour.isoformat()} "
                  f"source={source} AQI={value if value is not None else 'unavailable'} "
                  f"coverage={estimate['n_stations_used']} nearest={estimate['nearest_station_km']}", flush=True)

    frame = pd.DataFrame.from_records(output_rows)
    total_time_s = float(route["total_duration_s"])
    valid = frame.dropna(subset=["aqi_estimate"])
    exposure_sum = float(valid["exposure_aqi_minutes"].sum()) if not valid.empty else 0.0
    covered_seconds = float(valid["travel_time_s"].sum()) if not valid.empty else 0.0
    total_minutes = total_time_s / 60.0
    covered_minutes = covered_seconds / 60.0
    summary = {
        "route_id": route["route_id"], "provider": route["provider"],
        "as_of_utc": cutoff.isoformat(),
        "effective_route_departure_utc": forecast_departure.isoformat(),
        "departure_note": "The saved route departure and provider time profile were preserved; route arrivals are beyond the 24-hour forecast window from as_of, so observed AQI fallback was used.",
        "target_time_note": "Segment arrival timestamps are rounded to the nearest UTC hour.",
        "route_distance_m_provider": route["total_distance_m"],
        "route_duration_s_provider": total_time_s,
        "segments": len(frame),
        "segments_with_estimate": len(valid),
        "source_counts": frame["data_source"].value_counts().to_dict(),
        "forecast_station_contributions": int(frame["forecast_stations_used"].sum()),
        "observed_station_contributions": int(frame["observed_stations_used"].sum()),
        "route_exposure_aqi_minutes": exposure_sum,
        "time_weighted_mean_aqi": exposure_sum / covered_minutes if covered_minutes > 0 else None,
        "peak_segment_aqi": float(valid["aqi_estimate"].max()) if not valid.empty else None,
        "minutes_above_aqi_100": float(valid.loc[valid["aqi_estimate"] > 100, "travel_time_min"].sum()),
        "minutes_above_aqi_150": float(valid.loc[valid["aqi_estimate"] > 150, "travel_time_min"].sum()),
        "route_minutes_with_estimate_pct": (covered_seconds / total_time_s * 100.0) if total_time_s > 0 else 0.0,
        "covered_route_minutes": covered_minutes,
        "total_route_minutes": total_minutes,
    }
    return frame, summary


def main() -> None:
    if not ROUTE_FILE.exists():
        raise FileNotFoundError(f"Saved example route missing: {ROUTE_FILE}")
    route_data = json.loads(ROUTE_FILE.read_text(encoding="utf-8"))
    frame, summary = _estimate_route(route_data)
    SEGMENT_CSV.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(SEGMENT_CSV, index=False, float_format="%.6f")
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nExposure summary (AQI-minutes):", flush=True)
    for name, value in summary.items():
        print(f"{name}: {value}", flush=True)
    print(f"Saved segment table: {SEGMENT_CSV}", flush=True)
    print(f"Saved summary: {SUMMARY_JSON}", flush=True)


if __name__ == "__main__":
    main()
