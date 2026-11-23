# EDA findings

Computed from data/processed/train_clean.csv and data/processed/live_clean.csv. AQI in training plots/findings is aqi_pm25; live AQI is the app's aqi field. Timestamps are interpreted in UTC.

1. Training contains 114,138 rows and 32 stations; 107,156 rows have usable PM2.5 AQI.
2. The strongest absolute pairwise Pearson correlations with PM2.5 AQI are pm25: r=0.955 (n=107156); pm10: r=0.721 (n=102491); no2: r=0.275 (n=100861). These are associations in available paired rows.
3. The highest average AQI hour is 19:00 UTC (mean 85.9) across 4,053 available readings.
4. Highest mean AQI station: 8039 (mean 120.3, n=1,797); lowest: 6956 (mean 62.9, n=2,079).
5. Monthly means range from 58.2 in 2026-08 to 134.9 in 2026-11; this is a descriptive comparison across the observed months, not a long-term seasonal estimate. Monthly usable AQI counts: 2026-05 n=7235, 2026-06 n=15493, 2026-07 n=17707, 2026-08 n=17574, 2026-09 n=19241, 2026-10 n=17249, 2026-11 n=12657.
6. AQI and wind_speed correlation: r=0.115 (n=72199); AQI and humidity correlation: r=-0.090 (n=69532). Correlations do not establish weather effects or causation.
7. The live set has 27 rows and 23 distinct locations/coordinate records, with 27 usable AQI readings; comparisons are descriptive because the live set is small.
8. Traffic is excluded from training analysis because the OpenAQ training source has no traffic field; live traffic values are not used to infer a training relationship.

## Known limitation

The chronological test window (2026-10-28 through 2026-11-18) is post-monsoon and has much higher AQI than the training period, so test metrics reflect a distribution shift. Measured split means are documented in docs/ml_preprocessing.md.

## Plot files

All plots are saved as PNG under ml/outputs/plots/.
