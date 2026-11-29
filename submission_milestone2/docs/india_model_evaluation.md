# India final model evaluation

Model selection used validation data only. The B test arrays and metadata are opened once, below; no test values inform selection. AQI error is prediction minus actual. The mean horizon row is the arithmetic mean of the individual h1–h24 metrics. RMSE improvements are percentages relative to the named baseline.

- GRU validation RMSE by seed: 42: 23.3271, 43: 23.2900, 44: 23.2990; mean 23.3054, population standard deviation 0.0158.
- LSTM validation RMSE by seed: 42: 23.3339, 43: 23.3239, 44: 23.3481; mean 23.3353, population standard deviation 0.0099.

Mean-RMSE difference (GRU vs LSTM): 0.0300; maximum within-type seed spread (population SD): 0.0158.
Decision: **GRU** selected by lower mean validation RMSE.
Median validation seed for GRU: **44** (middle of the three seed RMSEs).

| Model | Validation RMSE by seed 42/43/44 | Mean | Seed SD | Mean inference seconds |
|---|---|---|---|---|
| GRU | 23.3271, 23.2900, 23.2990 | 23.3054 | 0.0158 | 2.61 |
| LSTM | 23.3339, 23.3239, 23.3481 | 23.3353 | 0.0099 | 1.85 |

## Final test results

Test split: B feature windows, with all input and target hours within 2026-10-02 through 2026-11-24 UTC. Ensemble predictions average the selected model type across seeds 42, 43, and 44. The separate single-seed result is the seed with median validation RMSE.

| Predictor | Horizon | MAE | RMSE | R² | Bias | RMSE Δ vs persistence | vs yesterday | vs blend |
|---|---|---|---|---|---|---|---|---|
| Ensemble | 1h | 9.604 | 17.317 | 0.929 | -0.234 | +12.86% | +60.96% | +12.86% |
| Ensemble | 3h | 17.885 | 30.349 | 0.792 | -1.196 | +22.17% | +33.38% | +22.17% |
| Ensemble | 6h | 21.570 | 34.485 | 0.721 | -2.163 | +30.47% | +21.15% | +21.15% |
| Ensemble | 12h | 24.283 | 38.313 | 0.660 | -1.788 | +32.17% | +12.25% | +12.25% |
| Ensemble | 24h | 25.755 | 40.278 | 0.628 | -2.156 | +8.50% | +8.50% | +8.50% |
| Ensemble | Mean h1–h24 | 22.909 | 36.737 | 0.686 | -1.795 | +26.99% | +17.92% | +14.32% |
| Median seed 44 | 1h | 9.741 | 17.430 | 0.928 | 0.066 | +12.29% | +60.71% | +12.29% |
| Median seed 44 | 3h | 18.095 | 30.566 | 0.789 | -1.045 | +21.61% | +32.90% | +21.61% |
| Median seed 44 | 6h | 21.808 | 34.829 | 0.715 | -1.886 | +29.78% | +20.36% | +20.36% |
| Median seed 44 | 12h | 24.567 | 38.814 | 0.651 | -2.260 | +31.29% | +11.10% | +11.10% |
| Median seed 44 | 24h | 25.865 | 40.443 | 0.625 | -2.708 | +8.12% | +8.12% | +8.12% |
| Median seed 44 | Mean h1–h24 | 23.094 | 37.050 | 0.681 | -2.143 | +26.37% | +17.22% | +13.59% |
| Persistence | 1h | 11.041 | 19.873 | 0.906 | -0.788 | — | — | — |
| Persistence | 3h | 22.768 | 38.994 | 0.657 | -0.610 | — | — | — |
| Persistence | 6h | 31.182 | 49.598 | 0.423 | -0.407 | — | — | — |
| Persistence | 12h | 36.305 | 56.487 | 0.260 | -0.809 | — | — | — |
| Persistence | 24h | 27.366 | 44.019 | 0.556 | -0.791 | — | — | — |
| Persistence | Mean h1–h24 | 31.964 | 50.318 | 0.404 | -0.891 | — | — | — |
| Same-hour-yesterday | 1h | 27.380 | 44.358 | 0.533 | -1.091 | — | — | — |
| Same-hour-yesterday | 3h | 27.771 | 45.553 | 0.532 | -1.355 | — | — | — |
| Same-hour-yesterday | 6h | 27.152 | 43.733 | 0.551 | -1.334 | — | — | — |
| Same-hour-yesterday | 12h | 27.194 | 43.661 | 0.558 | -1.058 | — | — | — |
| Same-hour-yesterday | 24h | 27.366 | 44.019 | 0.556 | -0.791 | — | — | — |
| Same-hour-yesterday | Mean h1–h24 | 27.546 | 44.757 | 0.543 | -1.029 | — | — | — |
| Blend | 1h | 11.041 | 19.873 | 0.906 | -0.788 | — | — | — |
| Blend | 3h | 22.768 | 38.994 | 0.657 | -0.610 | — | — | — |
| Blend | 6h | 27.152 | 43.733 | 0.551 | -1.334 | — | — | — |
| Blend | 12h | 27.194 | 43.661 | 0.558 | -1.058 | — | — | — |
| Blend | 24h | 27.366 | 44.019 | 0.556 | -0.791 | — | — | — |
| Blend | Mean h1–h24 | 26.260 | 42.875 | 0.575 | -0.972 | — | — | — |

### By month

| Month (first target timestamp) | MAE | RMSE | Bias |
|---|---|---|---|
| 2026-10 | 20.014 | 29.797 | -0.441 |
| 2026-11 | 25.372 | 41.734 | -2.948 |

### Mumbai versus Delhi

| City | Stations | Windows | MAE | RMSE |
|---|---|---|---|---|
| Mumbai | 13 | 842 | 16.240 | 23.645 |
| Delhi | 21 | 1978 | 42.332 | 63.070 |

### 10 highest-error stations

Ranked by RMSE over all station-window-horizon residuals. For stations above RMSE 60, spike impact is assessed by removing the largest 1% of absolute residuals; a drop below 60 means those largest errors account for the threshold exceedance.

| Station ID | Station | City | Windows | MAE | RMSE | RMSE > 60 / spike check |
|---|---|---|---|---|---|---|
| 6003651 | SVNIT Surat | Unknown | 27 | 85.888 | 117.031 | >60; top 1% errors account for 10.9% squared error; RMSE without them 111.10 |
| 7833 | Ganga Nagar, Meerut - UPPCB | Meerut | 57 | 55.757 | 93.527 | >60; top 1% errors account for 13.9% squared error; RMSE without them 87.23 |
| 229985 | D M Colony, Bihar Sharif - BSPCB | Bihar Sharif | 1 | 43.204 | 91.086 | >60; top 1% errors account for 79.4% squared error; RMSE without them 42.23 |
| 6938 | Vivek Vihar, Delhi - DPCC | Delhi | 69 | 56.381 | 85.632 | >60; top 1% errors account for 12.8% squared error; RMSE without them 80.40 |
| 3409376 | Central Academy for SFS, Byrnihat - PCBA | Byrnihat | 15 | 40.489 | 81.989 | >60; top 1% errors account for 15.8% squared error; RMSE without them 75.66 |
| 10486 | Mundka, Delhi - DPCC | Delhi | 114 | 55.665 | 81.434 | >60; top 1% errors account for 12.8% squared error; RMSE without them 76.43 |
| 6254663 | JNU, Delhi - DPCC | Delhi | 108 | 53.123 | 78.807 | >60; top 1% errors account for 16.2% squared error; RMSE without them 72.51 |
| 50 | Punjabi Bagh, Delhi - DPCC | Delhi | 58 | 47.628 | 73.246 | >60; top 1% errors account for 16.4% squared error; RMSE without them 67.29 |
| 10831 | Rohini, Delhi - DPCC | Delhi | 126 | 49.323 | 73.006 | >60; top 1% errors account for 12.8% squared error; RMSE without them 68.53 |
| 17 | R K Puram, Delhi - DPCC | Delhi | 89 | 47.331 | 72.391 | >60; top 1% errors account for 15.7% squared error; RMSE without them 66.80 |

### Plots

- Test MAE by horizon: `ml/outputs/plots/india_test_mae_by_horizon.png`
- Actual vs predicted for selected stations: `ml/outputs/plots/india_test_actual_vs_predicted_stations.png`
- Ensemble residual histogram: `ml/outputs/plots/india_test_residual_histogram.png`

## Plain baseline verdict by horizon

The 3-seed ensemble beats each of the three baselines at a horizon only when its test RMSE is lower. See the RMSE improvement columns above; positive values are wins, negative values are losses.

| Horizon | Beats all baselines? | Baselines beaten |
|---|---|---|
| 1h | Yes | Persistence, Yesterday, Blend |
| 3h | Yes | Persistence, Yesterday, Blend |
| 6h | Yes | Persistence, Yesterday, Blend |
| 12h | Yes | Persistence, Yesterday, Blend |
| 24h | Yes | Persistence, Yesterday, Blend |

## Limitations

- Only one winter training season.
- Monsoon validation versus post-monsoon test.
- Spiky station errors.
- Uses only the station's own recent history.
- Does not use weather forecasts.
