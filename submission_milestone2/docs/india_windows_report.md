# India forecasting windows report

Input: `data\india\clean` (584 station parquet files). Windows with any missing required input or target values were discarded; no values were filled.
Input/target lengths: 24 / 24 hours. Arrays are raw float32 and are not scaled.

## Split windows and coverage

| Feature set | Split | Candidate windows | Saved windows | Stations | Cities | Mean target AQI | B loss vs A |
|---|---|---:|---:|---:|---:|---:|---:|
| A | train | 550,041 | 300,000 | 554 | 288 | 108.583 | — |
| A | val | 54,538 | 54,538 | 524 | 267 | 84.644 | — |
| A | test | 44,806 | 44,806 | 533 | 272 | 136.851 | — |
| B | train | 479,052 | 300,000 | 521 | 277 | 108.150 | 12.91% |
| B | val | 42,000 | 42,000 | 425 | 224 | 83.966 | 22.99% |
| B | test | 34,512 | 34,512 | 413 | 224 | 136.324 | 22.97% |

Candidate counts are complete, stride-aligned windows before caps. B loss is (A candidates − B candidates) / A candidates, before caps; it measures windows lost because temperature or humidity is missing.

## Windows by first target month

### Feature set A

| Split | Month (UTC) | Windows |
|---|---|---:|
| train | 2025-02 | 10,522 |
| train | 2025-03 | 34,460 |
| train | 2025-04 | 18,502 |
| train | 2025-05 | 19,433 |
| train | 2025-06 | 12,175 |
| train | 2025-07 | 23,178 |
| train | 2025-08 | 20,514 |
| train | 2025-09 | 19,592 |
| train | 2025-10 | 22,832 |
| train | 2025-11 | 17,008 |
| train | 2025-12 | 19,623 |
| train | 2026-01 | 16,446 |
| train | 2026-02 | 10,919 |
| train | 2026-03 | 19,614 |
| train | 2026-04 | 11,749 |
| train | 2026-05 | 14,076 |
| train | 2026-06 | 9,357 |
| val | 2026-07 | 18,466 |
| val | 2026-08 | 12,193 |
| val | 2026-09 | 23,879 |
| test | 2026-10 | 20,425 |
| test | 2026-11 | 24,381 |
### Feature set B

| Split | Month (UTC) | Windows |
|---|---|---:|
| train | 2025-02 | 10,880 |
| train | 2025-03 | 35,524 |
| train | 2025-04 | 19,086 |
| train | 2025-05 | 20,243 |
| train | 2025-06 | 12,791 |
| train | 2025-07 | 23,286 |
| train | 2025-08 | 19,416 |
| train | 2025-09 | 19,409 |
| train | 2025-10 | 21,922 |
| train | 2025-11 | 16,443 |
| train | 2025-12 | 18,776 |
| train | 2026-01 | 15,952 |
| train | 2026-02 | 11,070 |
| train | 2026-03 | 19,568 |
| train | 2026-04 | 11,887 |
| train | 2026-05 | 14,270 |
| train | 2026-06 | 9,477 |
| val | 2026-07 | 14,901 |
| val | 2026-08 | 9,391 |
| val | 2026-09 | 17,708 |
| test | 2026-10 | 15,867 |
| test | 2026-11 | 18,645 |

## Split date bounds

All 24 input hours and all 24 target hours must be inside the split, inclusive in UTC.

- train: 2025-02-01T00:00:00+00:00 through 2026-06-30T23:00:00+00:00; stride 3; cap 300,000.
- val: 2026-07-02T00:00:00+00:00 through 2026-09-30T23:00:00+00:00; stride 6; cap 60,000.
- test: 2026-10-02T00:00:00+00:00 through 2026-11-24T23:00:00+00:00; stride 6; cap 100,000.

When a candidate split exceeded its cap, each station received an equal quota with unused quota redistributed to stations with remaining candidates. Sampling within station used the configured seed.

Scaler statistics are in `ml\outputs\india_scalers.json` and were calculated from retained training windows only. `last_input_aqi` is stored in each metadata file; delta targets are future AQI minus that value.
