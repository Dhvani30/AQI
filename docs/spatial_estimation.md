# Spatial AQI estimation and maps

## Method summaries and formulas

The map uses **IDW**, selected using training cross-validation RMSE only. Inverse-distance weighting (IDW) estimates the value at a point from station values with weights inversely proportional to distance:

`AQI(x) = sum_i(AQI_i / d_i^p) / sum_i(1 / d_i^p)`

The selected setting is p=1, all available stations within the 25 km coverage radius. A station within 0.1 km returns its measured value. Ordinary kriging models spatial dependence using a spherical semivariogram and solves the ordinary-kriging system for weights whose sum is one; the empirical variogram is fitted per hour from the visible readings. In the saved holdout evaluation, IDW was selected because its training CV RMSE was lower. See [spatial_comparison.md](spatial_comparison.md) for assumptions and limitations of both.

## Evaluation tables (3A and 3B)

The tables below reproduce the IDW evaluation (3A) and the IDW-versus-kriging comparison (3B). Metrics are AQI units; R² is unitless.

### 3A — IDW cross-validation

| Split | Method | Predictions | MAE | RMSE | R² | Bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Train CV | IDW | 7616 | 16.693 | 24.938 | 0.038 | -0.262 |
| Test | IDW | 8589 | 26.369 | 37.425 | 0.396 | +2.552 |

### 3B — IDW and kriging paired comparison

| Split | Method | Paired predictions | MAE | RMSE | R² | Bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Train CV | IDW | 7616 | 16.693 | 24.938 | 0.038 | -0.262 |
| Train CV | Ordinary kriging | 7616 | 17.120 | 25.523 | -0.008 | -0.109 |
| Test | IDW | 8589 | 26.369 | 37.425 | 0.396 | +2.552 |
| Test | Ordinary kriging | 8589 | 26.940 | 38.210 | 0.370 | +1.519 |

Kriging had lower per-station test MAE for 10 of 31 stations; overall test RMSE was lower for IDW (37.425 versus 38.210 AQI).

## Test-period maps

Hours were selected from all eligible test-period hours (at least eight reporting stations): the hour with the highest and the hour with the lowest mean measured station AQI. The interpolation grid is 40 × 40. Station markers show measured AQI; the colored surface shows IDW estimates. Red translucent grid cells indicate locations more than 15 km from the nearest reporting station and therefore low distance-based confidence.

| Selection | UTC hour | Mean measured AQI | Reporting stations | Surface grid points | Map |
| --- | --- | ---: | ---: | ---: | --- |
| high-pollution | 2026-11-08T19:00:00+00:00 | 337.12 | 17 | 1600 | [aqi_map_2026-11-08_19-00Z.html](../ml/outputs/plots/aqi_map_2026-11-08_19-00Z.html) |
| clean | 2026-10-30T23:00:00+00:00 | 75.29 | 28 | 1600 | [aqi_map_2026-10-30_23-00Z.html](../ml/outputs/plots/aqi_map_2026-10-30_23-00Z.html) |

The interactive Folium maps use OpenStreetMap tiles and need an internet connection to display the basemap. Their HTML contains the station markers and coarse surface layer.

## Reusable function

`ml/spatial.py` provides `estimate_aqi(lat, lon, timestamp=None, method="auto")`. `timestamp` is interpreted as UTC (naive timestamps are treated as UTC); omitting it selects the latest hour available in `train_clean.csv`. Example:

```python
from ml.spatial import estimate_aqi

result = estimate_aqi(19.07, 72.87, "2026-11-18T10:00:00Z")
print(result)
# {'value': ..., 'method': 'idw', 'n_stations_used': ..., ...}
```

The returned dictionary includes `value`, `method`, `n_stations_used`, `nearest_station_km`, `confidence`, and `message`. It returns `value=None` with a reason when fewer than three stations report or the nearest station is over 25 km away. Confidence is a distance label: high under 5 km, medium under 15 km, and low otherwise. It is not a prediction interval.

## Coverage limits and Day 4 route estimator

The station network does not provide reliable coverage everywhere. The function rejects hours with fewer than three stations and locations more than 25 km from the nearest station; all areas farther than 15 km are labeled low confidence. The surface is a coarse visualization, not a higher-resolution measurement. Both methods can miss sharp neighborhood-scale differences, and kriging's variogram can be unstable when visible stations are sparse or clustered.

On Day 4, the route estimator can call `estimate_aqi` at sampled route coordinates and the requested forecast hour, then attach the estimate and confidence to each route point or segment for display/scoring. If a call returns no value, that location should be shown as unavailable rather than interpolated from unsupported coverage. This describes the integration point; it does not claim the route estimator has already been changed.
