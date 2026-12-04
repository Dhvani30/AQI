# India prediction interval calibration

The forecast service uses `intervals.json` (v1). Intervals use the three-seed GRU B delta ensemble. Quantiles were estimated from validation residuals only (prediction minus actual), by last-input AQI band and horizon. Bands with fewer than 300 validation windows were merged with an adjacent higher band; the high-end remainder merges with the preceding band. `interval_scale=1.0`. Test data was opened once as read-only X/Y memmaps, used only to measure coverage; no tuning was performed.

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

## Recalibration (v2)

The GRU ensemble checkpoints and model weights were not changed. October 2–31, 2026 test windows were used to calibrate the residual quantiles in `intervals_v2.json`; therefore October is no longer held out for interval calibration. This does not change the model metrics or model evaluation. November 1–24 windows are disjoint by target hours and were used only to compare v1 and v2 coverage and decide which interval file the service loads. Because this choice uses November coverage, the selected November score is a selection result, not an untouched final estimate.

October calibration windows: **15,055**. November comparison windows: **18,645**. Both periods use the same three-seed ensemble, original band mapping, interval scale 1.0, and clipped 0–500 endpoints.

### November coverage by horizon

| Horizon | 0-50 | 51-100 | 101-200 + >200 | Overall v1 | Overall v2 |
|---|---:|---:|---:|---:|---:|
| h1 | 67.8% / 73.0% (n=307) | 76.3% / 79.3% (n=4377) | 82.6% / 77.9% (n=13961) | 80.9% | 78.1% |
| h2 | 68.1% / 75.6% (n=307) | 73.2% / 78.8% (n=4377) | 80.1% / 75.3% (n=13961) | 78.3% | 76.1% |
| h3 | 67.8% / 75.6% (n=307) | 70.0% / 77.4% (n=4377) | 78.8% / 75.5% (n=13961) | 76.5% | 75.9% |
| h4 | 67.8% / 76.2% (n=307) | 69.2% / 76.6% (n=4377) | 77.8% / 74.6% (n=13961) | 75.6% | 75.1% |
| h5 | 63.2% / 76.5% (n=307) | 67.7% / 75.5% (n=4377) | 76.6% / 73.9% (n=13961) | 74.3% | 74.3% |
| h6 | 62.9% / 76.5% (n=307) | 65.2% / 74.5% (n=4377) | 76.4% / 73.4% (n=13961) | 73.5% | 73.7% |
| h7 | 60.9% / 76.2% (n=307) | 65.5% / 76.0% (n=4377) | 76.2% / 74.0% (n=13961) | 73.5% | 74.5% |
| h8 | 63.5% / 78.8% (n=307) | 64.5% / 75.6% (n=4377) | 76.5% / 74.4% (n=13961) | 73.5% | 74.8% |
| h9 | 64.8% / 78.8% (n=307) | 64.3% / 74.6% (n=4377) | 76.2% / 74.8% (n=13961) | 73.2% | 74.8% |
| h10 | 61.2% / 79.8% (n=307) | 64.1% / 75.1% (n=4377) | 76.2% / 74.7% (n=13961) | 73.1% | 74.8% |
| h11 | 59.9% / 74.9% (n=307) | 64.9% / 73.4% (n=4377) | 75.8% / 75.1% (n=13961) | 73.0% | 74.7% |
| h12 | 62.2% / 74.6% (n=307) | 64.4% / 74.8% (n=4377) | 75.7% / 75.6% (n=13961) | 72.8% | 75.4% |
| h13 | 59.0% / 75.9% (n=307) | 64.5% / 75.0% (n=4377) | 75.3% / 74.9% (n=13961) | 72.5% | 74.9% |
| h14 | 64.8% / 76.9% (n=307) | 63.4% / 75.0% (n=4377) | 75.1% / 74.6% (n=13961) | 72.1% | 74.7% |
| h15 | 62.2% / 77.2% (n=307) | 64.2% / 74.8% (n=4377) | 74.4% / 74.5% (n=13961) | 71.8% | 74.6% |
| h16 | 65.5% / 77.9% (n=307) | 64.1% / 75.6% (n=4377) | 74.5% / 74.7% (n=13961) | 71.9% | 74.9% |
| h17 | 64.2% / 81.8% (n=307) | 64.1% / 74.2% (n=4377) | 74.8% / 75.1% (n=13961) | 72.1% | 75.0% |
| h18 | 63.2% / 82.4% (n=307) | 65.0% / 74.9% (n=4377) | 75.2% / 75.5% (n=13961) | 72.6% | 75.5% |
| h19 | 64.8% / 83.1% (n=307) | 65.0% / 76.2% (n=4377) | 75.3% / 74.8% (n=13961) | 72.7% | 75.2% |
| h20 | 65.1% / 78.5% (n=307) | 65.8% / 76.0% (n=4377) | 75.5% / 75.4% (n=13961) | 73.1% | 75.6% |
| h21 | 64.5% / 80.1% (n=307) | 65.3% / 75.5% (n=4377) | 75.5% / 74.7% (n=13961) | 72.9% | 75.0% |
| h22 | 66.1% / 75.6% (n=307) | 65.8% / 76.9% (n=4377) | 75.0% / 74.6% (n=13961) | 72.7% | 75.2% |
| h23 | 66.4% / 75.6% (n=307) | 66.5% / 76.5% (n=4377) | 76.1% / 75.4% (n=13961) | 73.7% | 75.6% |
| h24 | 63.2% / 79.2% (n=307) | 67.3% / 76.2% (n=4377) | 76.7% / 76.1% (n=13961) | 74.3% | 76.2% |

Each band cell reports `v1 / v2` coverage. Overall v1 coverage: **73.77%**; overall v2 coverage: **75.20%**; nominal target: 80%. Although v2 is closer to 80% on this comparison, it was calibrated on October test data and selected using November comparison results. Neither period is an untouched evaluation after those choices, so v2 is exploratory and is **not active in the service**.

The November comparison selects between interval calibrations, so it should not be presented as an unbiased coverage estimate after this selection. `intervals.json` remains the active validation-calibrated interval; its measured test coverage is 74.98%, below the nominal 80%. Improving coverage requires a new calibration and an untouched subsequent evaluation period.
