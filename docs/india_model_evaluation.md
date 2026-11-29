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

## Validation comparison

Validation windows only; no test arrays or test metadata were opened. Predictions were made in batches of 2,048. AQI errors are prediction minus actual. The `Mean h1–h24` row is the arithmetic mean of the 24 horizon-specific metric values. Improvement percentages are reductions in RMSE; positive values indicate lower RMSE than the comparator.

### Feature set A

| Method | Horizon | MAE | RMSE | R² | Bias | Best baseline | RMSE improvement vs persistence | RMSE improvement vs best baseline |
|---|---|---|---|---|---|---|---|---|
| GRU | 1h | 7.875 | 14.216 | 0.853 | -0.582 | Persistence | +9.09% | +9.09% |
| GRU | 3h | 12.637 | 19.578 | 0.715 | -1.950 | Persistence | +17.72% | +17.72% |
| GRU | 6h | 14.706 | 22.859 | 0.618 | -2.327 | Persistence | +20.20% | +20.20% |
| GRU | 12h | 16.187 | 24.651 | 0.555 | -1.478 | Same-hour-yesterday | +23.43% | +15.57% |
| GRU | 24h | 17.274 | 26.286 | 0.501 | -2.017 | Persistence | +11.52% | +11.52% |
| GRU | Mean h1–h24 | 15.379 | 23.602 | 0.590 | -1.475 | Blend | +20.43% | +15.51% |
| LSTM | 1h | 7.880 | 14.333 | 0.850 | 0.077 | Persistence | +8.34% | +8.34% |
| LSTM | 3h | 12.660 | 19.584 | 0.715 | -0.946 | Persistence | +17.69% | +17.69% |
| LSTM | 6h | 14.727 | 22.832 | 0.619 | -1.813 | Persistence | +20.30% | +20.30% |
| LSTM | 12h | 16.181 | 24.676 | 0.554 | -2.143 | Same-hour-yesterday | +23.35% | +15.48% |
| LSTM | 24h | 17.219 | 26.283 | 0.501 | -1.586 | Persistence | +11.54% | +11.54% |
| LSTM | Mean h1–h24 | 15.368 | 23.617 | 0.590 | -1.759 | Blend | +20.38% | +15.46% |
| Persistence | 1h | 8.180 | 15.638 | 0.822 | -0.514 | — | — | — |
| Persistence | 3h | 14.341 | 23.793 | 0.580 | -0.183 | — | — | — |
| Persistence | 6h | 17.989 | 28.646 | 0.400 | -0.290 | — | — | — |
| Persistence | 12h | 20.904 | 32.192 | 0.241 | -0.356 | — | — | — |
| Persistence | 24h | 18.898 | 29.710 | 0.362 | -0.472 | — | — | — |
| Persistence | Mean h1–h24 | 18.804 | 29.663 | 0.353 | -0.328 | — | — | — |
| Same-hour-yesterday | 1h | 18.725 | 29.141 | 0.382 | -1.185 | — | — | — |
| Same-hour-yesterday | 3h | 18.573 | 28.404 | 0.401 | -1.076 | — | — | — |
| Same-hour-yesterday | 6h | 18.698 | 29.237 | 0.375 | -0.976 | — | — | — |
| Same-hour-yesterday | 12h | 18.724 | 29.196 | 0.376 | -0.792 | — | — | — |
| Same-hour-yesterday | 24h | 18.898 | 29.710 | 0.362 | -0.472 | — | — | — |
| Same-hour-yesterday | Mean h1–h24 | 18.686 | 28.841 | 0.388 | -0.764 | — | — | — |
| Blend | 1h | 8.180 | 15.638 | 0.822 | -0.514 | — | — | — |
| Blend | 3h | 14.341 | 23.793 | 0.580 | -0.183 | — | — | — |
| Blend | 6h | 18.698 | 29.237 | 0.375 | -0.976 | — | — | — |
| Blend | 12h | 18.724 | 29.196 | 0.376 | -0.792 | — | — | — |
| Blend | 24h | 18.898 | 29.710 | 0.362 | -0.472 | — | — | — |
| Blend | Mean h1–h24 | 17.799 | 27.936 | 0.426 | -0.668 | — | — | — |

### Feature set B

| Method | Horizon | MAE | RMSE | R² | Bias | Best baseline | RMSE improvement vs persistence | RMSE improvement vs best baseline |
|---|---|---|---|---|---|---|---|---|
| GRU | 1h | 7.776 | 14.341 | 0.843 | -0.678 | Persistence | +10.03% | +10.03% |
| GRU | 3h | 12.440 | 19.144 | 0.712 | -0.395 | Persistence | +19.60% | +19.60% |
| GRU | 6h | 14.610 | 22.478 | 0.614 | -0.826 | Persistence | +22.28% | +22.28% |
| GRU | 12h | 16.105 | 24.439 | 0.544 | -1.051 | Same-hour-yesterday | +24.43% | +15.99% |
| GRU | 24h | 17.102 | 25.968 | 0.488 | -1.909 | Persistence | +11.91% | +11.91% |
| GRU | Mean h1–h24 | 15.239 | 23.327 | 0.580 | -1.054 | Blend | +21.45% | +15.90% |
| LSTM | 1h | 7.834 | 14.399 | 0.842 | -0.856 | Persistence | +9.66% | +9.66% |
| LSTM | 3h | 12.454 | 19.098 | 0.714 | -0.812 | Persistence | +19.79% | +19.79% |
| LSTM | 6h | 14.587 | 22.505 | 0.613 | -1.378 | Persistence | +22.18% | +22.18% |
| LSTM | 12h | 16.134 | 24.465 | 0.543 | -1.731 | Same-hour-yesterday | +24.35% | +15.90% |
| LSTM | 24h | 17.143 | 25.996 | 0.487 | -2.242 | Persistence | +11.81% | +11.81% |
| LSTM | Mean h1–h24 | 15.251 | 23.334 | 0.579 | -1.532 | Blend | +21.43% | +15.87% |
| Persistence | 1h | 8.254 | 15.940 | 0.807 | -0.617 | — | — | — |
| Persistence | 3h | 14.459 | 23.810 | 0.555 | -0.112 | — | — | — |
| Persistence | 6h | 18.251 | 28.920 | 0.361 | -0.250 | — | — | — |
| Persistence | 12h | 21.125 | 32.341 | 0.201 | -0.313 | — | — | — |
| Persistence | 24h | 18.942 | 29.477 | 0.340 | -0.399 | — | — | — |
| Persistence | Mean h1–h24 | 18.966 | 29.698 | 0.318 | -0.263 | — | — | — |
| Same-hour-yesterday | 1h | 18.702 | 28.900 | 0.364 | -1.143 | — | — | — |
| Same-hour-yesterday | 3h | 18.534 | 28.095 | 0.380 | -1.014 | — | — | — |
| Same-hour-yesterday | 6h | 18.718 | 29.022 | 0.357 | -0.909 | — | — | — |
| Same-hour-yesterday | 12h | 18.781 | 29.090 | 0.354 | -0.764 | — | — | — |
| Same-hour-yesterday | 24h | 18.942 | 29.477 | 0.340 | -0.399 | — | — | — |
| Same-hour-yesterday | Mean h1–h24 | 18.688 | 28.604 | 0.368 | -0.715 | — | — | — |
| Blend | 1h | 8.254 | 15.940 | 0.807 | -0.617 | — | — | — |
| Blend | 3h | 14.459 | 23.810 | 0.555 | -0.112 | — | — | — |
| Blend | 6h | 18.718 | 29.022 | 0.357 | -0.909 | — | — | — |
| Blend | 12h | 18.781 | 29.090 | 0.354 | -0.764 | — | — | — |
| Blend | 24h | 18.942 | 29.477 | 0.340 | -0.399 | — | — | — |
| Blend | Mean h1–h24 | 17.819 | 27.736 | 0.406 | -0.628 | — | — | — |

### Best model versus best baseline by horizon

The breakdown model is **GRU (B)**, selected as the model with the lowest mean h1–h24 RMSE among the four checkpoints (each evaluated on its own feature-set validation windows).

| Horizon | GRU (B) RMSE | Best baseline RMSE | Model beats baseline? |
|---|---|---|---|
| 1h | 14.341 | 15.940 | Yes |
| 3h | 19.144 | 23.810 | Yes |
| 6h | 22.478 | 28.920 | Yes |
| 12h | 24.439 | 29.090 | Yes |
| 24h | 25.968 | 29.477 | Yes |

### Best-model breakdown

Monthly groups use each window's first target timestamp; station error aggregates all 24 target horizons. Highest-error stations are ranked by mean absolute error over their windows and horizons.

#### Jul–Sep 2026

| Month (first target) | Windows | MAE | RMSE |
|---|---|---|---|
| 2026-07 | 14901 | 14.674 | 23.263 |
| 2026-08 | 9391 | 14.502 | 22.041 |
| 2026-09 | 17708 | 16.105 | 24.033 |

#### 10 stations with the most windows

| Station ID | City | Windows | MAE | RMSE |
|---|---|---|---|---|
| 6125489 | Unknown | 340 | 22.025 | 29.531 |
| 6250953 | Malappuram | 340 | 20.186 | 26.424 |
| 6145551 | Unknown | 339 | 18.662 | 24.835 |
| 4712609 | Unknown | 335 | 21.005 | 28.853 |
| 6105800 | Unknown | 331 | 15.567 | 20.724 |
| 6206921 | Unknown | 330 | 13.166 | 17.674 |
| 6203210 | Unknown | 325 | 20.343 | 26.561 |
| 4663956 | Unknown | 320 | 18.121 | 24.896 |
| 6231999 | Unknown | 305 | 21.007 | 27.538 |
| 6401376 | Unknown | 286 | 22.753 | 30.445 |

#### 10 stations with the highest MAE

| Station ID | City | Windows | MAE | RMSE |
|---|---|---|---|---|
| 270721 | Bhagalpur | 48 | 55.796 | 92.623 |
| 12046 | Chennai | 50 | 46.320 | 94.742 |
| 10908 | Faridabad | 125 | 37.325 | 55.799 |
| 301391 | Samastipur | 1 | 36.343 | 43.329 |
| 6290075 | Byrnihat | 10 | 36.137 | 43.816 |
| 5559 | Gaya | 22 | 32.502 | 42.853 |
| 10900 | Gurugram | 52 | 31.961 | 55.812 |
| 270724 | Gaya | 9 | 31.731 | 45.674 |
| 6311325 | Meerut | 92 | 30.997 | 54.796 |
| 3409409 | Kashipur | 1 | 30.511 | 33.211 |

#### Mumbai versus Delhi

| City | Stations | Windows | MAE | RMSE |
|---|---|---|---|---|
| Mumbai | 13 | 1147 | 10.240 | 14.767 |
| Delhi | 21 | 2318 | 22.818 | 30.158 |

### Plots

- MAE by horizon: `ml/outputs/plots/india_val_mae_by_horizon.png`
- Best-model residual histogram: `ml/outputs/plots/india_val_best_residual_histogram.png`
