# Spatial AQI estimation

The runtime estimator uses the India station table, but the evaluation below is a historical Mumbai-area subset. It does not establish nationwide spatial accuracy; a nationwide hold-out evaluation remains outstanding.

## Stations and coverage

## Historical Mumbai-subset source and coverage

Read 114,138 rows from `data/processed/train_clean.csv`, loading only `timestamp`, `station_id`, `station_name`, `latitude`, `longitude`, and `aqi_pm25` in chunks. The selected parameter assessed per station is `aqi_pm25`; other pollutant columns were not read for this report.

- Stations with coordinates: **32**
- Latitude range: **18.91000 to 19.26777**
- Longitude range: **72.81281 to 73.04067**
- Typical hourly reporting stations: median **26.0**, mean **25.1** across 4,275 observed hours with an AQI reading.
- Coverage grid spacing: about **1 km** (0.00898° latitude by 0.00951° longitude); reported area is approximate.

## Station parameters

Because the requested input columns include only the derived `aqi_pm25` measurement, that is the only parameter whose availability can be reported here. A positive AQI hour count means that station has at least one usable value.

| station_id | station_name | latitude | longitude | hours with aqi_pm25 | parameters present |
| --- | --- | ---: | ---: | ---: | --- |
| 6927 | Colaba, Mumbai - MPCB | 18.91000 | 72.82000 | 1095 | aqi_pm25 |
| 6943 | Mahape, Navi Mumbai - MPCB | 19.11350 | 73.00898 | 3498 | aqi_pm25 |
| 6945 | Kurla, Mumbai - MPCB | 19.08630 | 72.88880 | 3277 | aqi_pm25 |
| 6948 | Chhatrapati Shivaji Intl. Airport (T2), Mumbai - MPCB | 19.10078 | 72.87462 | 2036 | aqi_pm25 |
| 6956 | Powai, Mumbai - MPCB | 19.13750 | 72.91505 | 2079 | aqi_pm25 |
| 6959 | Siddharth Nagar-Worli, Mumbai - IITM | 19.00008 | 72.81400 | 3505 | aqi_pm25 |
| 6965 | Borivali East, Mumbai - MPCB | 19.22747 | 72.86440 | 2300 | aqi_pm25 |
| 6967 | Sion, Mumbai - MPCB | 19.04700 | 72.87460 | 3092 | aqi_pm25 |
| 8039 | Mumbai | 19.07283 | 72.88261 | 1797 | aqi_pm25 |
| 11606 | Borivali East, Mumbai - IITM | 19.23241 | 72.86895 | 3988 | aqi_pm25 |
| 11611 | Malad West, Mumbai - IITM | 19.19709 | 72.82204 | 3975 | aqi_pm25 |
| 12024 | Chakala-Andheri East, Mumbai - IITM | 19.11074 | 72.86084 | 3949 | aqi_pm25 |
| 12039 | Khindipada-Bhandup West, Mumbai - IITM | 19.16439 | 72.92830 | 3798 | aqi_pm25 |
| 12040 | Mulund West, Mumbai - MPCB | 19.17500 | 72.94190 | 3245 | aqi_pm25 |
| 3409322 | Pimpleshwar Mandir, Thane - MPCB | 19.19206 | 72.95852 | 2520 | aqi_pm25 |
| 3409323 | Worli, Mumbai - MPCB | 18.99362 | 72.81281 | 3182 | aqi_pm25 |
| 3409328 | Bandra Kurla Complex, Mumbai - IITM | 19.06270 | 72.84614 | 3015 | aqi_pm25 |
| 3409329 | Deonar, Mumbai - IITM | 19.04946 | 72.92300 | 3871 | aqi_pm25 |
| 3409469 | Kasarvadavali, Thane - MPCB | 19.26777 | 72.97182 | 3903 | aqi_pm25 |
| 3409472 | Upvan Fort, Thane - MPCB | 19.22228 | 72.95798 | 3834 | aqi_pm25 |
| 3409476 | CBD Belapur, Belapur - MPCB | 19.02439 | 73.04067 | 3836 | aqi_pm25 |
| 3409477 | Kopripada-Vashi, Navi Mumbai - MPCB | 19.09034 | 73.01423 | 3808 | aqi_pm25 |
| 3409479 | Mindspace-Malad West, Mumbai - MPCB | 19.18787 | 72.83041 | 3348 | aqi_pm25 |
| 3409482 | Bandra Kurla Complex, Mumbai - MPCB | 19.06593 | 72.86213 | 3585 | aqi_pm25 |
| 3409483 | Chembur, Mumbai - MPCB | 19.03646 | 72.89544 | 3714 | aqi_pm25 |
| 3409486 | Kherwadi_Bandra East, Mumbai - MPCB | 19.06321 | 72.84563 | 3933 | aqi_pm25 |
| 3409487 | Sanpada, Navi Mumbai - MPCB | 19.05758 | 73.01514 | 3992 | aqi_pm25 |
| 3409510 | Byculla, Mumbai - BMC | 18.97670 | 72.83800 | 3984 | aqi_pm25 |
| 3409511 | Shivaji Nagar, Mumbai - BMC | 19.06050 | 72.92336 | 3815 | aqi_pm25 |
| 3409512 | Kandivali West, Mumbai - BMC | 19.21586 | 72.83172 | 3822 | aqi_pm25 |
| 3409513 | Sewri, Mumbai - BMC | 19.00008 | 72.85673 | 3606 | aqi_pm25 |
| 3409514 | Ghatkopar, Mumbai - BMC | 19.08369 | 72.92097 | 3754 | aqi_pm25 |

## Approximate coverage gaps

Each grid cell is approximated as 1 km². Areas count grid points farther than the stated distance from every station coordinate.

| Distance to nearest station | Grid cells | Approximate area (km²) |
| --- | ---: | ---: |
| >5 km | 264 | 264.0 |
| >10 km | 64 | 64.0 |
| >15 km | 1 | 1.0 |

See `ml/outputs/plots/coverage_gaps.png` for the map-style coverage plot.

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

## IDW evaluation

## Method summaries and formulas

The map uses **IDW**, selected using training cross-validation RMSE only. Inverse-distance weighting (IDW) estimates the value at a point from station values with weights inversely proportional to distance:

`AQI(x) = sum_i(AQI_i / d_i^p) / sum_i(1 / d_i^p)`

The selected setting is p=1, all available stations within the 25 km coverage radius. A station within 0.1 km returns its measured value. Ordinary kriging models spatial dependence using a spherical semivariogram and solves the ordinary-kriging system for weights whose sum is one; the empirical variogram is fitted per hour from the visible readings. In the saved holdout evaluation, IDW was selected because its training CV RMSE was lower. See [IDW vs Kriging comparison](#idw-vs-kriging-comparison) for assumptions and limitations of both.

### Method

The evaluation reads only the six columns listed in `spatial_estimation.md#stations-and-coverage`, in chunks of 20,000 rows. Time is grouped into UTC hours. Leave-one-station-out cross-validation hides each reporting station in a sampled hour and estimates its AQI from the remaining stations. Only training-period hours were used to select settings.

Training CV bounds from saved pipeline metadata: 2026-05-21T00:30:00+00:00 through 2026-09-25T18:30:00+00:00. Test bounds: 2026-10-28T03:30:00+00:00 through 2026-11-18T23:30:00+00:00. A valid sampled hour has at least 8 reporting stations. Selected 300 training hours and 300 separate test hours (up to 300 per split; seed 20261127).

The tested IDW formula uses weights `1 / distance_km**power`; a station within 0.1 km returns its observed value. Tested powers were 1, 2, and 3, with all stations or the nearest 5 or 8. Settings were selected by lowest pooled training CV RMSE. Test hours did not affect selection.

### Training cross-validation settings

| power | k neighbours | hours | station estimates | MAE (AQI) | RMSE (AQI) | R² | bias (AQI) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | all | 300 | 7616 | 16.693 | 24.938 | 0.038 | -0.262 |
| 1 | 8 | 300 | 7616 | 17.705 | 26.025 | -0.048 | -0.113 |
| 2 | all | 300 | 7616 | 17.973 | 26.580 | -0.093 | -0.747 |
| 1 | 5 | 300 | 7616 | 18.300 | 26.812 | -0.112 | -0.136 |
| 2 | 8 | 300 | 7616 | 18.656 | 27.525 | -0.172 | -0.649 |
| 2 | 5 | 300 | 7616 | 19.083 | 28.184 | -0.229 | -0.592 |
| 3 | all | 300 | 7616 | 19.257 | 28.696 | -0.274 | -1.064 |
| 3 | 8 | 300 | 7616 | 19.546 | 29.143 | -0.314 | -1.012 |
| 3 | 5 | 300 | 7616 | 19.790 | 29.549 | -0.351 | -0.958 |

Selected setting: **power=1, k=all** (lowest training CV RMSE).

### Held-out test result

| power | k neighbours | hours | station estimates | MAE (AQI) | RMSE (AQI) | R² | bias (AQI) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | all | 300 | 8589 | 26.369 | 37.425 | 0.396 | +2.552 |

MAE is the average absolute AQI error; RMSE penalizes larger misses more; R² compares against predicting the test mean; bias is prediction minus observed AQI.

### Where it errs most

The largest test-station MAE was at station 8039 (Mumbai): 51.99 AQI across 238 held-out estimates. Its nearest station is about 1.63 km away. That nearest-station gap is not especially large, so local AQI variation may also explain the error. The table in `ml/outputs/idw_cv_results.csv` contains every training configuration and the selected configuration's test result. Sparse spatial coverage can make estimates less reliable, especially when nearby stations are absent or differ sharply from the hidden station.

### Interpretation limits

This is station-level spatial interpolation evaluated from the existing station readings. It does not establish accuracy between stations beyond the tested held-out stations. AQI is derived from PM2.5. Station readings are irregular and station-hour observations are averaged if duplicates exist. The coverage area is approximate because it is estimated from a roughly 1 km grid over the station bounding box.

## IDW vs Kriging comparison

### Evaluation method

PyKrige 1.7.3 ordinary kriging was used with a spherical variogram. PyKrige fits the variogram separately for each sampled hour and leave-one-station-out fold, using only the visible stations. The held-out station is excluded from the variogram fit. The training and test hours and station readings are the exact same deterministic samples as `ml/20_stations_idw.py` (300 hours per split, seed 20261127 and 20261128); both scores below use paired successful estimates only. IDW settings were selected by training CV RMSE (power=1, k=all). Kriging is selected for `auto` only if its training CV RMSE is lower; test scores do not select the method.

### Metrics (AQI units)

| split | method | paired station estimates | MAE | RMSE | R² | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| train CV | idw | 7616 | 16.693 | 24.938 | 0.038 | -0.262 |
| train CV | ordinary_kriging | 7616 | 17.120 | 25.523 | -0.008 | -0.109 |
| test | idw | 8589 | 26.369 | 37.425 | 0.396 | +2.552 |
| test | ordinary_kriging | 8589 | 26.940 | 38.210 | 0.370 | +1.519 |

On the test period, kriging has lower per-station MAE for **10 of 31** stations with enough paired predictions. The station-level comparison is in `ml/outputs/spatial_station_comparison.csv`. Kriging failures/skipped pairs: 0 in train CV and 0 in test; metrics use only common successful predictions.

### Strengths and limits

- **IDW** is simple, quick, and stable. It uses only distance and readings, so it makes few structural assumptions. It cannot model spatial correlation or local trends; it can smooth sharp local differences and perform poorly where the held-out station behaves differently from nearby sites.
- **Ordinary kriging** models spatial dependence through a variogram and can account for the spatial correlation pattern. Here the spherical variogram is fitted from each hour's visible stations. With few or clustered stations, the variogram can be poorly identified and estimates can be unstable or fail; it also assumes a locally constant mean and isotropic spatial relationship.
- Both methods are evaluated at hidden monitoring stations, not at arbitrary unsensed locations. The station network and time sampling limit how widely the scores generalize. AQI here is derived from PM2.5.

### Error patterns and recommendation

The strongest recommendation supported by these results is **IDW**, because it had the lower training-CV RMSE (24.938 AQI for IDW; 25.523 AQI for kriging). On the separate test set, IDW has RMSE 37.425 and kriging 38.210 AQI; the test comparison is descriptive and did not determine the selection. The largest station-level test MAEs were at Mumbai (station 8039, IDW MAE 51.99) and Mumbai (station 8039, kriging MAE 51.71). Those locations show where each method had its largest sampled errors; the data do not establish whether isolation or abrupt local AQI differences caused them.

`estimate_aqi(..., method="auto")` uses the training-selected method from `ml/outputs/spatial_config.json`; it refuses to estimate with fewer than three reporting stations or when the nearest is over 25 km away. Confidence labels are distance-based coverage indicators, not calibrated prediction intervals.
