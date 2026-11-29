# India prediction interval calibration

Intervals use the three-seed GRU B delta ensemble. Quantiles were estimated from validation residuals only (prediction minus actual), by last-input AQI band and horizon. Bands with fewer than 300 validation windows were merged with an adjacent higher band; the high-end remainder merges with the preceding band. `interval_scale=1.0`. Test data was opened once as read-only X/Y memmaps, used only to measure coverage; no tuning was performed.

Nominal interval coverage is 80%. Coverage is the fraction of actual AQI values inside the clipped 10th/90th residual-quantile interval.

## Test coverage by horizon and last-input AQI band

| Horizon | 0-50 | 51-100 | 101-200 + >200 | Overall |
|---|---:|---:|---:|---:|
| h1 | 71.3% (n=844) | 77.0% (n=10636) | 83.4% (n=23032) | 81.1% (n=34512) |
| h2 | 70.1% (n=844) | 74.0% (n=10636) | 81.8% (n=23032) | 79.1% (n=34512) |
| h3 | 67.7% (n=844) | 72.0% (n=10636) | 80.3% (n=23032) | 77.5% (n=34512) |
| h4 | 65.8% (n=844) | 71.1% (n=10636) | 79.6% (n=23032) | 76.6% (n=34512) |
| h5 | 62.9% (n=844) | 70.8% (n=10636) | 78.8% (n=23032) | 75.9% (n=34512) |
| h6 | 64.6% (n=844) | 68.9% (n=10636) | 78.6% (n=23032) | 75.2% (n=34512) |
| h7 | 63.0% (n=844) | 68.3% (n=10636) | 78.2% (n=23032) | 74.8% (n=34512) |
| h8 | 65.0% (n=844) | 67.5% (n=10636) | 78.5% (n=23032) | 74.7% (n=34512) |
| h9 | 63.6% (n=844) | 67.6% (n=10636) | 77.9% (n=23032) | 74.4% (n=34512) |
| h10 | 62.8% (n=844) | 67.6% (n=10636) | 77.8% (n=23032) | 74.3% (n=34512) |
| h11 | 63.6% (n=844) | 68.9% (n=10636) | 77.3% (n=23032) | 74.3% (n=34512) |
| h12 | 64.1% (n=844) | 68.2% (n=10636) | 77.1% (n=23032) | 74.0% (n=34512) |
| h13 | 62.8% (n=844) | 68.1% (n=10636) | 76.9% (n=23032) | 73.8% (n=34512) |
| h14 | 64.8% (n=844) | 66.9% (n=10636) | 76.8% (n=23032) | 73.5% (n=34512) |
| h15 | 62.6% (n=844) | 68.1% (n=10636) | 76.2% (n=23032) | 73.4% (n=34512) |
| h16 | 63.7% (n=844) | 67.8% (n=10636) | 76.4% (n=23032) | 73.4% (n=34512) |
| h17 | 64.0% (n=844) | 68.5% (n=10636) | 76.4% (n=23032) | 73.7% (n=34512) |
| h18 | 62.3% (n=844) | 68.6% (n=10636) | 76.7% (n=23032) | 73.8% (n=34512) |
| h19 | 60.8% (n=844) | 68.5% (n=10636) | 76.8% (n=23032) | 73.9% (n=34512) |
| h20 | 62.1% (n=844) | 68.4% (n=10636) | 77.1% (n=23032) | 74.0% (n=34512) |
| h21 | 62.1% (n=844) | 68.6% (n=10636) | 77.2% (n=23032) | 74.2% (n=34512) |
| h22 | 64.1% (n=844) | 68.7% (n=10636) | 76.9% (n=23032) | 74.1% (n=34512) |
| h23 | 66.0% (n=844) | 69.5% (n=10636) | 77.4% (n=23032) | 74.7% (n=34512) |
| h24 | 61.1% (n=844) | 69.8% (n=10636) | 77.8% (n=23032) | 75.0% (n=34512) |

Overall test coverage across all horizons: **74.98%** (nominal 80%). This is clearly below 80%; the interval is under-covering on this test period.

Calibration is based on validation conditions and may not transfer to the post-monsoon test period.
