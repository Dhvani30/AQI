"""Create Folium AQI surface maps for high and low test-period hours."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import folium
import numpy as np
import pandas as pd
from branca.colormap import LinearColormap

ROOT = Path(__file__).resolve().parents[1]
ML = ROOT / "ml"
OUT = ML / "outputs"
PLOTS = OUT / "plots"
DOC = ROOT / "ml" / "outputs" / "reports" / "spatial_estimation_generated.md"
sys.path.insert(0, str(ML))
from spatial import haversine_km, idw_estimate


def load_idw_module():
    spec = importlib.util.spec_from_file_location("stations_idw", ML / "20_stations_idw.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def color_for(value: float, low: float, high: float) -> str:
    scale = LinearColormap(["#2c7bb6", "#ffffbf", "#d7191c"], vmin=low, vmax=max(high, low + 1.0))
    return scale(value)


def make_map(hour, values, metadata, chosen_method, power, k):
    rows = []
    for sid, item in values.items():
        meta = metadata[sid]
        rows.append({"station_id": sid, "station_name": meta["station_name"],
                     "latitude": float(meta["latitude"]), "longitude": float(meta["longitude"]),
                     "aqi_pm25": float(item["aqi_pm25"])})
    stations = pd.DataFrame.from_records(rows)
    if stations.empty:
        raise ValueError(f"No valid station readings for {hour}")
    lat_min, lat_max = float(stations.latitude.min()), float(stations.latitude.max())
    lon_min, lon_max = float(stations.longitude.min()), float(stations.longitude.max())
    # Add a small margin so the map also displays the outer coverage boundary.
    lat_pad = max((lat_max - lat_min) * 0.06, 0.006)
    lon_pad = max((lon_max - lon_min) * 0.06, 0.006)
    lat_grid = np.linspace(lat_min - lat_pad, lat_max + lat_pad, 40, dtype=np.float32)
    lon_grid = np.linspace(lon_min - lon_pad, lon_max + lon_pad, 40, dtype=np.float32)
    station_lat = stations.latitude.to_numpy(dtype=np.float32)
    station_lon = stations.longitude.to_numpy(dtype=np.float32)
    station_values = stations.aqi_pm25.to_numpy(dtype=np.float32)
    low, high = float(np.nanmin(station_values)), float(np.nanmax(station_values))
    center = [(lat_min + lat_max) / 2, (lon_min + lon_max) / 2]
    fmap = folium.Map(location=center, zoom_start=10, tiles="OpenStreetMap", control_scale=True)

    # Color blocks first; mark cells >15 km from a monitor as low-confidence.
    dlat = (float(lat_grid[-1]) - float(lat_grid[0])) / 39
    dlon = (float(lon_grid[-1]) - float(lon_grid[0])) / 39
    cells = []
    for lat in lat_grid:
        for lon in lon_grid:
            distances = haversine_km(float(lat), float(lon), station_lat, station_lon)
            nearest = float(distances.min())
            if chosen_method == "idw":
                estimate = idw_estimate(float(lat), float(lon), stations, power=power, k=k, max_radius_km=25)
            else:
                from spatial import kriging_estimate
                estimate = kriging_estimate(float(lat), float(lon), stations, variogram="spherical")
            if not np.isfinite(estimate):
                continue
            cells.append((float(lat), float(lon), float(estimate), nearest))
            if nearest > 15:
                folium.Rectangle(
                    bounds=[[float(lat) - dlat / 2, float(lon) - dlon / 2],
                            [float(lat) + dlat / 2, float(lon) + dlon / 2]],
                    color="#a93226", weight=0.4, fill=True, fill_color="#ec7063",
                    fill_opacity=0.18, tooltip=f"Low confidence: nearest station {nearest:.1f} km",
                ).add_to(fmap)
    # Surface sampled on a coarse 40 by 40 grid; small circles keep HTML compact.
    for lat, lon, estimate, nearest in cells:
        folium.CircleMarker(
            location=[lat, lon], radius=5, color=color_for(estimate, low, high),
            weight=0, fill=True, fill_color=color_for(estimate, low, high), fill_opacity=0.58,
            tooltip=f"Estimated AQI {estimate:.1f}; nearest station {nearest:.1f} km",
        ).add_to(fmap)
    for row in rows:
        folium.CircleMarker(
            location=[row["latitude"], row["longitude"]], radius=6,
            color="#111111", weight=1, fill=True, fill_color=color_for(row["aqi_pm25"], low, high),
            fill_opacity=0.95,
            popup=(f"{row['station_name']} (ID {row['station_id']})<br>"
                   f"Measured AQI: {row['aqi_pm25']:.1f}"),
            tooltip=f"{row['station_name']}: AQI {row['aqi_pm25']:.1f}",
        ).add_to(fmap)
    legend = LinearColormap(["#2c7bb6", "#ffffbf", "#d7191c"], vmin=low, vmax=max(high, low + 1.0))
    legend.caption = "AQI (station readings and interpolated surface)"
    legend.add_to(fmap)
    folium.LayerControl(collapsed=False).add_to(fmap)
    fmap.fit_bounds([[float(lat_grid[0]), float(lon_grid[0])], [float(lat_grid[-1]), float(lon_grid[-1])]])
    PLOTS.mkdir(parents=True, exist_ok=True)
    hour_tag = hour.strftime("%Y-%m-%d_%H-%MZ")
    path = PLOTS / f"aqi_map_{hour_tag}.html"
    fmap.save(str(path))
    return path, len(rows), len(cells), float(stations.aqi_pm25.mean()), low, high


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    idw = load_idw_module()
    split_config = idw.read_config()
    train_bounds, test_bounds = idw.parse_bounds(split_config, "train"), idw.parse_bounds(split_config, "test")
    metadata, _all, _train_ids, test_ids, *_ = idw.first_pass(train_bounds, test_bounds)
    test_hours = idw.eligible_hours(test_ids, test_bounds)
    values_by_hour = idw.second_pass(set(test_hours))
    hour_means = [(hour, float(np.mean([v["aqi_pm25"] for v in values_by_hour.get(hour, {}).values()])))
                  for hour in test_hours if values_by_hour.get(hour)]
    if len(hour_means) < 2:
        raise ValueError("Not enough sampled test hours to select high and low pollution maps")
    high_hour, high_mean = max(hour_means, key=lambda item: item[1])
    clean_hour, clean_mean = min(hour_means, key=lambda item: item[1])
    map_config = json.loads((OUT / "spatial_config.json").read_text(encoding="utf-8"))
    method = map_config.get("selected_method", "idw")
    power, k = int(map_config.get("idw_power", 1)), map_config.get("idw_k")
    results = []
    for label, hour, mean in (("high-pollution", high_hour, high_mean), ("clean", clean_hour, clean_mean)):
        path, n_stations, n_grid, actual_mean, low, high = make_map(
            hour, values_by_hour[hour], metadata, method, power, k)
        results.append({"label": label, "hour": hour, "mean": actual_mean,
                        "sample_mean": mean, "stations": n_stations, "grid_points": n_grid,
                        "aqi_min": low, "aqi_max": high, "path": path.relative_to(ROOT).as_posix()})
        print(f"{label}: {hour.isoformat()}, avg AQI={actual_mean:.2f}, stations={n_stations}, grid={n_grid}, file={path}", flush=True)
    comparison = (ROOT / "ml" / "outputs" / "reports" / "spatial_comparison.md").read_text(encoding="utf-8")
    # Preserve metrics tables in the generated guide so the document is a single reference.
    table_start = comparison.index("## Metrics (AQI units)")
    table_end = comparison.index("## Strengths and limits")
    metrics_tables = comparison[table_start:table_end].strip()
    train_idw = comparison.split("| train CV | idw | ", 1)[1].split("\n", 1)[0].rstrip(" |")
    train_k = comparison.split("| train CV | ordinary_kriging | ", 1)[1].split("\n", 1)[0].rstrip(" |")
    test_idw = comparison.split("| test | idw | ", 1)[1].split("\n", 1)[0].rstrip(" |")
    test_k = comparison.split("| test | ordinary_kriging | ", 1)[1].split("\n", 1)[0].rstrip(" |")
    map_rows = "\n".join(
        f"| {r['label']} | {r['hour'].isoformat()} | {r['mean']:.2f} | {r['stations']} | {r['grid_points']} | [{Path(r['path']).name}](../{r['path']}) |"
        for r in results)
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(f"""# Spatial AQI estimation and maps

## Method summaries and formulas

The map uses **{method.upper()}**, selected using training cross-validation RMSE only. Inverse-distance weighting (IDW) estimates the value at a point from station values with weights inversely proportional to distance:

`AQI(x) = sum_i(AQI_i / d_i^p) / sum_i(1 / d_i^p)`

The selected setting is p={power}, all available stations within the 25 km coverage radius. A station within 0.1 km returns its measured value. Ordinary kriging models spatial dependence using a spherical semivariogram and solves the ordinary-kriging system for weights whose sum is one; the empirical variogram is fitted per hour from the visible readings. In the saved holdout evaluation, IDW was selected because its training CV RMSE was lower. See [IDW vs Kriging comparison](spatial_estimation.md#idw-vs-kriging-comparison) for assumptions and limitations of both.

## Evaluation tables (3A and 3B)

The tables below reproduce the IDW evaluation (3A) and the IDW-versus-kriging comparison (3B). Metrics are AQI units; R² is unitless.

### 3A — IDW cross-validation

| Split | Method | Predictions | MAE | RMSE | R² | Bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Train CV | IDW | {train_idw} |
| Test | IDW | {test_idw} |

### 3B — IDW and kriging paired comparison

| Split | Method | Paired predictions | MAE | RMSE | R² | Bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Train CV | IDW | {train_idw} |
| Train CV | Ordinary kriging | {train_k} |
| Test | IDW | {test_idw} |
| Test | Ordinary kriging | {test_k} |

Kriging had lower per-station test MAE for 10 of 31 stations; overall test RMSE was lower for IDW (37.425 versus 38.210 AQI).

## Test-period maps

Hours were selected from all eligible test-period hours (at least eight reporting stations): the hour with the highest and the hour with the lowest mean measured station AQI. The interpolation grid is 40 × 40. Station markers show measured AQI; the colored surface shows IDW estimates. Red translucent grid cells indicate locations more than 15 km from the nearest reporting station and therefore low distance-based confidence.

| Selection | UTC hour | Mean measured AQI | Reporting stations | Surface grid points | Map |
| --- | --- | ---: | ---: | ---: | --- |
{map_rows}

The interactive Folium maps use OpenStreetMap tiles and need an internet connection to display the basemap. Their HTML contains the station markers and coarse surface layer.

## Reusable function

`ml/spatial.py` provides `estimate_aqi(lat, lon, timestamp=None, method="auto")`. `timestamp` is interpreted as UTC (naive timestamps are treated as UTC); omitting it selects the latest hour available in `train_clean.csv`. Example:

```python
from ml.spatial import estimate_aqi

result = estimate_aqi(19.07, 72.87, "2026-11-18T10:00:00Z")
print(result)
# {{'value': ..., 'method': 'idw', 'n_stations_used': ..., ...}}
```

The returned dictionary includes `value`, `method`, `n_stations_used`, `nearest_station_km`, `confidence`, and `message`. It returns `value=None` with a reason when fewer than three stations report or the nearest station is over 25 km away. Confidence is a distance label: high under 5 km, medium under 15 km, and low otherwise. It is not a prediction interval.

## Coverage limits and Day 4 route estimator

The station network does not provide reliable coverage everywhere. The function rejects hours with fewer than three stations and locations more than 25 km from the nearest station; all areas farther than 15 km are labeled low confidence. The surface is a coarse visualization, not a higher-resolution measurement. Both methods can miss sharp neighborhood-scale differences, and kriging's variogram can be unstable when visible stations are sparse or clustered.

On Day 4, the route estimator can call `estimate_aqi` at sampled route coordinates and the requested forecast hour, then attach the estimate and confidence to each route point or segment for display/scoring. If a call returns no value, that location should be shown as unavailable rather than interpolated from unsupported coverage. This describes the integration point; it does not claim the route estimator has already been changed.
""", encoding="utf-8")
    print(f"Wrote {DOC}", flush=True)


if __name__ == "__main__":
    main()
