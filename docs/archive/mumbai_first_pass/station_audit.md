# OpenAQ station audit

This is the pre-filter audit snapshot, generated before applying the new station-size and PM2.5 validity rules. It audited data/processed/train_clean.csv at 114,373 rows and 33 stations; the final cleaned data now has 114,138 rows and 32 stations. Completeness percentages use each station's rows in the audited input. The longest missing-hour run counts absent timestamps in the station's hourly UTC grid from its first through last row; it does not count a present row whose PM2.5 field is NaN.

## Station 6987 assessment

Station 6987 (Vile Parle West, Mumbai - MPCB) has 235 rows from 2026-05-20 through 2026-05-30. PM2.5 is present for 99.57% of rows, but 214 readings exceed 500 µg/m³. Its derived AQI mean is 460.74, median 500, and maximum 500. The combination of a very short record and nearly all PM2.5 readings beyond 500 µg/m³ looks strongly anomalous and is consistent with a faulty or misconfigured sensor, but this dataset alone cannot rule out a brief extreme pollution episode. The new cleaning rules exclude it for fewer than 1,000 rows and, after setting values above 500 µg/m³ to missing, more than 40% PM2.5 missing (91.49%).

| station_id | station_name | rows | date_range | pm25 non-missing % | pm10 non-missing % | no2 non-missing % | o3 non-missing % | co non-missing % | temperature non-missing % | humidity non-missing % | wind_speed non-missing % | AQI mean | AQI median | AQI max | PM2.5 >500 count | longest absent-hour run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6927 | Colaba, Mumbai - MPCB | 1659 | 2026-05-22 to 2026-11-19 | 99.76% | 66.00% | 99.52% | 38.94% | 20.01% | 13.56% | 13.56% | 13.56% | 224.08 | 105.00 | 500.00 | 560 | 2525 |
| 6943 | Mahape, Navi Mumbai - MPCB | 3675 | 2026-05-20 to 2026-11-19 | 95.37% | 96.68% | 99.84% | 99.67% | 0.00% | 0.00% | 0.00% | 0.00% | 72.72 | 68.00 | 500.00 | 7 | 92 |
| 6945 | Kurla, Mumbai - MPCB | 3797 | 2026-05-20 to 2026-11-19 | 86.30% | 81.96% | 99.97% | 99.89% | 88.52% | 90.12% | 99.95% | 99.95% | 105.17 | 99.00 | 293.00 | 0 | 137 |
| 6948 | Chhatrapati Shivaji Intl. Airport (T2), Mumbai - MPCB | 2772 | 2026-05-20 to 2026-10-12 | 73.45% | 73.45% | 99.96% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 75.33 | 66.00 | 445.00 | 0 | 371 |
| 6956 | Powai, Mumbai - MPCB | 3050 | 2026-05-20 to 2026-11-19 | 68.75% | 76.72% | 77.41% | 9.51% | 0.00% | 59.31% | 59.31% | 59.31% | 66.67 | 55.00 | 500.00 | 18 | 389 |
| 6959 | Siddharth Nagar-Worli, Mumbai - IITM | 3576 | 2026-05-20 to 2026-11-19 | 98.01% | 97.04% | 96.53% | 97.85% | 98.35% | 11.55% | 11.55% | 11.55% | 68.74 | 62.00 | 366.00 | 0 | 168 |
| 6965 | Borivali East, Mumbai - MPCB | 2609 | 2026-05-20 to 2026-11-19 | 92.79% | 87.62% | 93.64% | 15.56% | 98.54% | 68.69% | 6.09% | 96.01% | 90.99 | 63.00 | 500.00 | 121 | 607 |
| 6967 | Sion, Mumbai - MPCB | 3730 | 2026-05-20 to 2026-11-19 | 82.92% | 82.84% | 84.45% | 13.89% | 94.42% | 93.97% | 99.95% | 99.97% | 72.61 | 77.00 | 500.00 | 1 | 120 |
| 6987 | Vile Parle West, Mumbai - MPCB | 235 | 2026-05-20 to 2026-05-30 | 99.57% | 8.94% | 100.00% | 0.00% | 99.57% | 0.00% | 0.00% | 0.00% | 460.74 | 500.00 | 500.00 | 214 | 5 |
| 8039 | Mumbai | 1827 | 2026-08-17 to 2026-11-19 | 99.95% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 126.36 | 115.00 | 500.00 | 29 | 147 |
| 11606 | Borivali East, Mumbai - IITM | 4033 | 2026-05-20 to 2026-11-19 | 98.88% | 97.79% | 95.46% | 92.59% | 99.21% | 0.00% | 0.00% | 0.00% | 85.79 | 75.00 | 455.00 | 0 | 83 |
| 11611 | Malad West, Mumbai - IITM | 4032 | 2026-05-20 to 2026-11-19 | 98.66% | 96.30% | 95.86% | 99.26% | 99.88% | 0.00% | 0.00% | 0.00% | 67.31 | 54.00 | 500.00 | 3 | 84 |
| 12024 | Chakala-Andheri East, Mumbai - IITM | 4001 | 2026-05-20 to 2026-11-19 | 98.75% | 98.88% | 96.00% | 99.43% | 99.30% | 15.45% | 24.19% | 24.19% | 71.68 | 59.00 | 500.00 | 2 | 83 |
| 12039 | Khindipada-Bhandup West, Mumbai - IITM | 3987 | 2026-05-20 to 2026-11-19 | 95.31% | 98.82% | 95.13% | 97.52% | 99.47% | 87.26% | 87.71% | 0.00% | 63.37 | 54.00 | 500.00 | 2 | 83 |
| 12040 | Mulund West, Mumbai - MPCB | 3371 | 2026-05-26 to 2026-11-19 | 96.77% | 54.88% | 98.22% | 0.00% | 5.99% | 64.37% | 64.37% | 64.37% | 76.03 | 63.00 | 500.00 | 17 | 99 |
| 3409322 | Pimpleshwar Mandir, Thane - MPCB | 3093 | 2026-06-25 to 2026-11-19 | 81.47% | 90.27% | 80.47% | 88.04% | 81.83% | 7.92% | 17.59% | 88.75% | 87.26 | 84.00 | 234.00 | 0 | 83 |
| 3409323 | Worli, Mumbai - MPCB | 3951 | 2026-05-20 to 2026-11-19 | 80.54% | 94.63% | 98.25% | 99.54% | 99.67% | 97.19% | 79.09% | 99.95% | 87.40 | 79.00 | 500.00 | 0 | 83 |
| 3409328 | Bandra Kurla Complex, Mumbai - IITM | 3207 | 2026-05-20 to 2026-11-19 | 94.08% | 95.26% | 95.92% | 98.75% | 97.22% | 0.81% | 1.15% | 0.03% | 84.79 | 65.00 | 500.00 | 2 | 83 |
| 3409329 | Deonar, Mumbai - IITM | 3991 | 2026-05-20 to 2026-11-19 | 97.04% | 98.77% | 98.27% | 97.57% | 99.72% | 18.44% | 18.44% | 18.44% | 85.14 | 69.00 | 500.00 | 2 | 83 |
| 3409469 | Kasarvadavali, Thane - MPCB | 3987 | 2026-05-20 to 2026-11-19 | 97.89% | 98.52% | 90.92% | 98.57% | 99.27% | 99.92% | 99.95% | 99.95% | 88.09 | 83.00 | 500.00 | 0 | 83 |
| 3409472 | Upvan Fort, Thane - MPCB | 3881 | 2026-05-20 to 2026-11-19 | 98.81% | 98.38% | 94.77% | 97.09% | 94.15% | 93.53% | 80.26% | 99.79% | 77.73 | 70.00 | 500.00 | 1 | 83 |
| 3409476 | CBD Belapur, Belapur - MPCB | 3847 | 2026-05-20 to 2026-11-19 | 99.71% | 99.74% | 99.12% | 99.43% | 97.61% | 100.00% | 98.00% | 100.00% | 86.71 | 78.00 | 500.00 | 0 | 83 |
| 3409477 | Kopripada-Vashi, Navi Mumbai - MPCB | 3881 | 2026-05-20 to 2026-11-19 | 98.20% | 94.74% | 96.32% | 92.60% | 99.64% | 100.00% | 100.00% | 99.97% | 87.99 | 72.00 | 500.00 | 3 | 83 |
| 3409479 | Mindspace-Malad West, Mumbai - MPCB | 3409 | 2026-05-20 to 2026-11-19 | 98.36% | 98.42% | 98.74% | 99.35% | 99.09% | 99.97% | 97.48% | 99.91% | 69.08 | 58.00 | 500.00 | 5 | 148 |
| 3409482 | Bandra Kurla Complex, Mumbai - MPCB | 3639 | 2026-05-20 to 2026-11-19 | 98.54% | 98.54% | 95.96% | 97.44% | 94.56% | 86.97% | 99.92% | 99.95% | 88.23 | 72.50 | 500.00 | 1 | 109 |
| 3409483 | Chembur, Mumbai - MPCB | 3763 | 2026-05-20 to 2026-11-19 | 98.78% | 98.75% | 98.78% | 85.89% | 97.45% | 87.78% | 96.86% | 99.97% | 76.93 | 60.00 | 500.00 | 3 | 83 |
| 3409486 | Kherwadi_Bandra East, Mumbai - MPCB | 3957 | 2026-05-20 to 2026-11-19 | 99.44% | 99.60% | 99.77% | 96.87% | 98.89% | 100.00% | 100.00% | 99.70% | 82.00 | 67.00 | 500.00 | 2 | 83 |
| 3409487 | Sanpada, Navi Mumbai - MPCB | 4055 | 2026-05-20 to 2026-11-19 | 98.45% | 98.55% | 98.87% | 98.25% | 99.80% | 100.00% | 100.00% | 100.00% | 72.06 | 62.00 | 500.00 | 0 | 83 |
| 3409510 | Byculla, Mumbai - BMC | 4089 | 2026-05-20 to 2026-11-19 | 97.43% | 97.46% | 99.63% | 99.68% | 95.45% | 100.00% | 100.00% | 99.51% | 71.51 | 59.00 | 500.00 | 0 | 83 |
| 3409511 | Shivaji Nagar, Mumbai - BMC | 3854 | 2026-05-20 to 2026-11-19 | 99.04% | 96.94% | 95.56% | 98.03% | 98.50% | 97.07% | 95.33% | 95.30% | 83.18 | 70.00 | 500.00 | 2 | 83 |
| 3409512 | Kandivali West, Mumbai - BMC | 3851 | 2026-05-20 to 2026-11-19 | 99.30% | 96.70% | 94.68% | 97.71% | 98.13% | 99.09% | 98.83% | 99.38% | 71.02 | 61.00 | 500.00 | 2 | 83 |
| 3409513 | Sewri, Mumbai - BMC | 3709 | 2026-05-20 to 2026-11-19 | 97.28% | 96.23% | 82.91% | 84.28% | 80.86% | 93.07% | 89.32% | 97.52% | 82.76 | 69.00 | 500.00 | 2 | 83 |
| 3409514 | Ghatkopar, Mumbai - BMC | 3855 | 2026-05-20 to 2026-11-19 | 97.38% | 95.62% | 95.77% | 99.25% | 95.54% | 96.71% | 99.90% | 100.00% | 84.17 | 74.00 | 500.00 | 0 | 83 |

AQI statistics use nonmissing aqi_pm25. PM2.5 exceedance counts are measured values strictly above 500 µg/m³. This audit describes data quality and coverage; it does not by itself establish sensor failure.
