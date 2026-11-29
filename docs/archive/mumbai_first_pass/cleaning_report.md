# Data cleaning report

Cleaning uses only the requested source files. No values were interpolated or imputed. Invalid pollutant, humidity, temperature, and coordinate values were changed to missing; PM2.5 above 500 µg/m³ was set to missing and aqi_pm25 was recomputed from retained PM2.5 measurements. Five standard deviation spikes were flagged and retained.

## Before and after
| Dataset | Rows before | Rows after | Rows removed | Removal counts and invalid-value counts |
| --- | --- | --- | --- | --- |
| Training | 114373 | 114138 | 235 | unparseable_or_missing_timestamp: 0; exact_duplicate_rows: 0; key_duplicate_rows: 0; invalid_values_set_to_nan_negative_pm25: 1; invalid_values_set_to_nan_negative_pm10: 0; invalid_values_set_to_nan_negative_no2: 0; invalid_values_set_to_nan_negative_o3: 0; invalid_values_set_to_nan_negative_co: 0; invalid_values_set_to_nan_humidity: 0; invalid_values_set_to_nan_temperature: 532; invalid_values_set_to_nan_latitude: 0; invalid_values_set_to_nan_longitude: 0; pm25_above_500_set_to_nan: 999; stations_excluded_under_1000_rows: 1; stations_excluded_over_40pct_pm25_missing: 1; stations_excluded_by_training_rules: 1; rows_removed_with_excluded_stations: 235 |
| Live | 34 | 27 | 7 | unparseable_or_missing_timestamp: 0; exact_duplicate_rows: 0; key_duplicate_rows: 7; invalid_values_set_to_nan_humidity: 0; invalid_values_set_to_nan_temperature: 0; invalid_values_set_to_nan_latitude: 0; invalid_values_set_to_nan_longitude: 0 |

## Station exclusions
| station_id | Rows before exclusion | Reason(s) |
| --- | --- | --- |
| 6987 | 235 | fewer than 1000 rows (235); more than 40% PM2.5 missing after validity rules (91.49%) |

Training PM2.5 values above 500 µg/m³ set to NaN: 999.

## Detection results before cleaning
| Check | Training | Live |
| --- | --- | --- |
| Exact duplicate rows (excess) | 0 | 0 |
| Duplicate key rows (excess) | 0 | 7 |
| Unparseable timestamps | 0 | 0 |
| Missing timestamps | 0 | 0 |
| Negative pollutant values | {'pm25': 1, 'pm10': 0, 'no2': 0, 'o3': 0, 'co': 0} | {} |
| Humidity outside 0–100% | 0 | 0 |
| Temperature outside −10..55 °C | 532 | 0 |
| Impossible coordinates | 0 | 0 |
| Per-entity >5 SD spikes (flagged, retained) | {'pm25': 408, 'aqi_pm25': 281} | {'AQI': 0} |

Training duplicate key: exact timestamp + station_id. Live duplicate key: timestamp floored to the hour + location. The first record in each duplicate group is retained. The original live timestamp precision is preserved. Stations with fewer than 1000 rows and/or more than 40% PM2.5 missing after validity checks are excluded. The training aqi column directly aliases recomputed aqi_pm25; live AQI is renamed to aqi.

## After cleaning
| Dataset | Rows | Stations / locations | Columns | PM2.5 missing | PM2.5 spikes | AQI spikes |
| --- | --- | --- | --- | --- | --- | --- |
| Training | 114138 | 32 | 17 | 6982 | 421 | 218 |
| Live | 27 | 23 | 9 | not applicable | not applicable | 0 |

## Known limitation
The chronological test period, 2026-10-28 through 2026-11-18, is post-monsoon and has much higher AQI than the training period. It represents a distribution shift; see docs/ml_preprocessing.md for the measured per-split means.

## Output files
- Training: data\processed\train_clean.csv
- Live: data\processed\live_clean.csv
- Dataset profile: docs\archive\mumbai_first_pass\dataset_profile.md
