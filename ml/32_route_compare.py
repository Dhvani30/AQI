"""Compare route alternatives by estimated AQI exposure and travel trade-offs."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = Path(__file__).resolve().parent
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

from route_utils import haversine_m, split_route, validate_coordinate


def _load_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path.name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


routing = _load_file("routing_day30", ML_DIR / "30_routing.py")
exposure = _load_file("exposure_day31", ML_DIR / "31_exposure.py")


def _utc(value: Any) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def _route_metrics(route: dict, as_of, station_cache=None) -> dict:
    frame, summary = exposure._estimate_route({"route": route}, as_of=as_of, verbose=False,
                                               station_cache=station_cache)
    segments = frame.to_dict(orient="records")
    # Convert numpy scalar values for portable JSON and API returns.
    for segment in segments:
        for key, value in list(segment.items()):
            if hasattr(value, "item"):
                segment[key] = value.item()
            if isinstance(segment[key], float) and not math.isfinite(segment[key]):
                segment[key] = None
    coverage = float(summary["route_minutes_with_estimate_pct"])
    coverage_message = ("AQI estimates are unavailable for most of this route; uncovered segments are marked no data."
                        if coverage < 50 else "")
    return {
        "route_id": route.get("route_id"),
        "distance_m": float(route["total_distance_m"]),
        "duration_s": float(route["total_duration_s"]),
        "traffic_delay_s": route.get("traffic_delay_s"),
        "no_traffic_duration_s": route.get("no_traffic_duration_s"),
        "provider": route.get("provider", "unknown"),
        "traffic_aware": bool(route.get("traffic_aware", False)),
        "geometry": route.get("geometry", []),
        "route_exposure_aqi_minutes": summary["route_exposure_aqi_minutes"],
        "time_weighted_mean_aqi": summary["time_weighted_mean_aqi"],
        "peak_segment_aqi": summary["peak_segment_aqi"],
        "minutes_above_aqi_100": summary["minutes_above_aqi_100"],
        "minutes_above_aqi_150": summary["minutes_above_aqi_150"],
        "data_coverage_pct": coverage,
        "coverage_message": coverage_message,
        "segments_with_estimate": summary["segments_with_estimate"],
        "segment_count": summary["segments"],
        "providers_used": sorted({route.get("provider", "unknown")} |
                                  {str(x) for x in frame["provider"].dropna().unique()}),
        "methods_used": sorted({str(x) for x in frame["method_used"].dropna().unique()}),
        "sources_used": sorted({str(x) for x in frame["data_source"].dropna().unique()}),
        "data_source": (next(iter(set(str(x) for x in frame["data_source"].dropna().unique())))
                        if len(set(str(x) for x in frame["data_source"].dropna().unique())) == 1 else
                        ("mixed" if frame["data_source"].notna().any() else "no_data")),
        "exposure_status": "ok" if summary["segments_with_estimate"] else "no_data",
        "warnings": ([coverage_message] if coverage_message else []) +
                    (["Some route sections lack sufficient station coverage and are marked no_data."]
                     if coverage < 100 else []),
        "forecast_station_contributions": summary["forecast_station_contributions"],
        "observed_station_contributions": summary["observed_station_contributions"],
        "segments": segments,
    }


def _route_station_ids(routes, maximum=30):
    """Choose up to 30 station files in the union route bounding box plus 25 km."""
    coords = exposure.spatial._load_station_coordinates().copy()
    geometry = [point for route in routes for point in route.get("geometry", [])]
    if not geometry or coords.empty:
        return []
    latitudes = np.asarray([point[0] for point in geometry], dtype=np.float64)
    longitudes = np.asarray([point[1] for point in geometry], dtype=np.float64)
    center_lat = float(np.mean(latitudes))
    lat_pad = 25.0 / 111.0
    lon_pad = 25.0 / max(20.0, 111.0 * math.cos(math.radians(center_lat)))
    in_box = coords.loc[(coords.latitude >= latitudes.min() - lat_pad) &
                        (coords.latitude <= latitudes.max() + lat_pad) &
                        (coords.longitude >= longitudes.min() - lon_pad) &
                        (coords.longitude <= longitudes.max() + lon_pad)].copy()
    if in_box.empty:
        return []
    distances = []
    for point in geometry:
        distances.append(exposure.spatial.haversine_km(point[0], point[1],
            in_box.latitude.to_numpy(), in_box.longitude.to_numpy()))
    in_box["route_distance"] = np.min(np.vstack(distances), axis=0)
    return in_box.sort_values("route_distance").head(maximum).station_id.astype(int).tolist()


def _shared_station_cache(routes, cutoff, station_ids):
    """Load only stations that can contribute to each target-hour estimate."""
    targets: dict[pd.Timestamp, set[int]] = {}
    coordinates = exposure.spatial._load_station_coordinates()
    if station_ids and not coordinates.empty:
        coordinates = coordinates.loc[coordinates["station_id"].isin(station_ids)].copy()
    else:
        coordinates = coordinates.iloc[0:0]

    for route in routes:
        for segment in split_route(route, segment_m=500):
            departure = _utc(route["depart_at"])
            arrival = departure + pd.Timedelta(seconds=float(segment["cumulative_time_s"]))
            target = pd.Timestamp(arrival).round("h")
            nearby_ids = targets.setdefault(target, set())
            if coordinates.empty:
                continue
            distances = exposure.spatial.haversine_km(
                segment["midpoint"][0], segment["midpoint"][1],
                coordinates["latitude"].to_numpy(), coordinates["longitude"].to_numpy(),
            )
            nearby_ids.update(
                coordinates.loc[distances <= 25, "station_id"].astype(int).tolist()
            )

    return {
        target.isoformat(): exposure.forecast_source.get_station_aqi(
            cutoff, target, sorted(nearby_ids)
        )
        for target, nearby_ids in sorted(targets.items())
    }


def compare_routes(origin, destination, depart_at, as_of, travel_mode="car") -> dict:
    """Fetch alternatives, estimate exposure and return a reasoned recommendation.

    Invalid inputs and unavailable routing are represented as result statuses,
    not as guessed routes. Coordinates are (latitude, longitude).
    """
    try:
        start = validate_coordinate(origin, "origin")
        end = validate_coordinate(destination, "destination")
        departure, cutoff = _utc(depart_at), _utc(as_of)
    except (TypeError, ValueError, OverflowError) as exc:
        return {"status": "invalid_input", "routes": [], "recommendation": None,
                "depart_at": str(depart_at), "as_of": str(as_of),
                "reason": str(exc), "message": f"Invalid route request: {exc}"}
    if haversine_m(start, end) < 1:
        return {"status": "same_origin_destination", "routes": [], "recommendation": None,
                "origin": list(start), "destination": list(end),
                "depart_at": departure.isoformat(), "as_of": cutoff.isoformat(),
                "reason": "Origin and destination are the same point; no route or exposure was estimated.",
                "message": "Origin and destination are the same point."}
    try:
        routes = routing.get_routes(start, end, departure, travel_mode=travel_mode, max_alternatives=3)
    except RuntimeError:
        reason = "Routing providers are unavailable."
        return {"status": "routing_unavailable", "routes": [], "recommendation": None,
                "origin": list(start), "destination": list(end),
                "depart_at": departure.isoformat(), "as_of": cutoff.isoformat(),
                "reason": reason, "message": f"{reason} no route was estimated."}
    if not routes:
        return {"status": "no_alternatives", "routes": [], "recommendation": None,
                "origin": list(start), "destination": list(end),
                "depart_at": departure.isoformat(), "as_of": cutoff.isoformat(),
                "reason": "The routing provider returned no alternatives.",
                "message": "No route alternatives were returned."}

    try:
        station_ids = _route_station_ids(routes, maximum=30)
        shared_cache = _shared_station_cache(routes, cutoff, station_ids)
        results = [_route_metrics(route, cutoff, shared_cache) for route in routes]
    except Exception as exc:
        return {"status": "exposure_unavailable", "routes": [], "recommendation": None,
                "origin": list(start), "destination": list(end),
                "depart_at": departure.isoformat(), "as_of": cutoff.isoformat(),
                "reason": "Route AQI estimation could not be completed; no exposure-based choice was made.",
                "message": f"Route AQI estimation unavailable ({type(exc).__name__})."}

    fastest = min(results, key=lambda item: item["duration_s"])
    for item in results:
        item["extra_distance_m_vs_fastest"] = item["distance_m"] - fastest["distance_m"]
        item["extra_distance_pct_vs_fastest"] = (100 * item["extra_distance_m_vs_fastest"] / fastest["distance_m"]
                                                if fastest["distance_m"] else 0.0)
        item["extra_time_s_vs_fastest"] = item["duration_s"] - fastest["duration_s"]
        item["extra_time_pct_vs_fastest"] = (100 * item["extra_time_s_vs_fastest"] / fastest["duration_s"]
                                             if fastest["duration_s"] else 0.0)
        item["rank_by_mean_aqi"] = None
    ranked = sorted(results, key=lambda item: (item["time_weighted_mean_aqi"] is None,
                                               item["time_weighted_mean_aqi"] or float("inf")))
    for rank, item in enumerate(ranked, start=1):
        item["rank_by_mean_aqi"] = rank if item["time_weighted_mean_aqi"] is not None else None

    lowest = next((item for item in ranked if item["time_weighted_mean_aqi"] is not None), None)
    chosen, reason = fastest, "Fastest route recommended."
    if lowest is None or fastest["time_weighted_mean_aqi"] is None:
        reason = "Fastest route recommended because AQI estimates are unavailable for a meaningful comparison."
    elif lowest["data_coverage_pct"] < 70:
        reason = (f"Fastest route recommended because the lowest-AQI route has only "
                  f"{lowest['data_coverage_pct']:.1f}% AQI coverage; at least 70% is required.")
    elif lowest["time_weighted_mean_aqi"] >= fastest["time_weighted_mean_aqi"] * 0.95:
        reason = "Fastest route recommended because the AQI reduction is under 5% versus the fastest route."
    elif lowest["extra_time_pct_vs_fastest"] > 20:
        reason = (f"Fastest route recommended because the lower-AQI route adds "
                  f"{lowest['extra_time_pct_vs_fastest']:.1f}% travel time; the limit is 20%.")
    else:
        chosen = lowest
        reason = (f"Lowest-exposure route recommended: mean AQI is "
                  f"{100 * (fastest['time_weighted_mean_aqi'] - lowest['time_weighted_mean_aqi']) / fastest['time_weighted_mean_aqi']:.1f}% lower, "
                  f"coverage is {lowest['data_coverage_pct']:.1f}%, and added time is "
                  f"{lowest['extra_time_pct_vs_fastest']:.1f}%.")
    return {"status": "ok", "origin": list(start), "destination": list(end),
            "depart_at": departure.isoformat(), "as_of": cutoff.isoformat(),
            "routes": results, "ranking_route_ids": [r["route_id"] for r in ranked],
            "fastest_route_id": fastest["route_id"], "recommended_route_id": chosen["route_id"],
            "recommendation": chosen["route_id"], "reason": reason,
            "message": reason}


def run_example_matrix() -> list[dict]:
    """Run real Mumbai route cases sequentially and save their summaries."""
    cases = [
        ("Bandra–Andheri", (19.0544, 72.8402), (19.1197, 72.8464), "2026-11-28T08:30:00Z"),
        ("Bandra–Andheri", (19.0544, 72.8402), (19.1197, 72.8464), "2026-11-28T18:30:00Z"),
        ("Colaba–Powai", (18.9067, 72.8147), (19.1176, 72.9060), "2026-11-28T08:30:00Z"),
        ("Colaba–Powai", (18.9067, 72.8147), (19.1176, 72.9060), "2026-11-28T18:30:00Z"),
        ("Borivali–Sion", (19.2307, 72.8567), (19.0434, 72.8619), "2026-11-28T08:30:00Z"),
        ("Borivali–Sion", (19.2307, 72.8567), (19.0434, 72.8619), "2026-11-28T18:30:00Z"),
        ("Mumbai–Pune", (18.9220, 72.8347), (18.5204, 73.8567), "2026-11-28T08:30:00Z"),
    ]
    cutoff = "2026-11-18T00:30:00Z"  # Stored-data period; departure is outside the 24h forecast window.
    results = []
    for name, origin, destination, departure in cases:
        print(f"Comparing {name} at {departure}...", flush=True)
        result = compare_routes(origin, destination, departure, cutoff)
        results.append({"case": name, **result})
    target = ML_DIR / "outputs" / "route_compare_examples.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(f"Saved comparison examples: {target}", flush=True)
    return results


def write_report(results: list[dict]) -> Path:
    rows = []
    for entry in results:
        routes = entry.get("routes", [])
        if routes:
            best = next((r for r in routes if r["route_id"] == entry.get("recommendation")), routes[0])
            rows.append(f"| {entry['case']} | {entry.get('depart_at','')} | {len(routes)} | {best['provider']} | "
                        f"{best['time_weighted_mean_aqi'] if best['time_weighted_mean_aqi'] is not None else '—'} | "
                        f"{best['data_coverage_pct']:.1f}% | {entry.get('recommendation')} | {entry.get('reason')} |")
        else:
            rows.append(f"| {entry['case']} | — | 0 | — | — | 0% | — | {entry.get('reason')} |")
    sample = next((entry for entry in results if entry.get("routes")), None)
    example = "No route comparison completed successfully in this run."
    if sample:
        route = next(r for r in sample["routes"] if r["route_id"] == sample["recommendation"])
        example = (f"For {sample['case']} departing {sample['depart_at']}, the recommendation was "
                   f"`{sample['recommendation']}` ({route['distance_m']:.0f} m, {route['duration_s']:.0f} s, "
                   f"time-weighted mean AQI {route['time_weighted_mean_aqi']}, "
                   f"{route['data_coverage_pct']:.1f}% covered). Reason: {sample['reason']}")
    text = f"""# Route AQI estimator

## Objective and flow

Compare up to three road alternatives by predicted or observed AQI along the route, while showing distance and time costs. The flow is: request route alternatives and provider metadata; split each route into roughly 500 m pieces; assign each piece its expected arrival time from the routing provider's time profile or average route speed; round arrival to the nearest UTC hour; obtain station forecasts or observed fallback values through `ml/forecast_source.py`; estimate AQI at each midpoint with `ml/spatial.py`; then sum segment exposure and compare alternatives.

Segments without adequate station coverage remain `no data`. They do not contribute to exposure or time-weighted mean, and count against data coverage.

## Formulas

- Segment exposure (AQI-minutes) = segment AQI estimate × segment travel time in minutes.
- Route exposure = sum of covered segment exposures.
- Time-weighted mean AQI = route exposure ÷ minutes with an AQI estimate.
- Coverage = covered segment travel time ÷ total route travel time × 100.
- Extra time/distance versus fastest = (alternative − fastest) ÷ fastest × 100.

AQI-minutes are a comparison measure, not a health-dose calculation.

## Recommendation rule

Recommend the lowest-mean-AQI route only when its covered route time is at least 70%, its time-weighted mean AQI is at least 5% below the fastest route, and it adds no more than 20% travel time. Otherwise recommend the fastest route and return a specific reason. Every route also reports its AQI rank, providers, estimation methods, observed/forecast sources, and extra distance and time relative to the fastest route.

## Route checks

The table uses real route-provider responses for three Mumbai pairs at morning and evening departures, plus Mumbai–Pune. `as_of` is 2026-11-18 within the stored data period; departures are on 2026-11-28, ten days later and beyond the model's 24-hour forecast range, so AQI uses observed fallback when available. Values depend on live routing responses.

| Pair | Departure UTC | Alternatives | Provider | Recommended mean AQI | Coverage | Route | Reason |
|---|---|---:|---|---:|---:|---|---|
{chr(10).join(rows)}

Example output: {example}

Full route-level and segment-level responses are in `ml/outputs/route_compare_examples.json`.

## Known limitations

- AQI is not a linear dose or direct measure of an individual's inhaled pollution.
- Walking and driving exposure differ; route mode and cabin filtration affect actual exposure.
- The model forecast is limited to 24 hours; observed fallback is stale relative to later arrival times.
- Stored station data stops in November, so it cannot represent current conditions.
- The model is the current version and should be replaced after retraining and validation.
- TomTom routes include traffic estimates; OSRM fallback routes do not. Routing reports an error if both providers are unavailable.
- Interpolation quality falls where stations are sparse; segments beyond the spatial coverage limit are marked no data.
"""
    output = ROOT / "docs" / "route_estimator.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")
    return output


if __name__ == "__main__":
    examples = run_example_matrix()
    report = write_report(examples)
    print("\nRoute comparison results:")
    print("| Case | Departure | routes | recommended | status |")
    print("|---|---|---:|---|---|")
    for item in examples:
        print(f"| {item['case']} | {item.get('depart_at','—')} | {len(item.get('routes', []))} | "
              f"{item.get('recommendation') or '—'} | {item['status']} |")
    print(f"Wrote {report}")
