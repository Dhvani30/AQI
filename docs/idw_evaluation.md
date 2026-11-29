# IDW spatial evaluation

## Method

The evaluation reads only the six columns listed in `docs/stations_report.md`, in chunks of 20,000 rows. Time is grouped into UTC hours. Leave-one-station-out cross-validation hides each reporting station in a sampled hour and estimates its AQI from the remaining stations. Only training-period hours were used to select settings.

Training CV bounds from saved pipeline metadata: 2026-05-21T00:30:00+00:00 through 2026-09-25T18:30:00+00:00. Test bounds: 2026-10-28T03:30:00+00:00 through 2026-11-18T23:30:00+00:00. A valid sampled hour has at least 8 reporting stations. Selected 300 training hours and 300 separate test hours (up to 300 per split; seed 20261127).

The tested IDW formula uses weights `1 / distance_km**power`; a station within 0.1 km returns its observed value. Tested powers were 1, 2, and 3, with all stations or the nearest 5 or 8. Settings were selected by lowest pooled training CV RMSE. Test hours did not affect selection.

## Training cross-validation settings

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

## Held-out test result

| power | k neighbours | hours | station estimates | MAE (AQI) | RMSE (AQI) | R² | bias (AQI) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | all | 300 | 8589 | 26.369 | 37.425 | 0.396 | +2.552 |

MAE is the average absolute AQI error; RMSE penalizes larger misses more; R² compares against predicting the test mean; bias is prediction minus observed AQI.

## Where it errs most

The largest test-station MAE was at station 8039 (Mumbai): 51.99 AQI across 238 held-out estimates. Its nearest station is about 1.63 km away. That nearest-station gap is not especially large, so local AQI variation may also explain the error. The table in `ml/outputs/idw_cv_results.csv` contains every training configuration and the selected configuration's test result. Sparse spatial coverage can make estimates less reliable, especially when nearby stations are absent or differ sharply from the hidden station.

## Interpretation limits

This is station-level spatial interpolation evaluated from the existing station readings. It does not establish accuracy between stations beyond the tested held-out stations. AQI is derived from PM2.5. Station readings are irregular and station-hour observations are averaged if duplicates exist. The coverage area is approximate because it is estimated from a roughly 1 km grid over the station bounding box.
