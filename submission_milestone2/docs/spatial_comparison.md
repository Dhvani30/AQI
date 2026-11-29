# Spatial method comparison: IDW and ordinary kriging

## Evaluation method

PyKrige 1.7.3 ordinary kriging was used with a spherical variogram. PyKrige fits the variogram separately for each sampled hour and leave-one-station-out fold, using only the visible stations. The held-out station is excluded from the variogram fit. The training and test hours and station readings are the exact same deterministic samples as `ml/20_stations_idw.py` (300 hours per split, seed 20261127 and 20261128); both scores below use paired successful estimates only. IDW settings were selected by training CV RMSE (power=1, k=all). Kriging is selected for `auto` only if its training CV RMSE is lower; test scores do not select the method.

## Metrics (AQI units)

| split | method | paired station estimates | MAE | RMSE | R² | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| train CV | idw | 7616 | 16.693 | 24.938 | 0.038 | -0.262 |
| train CV | ordinary_kriging | 7616 | 17.120 | 25.523 | -0.008 | -0.109 |
| test | idw | 8589 | 26.369 | 37.425 | 0.396 | +2.552 |
| test | ordinary_kriging | 8589 | 26.940 | 38.210 | 0.370 | +1.519 |

On the test period, kriging has lower per-station MAE for **10 of 31** stations with enough paired predictions. The station-level comparison is in `ml/outputs/spatial_station_comparison.csv`. Kriging failures/skipped pairs: 0 in train CV and 0 in test; metrics use only common successful predictions.

## Strengths and limits

- **IDW** is simple, quick, and stable. It uses only distance and readings, so it makes few structural assumptions. It cannot model spatial correlation or local trends; it can smooth sharp local differences and perform poorly where the held-out station behaves differently from nearby sites.
- **Ordinary kriging** models spatial dependence through a variogram and can account for the spatial correlation pattern. Here the spherical variogram is fitted from each hour's visible stations. With few or clustered stations, the variogram can be poorly identified and estimates can be unstable or fail; it also assumes a locally constant mean and isotropic spatial relationship.
- Both methods are evaluated at hidden monitoring stations, not at arbitrary unsensed locations. The station network and time sampling limit how widely the scores generalize. AQI here is derived from PM2.5.

## Error patterns and recommendation

The strongest recommendation supported by these results is **IDW**, because it had the lower training-CV RMSE (24.938 AQI for IDW; 25.523 AQI for kriging). On the separate test set, IDW has RMSE 37.425 and kriging 38.210 AQI; the test comparison is descriptive and did not determine the selection. The largest station-level test MAEs were at Mumbai (station 8039, IDW MAE 51.99) and Mumbai (station 8039, kriging MAE 51.71). Those locations show where each method had its largest sampled errors; the data do not establish whether isolation or abrupt local AQI differences caused them.

`estimate_aqi(..., method="auto")` uses the training-selected method from `ml/outputs/spatial_config.json`; it refuses to estimate with fewer than three reporting stations or when the nearest is over 25 km away. Confidence labels are distance-based coverage indicators, not calibrated prediction intervals.
