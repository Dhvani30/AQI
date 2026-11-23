# ML preprocessing and dataset preparation

## Objective

Prepare leakage-aware supervised data for forecasting the next-hour PM2.5-derived AQI and the 3, 6, and 24 hour horizons. The live app dataset is held out from training and is only transformed for a feature-availability demonstration; no model is fitted in this step.

## Sources and collection

Training source: data/raw/openaq_hourly.csv, processed via data/processed/train_clean.csv. The downloader uses the OpenAQ v3 API hourly sensor endpoint for pollutant and weather measurements, centered at 19.07, 72.87 with a 25 km radius and UTC collection window 2026-05-20 through 2026-11-19. The requested station search covered 42 stations; 32 station IDs and 114,138 rows remain in the cleaned training file. The hourly table contains PM2.5, PM10, NO2, O3, CO and available weather values.
The existing target-generation step computes aqi_pm25 from measured PM2.5 using US EPA AQI breakpoints; it does not substitute for missing PM2.5. The cleaned file has 107,156 nonmissing target values. Per-station cleaned row counts range from 1659 to 4089 (median 3822).
Live source: data/raw/environmental_data.csv, cleaned to data/processed/live_clean.csv by the app's own collector. It has 27 cleaned rows from 23 locations and is never used to fit features, scaler statistics, or targets.

## Cleaning and hourly grid

The cleaner parses timestamps as UTC, removes duplicate records, converts invalid measurements to missing, and does not interpolate or impute. Each station is reindexed independently from its first to last observed timestamp on an hourly UTC grid. This inserted 23,000 missing station-hours; their measurements remain NaN. No values are carried forward. Any features or labels requiring those missing values are dropped from supervised splits.

## EDA findings

From docs/eda_findings.md: the cleaned training data had 114,373 rows and 33 stations; PM2.5 AQI was available for 108,175 rows. Highest absolute correlations with PM2.5 AQI were PM2.5 (r=0.861) and PM10 (r=0.723). The highest average AQI hour was 19:00 UTC (89.0). Station 6987 had mean AQI 460.7 (n=234); station 12039 had mean 63.4 (n=3,800). Monthly means ranged from 58.3 in August to 135.7 in November 2026, a descriptive comparison over the observed months only. AQI correlations were r=0.149 with wind speed (n=72,375) and r=-0.089 with humidity (n=69,591); these do not establish weather effects. Traffic is excluded because the training source has no traffic field. The live EDA set has only 27 rows.

## Features and targets

Features are calculated within station and use only observations available at time t: AQI lags 1, 2, 3, 6, 12, and 24 hours; rolling AQI mean and sample standard deviation over 3, 6, and 24 hourly observations (windows include time t); current PM2.5, PM10, NO2, O3, and CO plus 1 and 3 hour lags; current temperature and humidity when present; and calendar hour, weekday, month plus cyclic sine/cosine encodings for hour and month. wind_speed is present in training only and is not present in the live feature set. Calendar encodings use UTC.
Targets are future aqi_pm25 values shifted by exact hourly grid steps within each station: target_1h, target_3h, target_6h, target_24h. A separate multi-step file contains target_h01 through target_h24. Its labels remain NaN where a future observation is missing or outside the station range. Rows in the main splits require all engineered features and all four listed forecast targets, so rows with incomplete labels are excluded.
Direct target availability before feature filtering: 1h: 107,125, 3h: 107,067, 6h: 106,977, 24h: 106,467. Rows with required features and the individual target: 1h: 28,104, 3h: 27,546, 6h: 27,156, 24h: 25,603. Rows with all 24 future targets: 58,068. Longer horizons have fewer available labels because of missing hourly measurements and station-range ends; these counts are reported rather than filled.

## Forecasting requirements

A model for a given horizon requires the corresponding target column to be present and must use the saved feature order. At inference time, provide a station's recent hourly AQI and pollutant history needed for the lag and rolling features, current available weather observations, and a UTC timestamp. A missing required feature must be handled by an explicit modeling policy; this preparation pipeline does not invent or fill it. The live file has no OpenAQ pollutant history or wind_speed, so it cannot satisfy the complete training feature set and must not be treated as a model-ready training example.

## Chronological splits and normalization

The time axis is split once across all stations: first 70% train, next 15% validation, last 15% test. A 24 hour excluded gap follows the train boundary and the validation boundary. Split bounds are UTC and shared across stations. Ratios are based on unique timestamps in the reindexed hourly timeline; gaps reduce each usable split. No random split is used.
| Split | Complete rows | First timestamp | Last timestamp |
| --- | --- | --- | --- |
| train | 16139 | 2026-05-21T00:30:00+00:00 | 2026-09-25T18:30:00+00:00 |
| val | 3447 | 2026-09-26T19:30:00+00:00 | 2026-10-22T15:30:00+00:00 |
| test | 3987 | 2026-10-28T03:30:00+00:00 | 2026-11-18T23:30:00+00:00 |

| Split | Rows | Mean target_1h AQI (AQI units) |
| --- | --- | --- |
| train | 16139 | 65.16 |
| val | 3447 | 111.05 |
| test | 3987 | 132.60 |

StandardScaler is fitted only on 16,139 complete training rows and then applied unchanged to validation and test. Only feature columns are scaled; target values and timestamp/station identifiers remain in their original units. train_unscaled.csv is the unscaled training split.

## Live feature alignment

The saved training feature list has 37 columns. The live export provides 9 identically named usable features; 28 required training features are listed in ml/outputs/live_missing_features.json. Shared features are transformed using the corresponding training scaler means and scales, without refitting. Live AQI remains metadata and is not mapped to training aqi_pm25 because the two sources have different AQI definitions. The live data is never used for training.

## Outputs

- data/processed/train.csv, val.csv, test.csv: chronologically split, scaled feature columns plus targets and identifiers.
- data/processed/train_unscaled.csv: unscaled counterpart of the training split.
- data/processed/multistep_targets.csv: hourly station index and target_h01 through target_h24, with unavailable targets left NaN.
- data/processed/live_test.csv: live metadata and only the shared scaled feature columns.
- ml/outputs/scaler.joblib: scaler fitted on training features only.
- ml/outputs/feature_columns.json: exact training feature order.
- ml/outputs/live_missing_features.json: features not available in the live input.

## Known limitations

The cleaned training set has 32 station IDs, not a balanced panel; per-station counts and missingness vary. Reindexing makes time gaps explicit and can create many NaN feature windows. The 3, 6, and 24 hour targets have fewer valid labels than 1 hour, and multi-step forecasting requires complete consecutive future labels. Temporal coverage is roughly six months, so monthly patterns are not robust seasonal climatology. Weather correlations are observational and may reflect time or station differences. AQI is derived from PM2.5 and therefore strongly correlated with PM2.5 by construction. The live set is small and has different target provenance and incomplete feature coverage. wind_speed is training-only. This step does not train a forecasting model or impute any missing data.
Known distribution shift: the test period 2026-10-28 through 2026-11-18 is post-monsoon and has higher AQI than the training period (mean target_1h 132.60 vs 65.16 AQI units). Test performance therefore reflects a time-based distribution shift.
