# Dataset profile

Profiles are calculated from the source CSVs before cleaning (after adding the required training AQI target if absent). Missing percentages use each source row count.

## OpenAQ training data

- Shape: 114373 rows × 14 columns
- Timestamp range (parsed as UTC): 2026-05-20T00:30:00+00:00 to 2026-11-19T23:30:00+00:00
- Unique station_id values, including missing as a group: 33

### Columns, dtypes, and units
| Column | dtype | unit |
| --- | --- | --- |
| timestamp | str | UTC |
| station_id | int64 | identifier |
| station_name | str | text |
| latitude | float64 | decimal degrees |
| longitude | float64 | decimal degrees |
| pm25 | float64 | µg/m³ |
| pm10 | float64 | µg/m³ |
| no2 | float64 | ppb |
| o3 | float64 | µg/m³ |
| co | float64 | ppb |
| temperature | float64 | c |
| humidity | float64 | % |
| wind_speed | float64 | m/s |
| aqi_pm25 | float64 | AQI index (derived by ml/01_add_aqi_pm25.py) |

### Rows per station_id
| station_id | Rows |
| --- | --- |
| 11606 | 4033 |
| 11611 | 4032 |
| 12024 | 4001 |
| 12039 | 3987 |
| 12040 | 3371 |
| 3409322 | 3093 |
| 3409323 | 3951 |
| 3409328 | 3207 |
| 3409329 | 3991 |
| 3409469 | 3987 |
| 3409472 | 3881 |
| 3409476 | 3847 |
| 3409477 | 3881 |
| 3409479 | 3409 |
| 3409482 | 3639 |
| 3409483 | 3763 |
| 3409486 | 3957 |
| 3409487 | 4055 |
| 3409510 | 4089 |
| 3409511 | 3854 |
| 3409512 | 3851 |
| 3409513 | 3709 |
| 3409514 | 3855 |
| 6927 | 1659 |
| 6943 | 3675 |
| 6945 | 3797 |
| 6948 | 2772 |
| 6956 | 3050 |
| 6959 | 3576 |
| 6965 | 2609 |
| 6967 | 3730 |
| 6987 | 235 |
| 8039 | 1827 |

### Missing values
| Column | Count | Percent |
| --- | --- | --- |
| timestamp | 0 | 0.00% |
| station_id | 0 | 0.00% |
| station_name | 0 | 0.00% |
| latitude | 0 | 0.00% |
| longitude | 0 | 0.00% |
| pm25 | 6197 | 5.42% |
| pm10 | 9715 | 8.49% |
| no2 | 7260 | 6.35% |
| o3 | 20571 | 17.99% |
| co | 19260 | 16.84% |
| temperature | 39505 | 34.54% |
| humidity | 41067 | 35.91% |
| wind_speed | 37897 | 33.13% |
| aqi_pm25 | 6198 | 5.42% |

## Live application test data

- Shape: 34 rows × 8 columns
- Timestamp range (parsed as UTC): 2026-11-11T14:27:32.083272+00:00 to 2026-11-14T17:08:11.284142+00:00
- Unique location values, including missing as a group: 23

### Columns, dtypes, and units
| Column | dtype | unit |
| --- | --- | --- |
| timestamp | str | UTC |
| location | str | latitude, longitude text |
| AQI | float64 | AQI index |
| humidity | float64 | % |
| temperature | float64 | °C |
| traffic_info | float64 | index (source scale 0–100) |
| latitude | float64 | decimal degrees |
| longitude | float64 | decimal degrees |

### Rows per location
| location | Rows |
| --- | --- |
| 19.07,72.87 | 10 |
| 19.076,72.8777 | 1 |
| 19.200585,72.850125375 | 1 |
| 19.200702682709913,72.85001532997646 | 1 |
| 19.200790239681233,72.84993662843921 | 1 |
| 19.200790244730758,72.84994287628692 | 1 |
| 19.200796385319293,72.84994439919154 | 1 |
| 19.200801634313805,72.84992978866582 | 1 |
| 19.20080417504435,72.84994757709936 | 1 |
| 19.200806045535185,72.8499425669722 | 1 |
| 19.200811542631808,72.84989567047253 | 1 |
| 19.200813982240273,72.84991466581307 | 1 |
| 19.20081398906402,72.84991761156044 | 2 |
| 19.200819091124096,72.84993357099874 | 1 |
| 19.20082067916321,72.8499252989924 | 1 |
| 19.200824597968523,72.84992137848802 | 1 |
| 19.20082715039818,72.84994186662409 | 1 |
| 19.200827302329614,72.84988942456755 | 2 |
| 19.200829120556406,72.84992732481629 | 1 |
| 19.200838187213378,72.8499058093129 | 1 |
| 19.200840076817514,72.84992050141854 | 1 |
| 19.20084899620629,72.84990793504755 | 1 |
| 19.20086744761209,72.84989254838366 | 1 |

### Missing values
| Column | Count | Percent |
| --- | --- | --- |
| timestamp | 0 | 0.00% |
| location | 0 | 0.00% |
| AQI | 0 | 0.00% |
| humidity | 0 | 0.00% |
| temperature | 0 | 0.00% |
| traffic_info | 22 | 64.71% |
| latitude | 0 | 0.00% |
| longitude | 0 | 0.00% |
