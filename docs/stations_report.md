# OpenAQ station coverage report

## Source and coverage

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
