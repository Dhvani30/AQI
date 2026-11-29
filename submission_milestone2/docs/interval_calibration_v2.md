# India prediction interval recalibration v2

The GRU ensemble checkpoints and model weights were not changed. October 2–31, 2026 test windows were used to calibrate the residual quantiles in `intervals_v2.json`; therefore October is no longer held out for interval calibration. This does not change the model metrics or model evaluation. November 1–24 windows are disjoint by target hours and were used only to compare v1 and v2 coverage and decide which interval file the service loads. Because this choice uses November coverage, the selected November score is a selection result, not an untouched final estimate.

October calibration windows: **15,055**. November comparison windows: **18,645**. Both periods use the same three-seed ensemble, original band mapping, interval scale 1.0, and clipped 0–500 endpoints.

## November coverage by horizon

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

Each band cell reports `v1 / v2` coverage. Overall v1 coverage: **73.77%**; overall v2 coverage: **75.20%**; nominal target: 80%. The service should use **v2** because its November overall coverage is closer from 80%.

The November comparison selects between interval calibrations, so it should not be presented as an unbiased coverage estimate after this selection. `intervals.json` remains unchanged.
