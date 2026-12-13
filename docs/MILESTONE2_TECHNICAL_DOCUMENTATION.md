# Milestone 2 technical documentation

## Overview and architecture

Milestone 2 adds India-specific hourly forecasting, health guidance, spatial AQI estimation, route exposure, and a file-based model registry to the existing FastAPI application.

```mermaid
flowchart LR
  O[OpenAQ archive and v3 API] --> D[Download and aggregate]
  D --> C[Clean hourly station parquet]
  C --> W[Complete 24+24 h windows]
  W --> M[GRU ensemble: 3 seeds]
  M --> R[Registry champion v001]
  R --> F[Forecast API and health intervals]
  C --> S[IDW observed spatial estimate]
  F --> X[Route segments and exposure]
  S --> X
  U[Client] --> A[FastAPI]
  A --> F
  A --> S
  A --> X
```

The API loads the champion package at startup. Forecast inputs come from either cleaned parquet archive files or OpenAQ live hourly observations. Spatial estimates use available station AQI at the requested hour. Route exposure requests prefer traffic-aware alternatives from TomTom, fall back to non-traffic-aware OSRM routes if needed, then sample AQI along route segments.

## Data sources and preparation

The offline archive was obtained from OpenAQ v3 and aggregated to hourly observations. The cleaned project data contains 584 stations from February 2025 through November 2026. A verified rebuild of the 759 available location shards produced 6,745,409 rows across 641 stations, versus 6,515,509 rows/622 stations in the existing aggregate. The rebuilt data is staged only; cleaning, windows, scalers, and model artifacts still correspond to the existing aggregate. The API also has a live OpenAQ v3 path; this depends on an API key in `backend/.env` and the API's rate limits. The legacy current AQI and environmental-combined Milestone 1 endpoints continue to use their existing providers.

Cleaning rules and station exclusions are documented in [india_cleaning_report.md](india_cleaning_report.md). The pipeline removes pre-February 2025 rows, drops `wind_speed`, converts invalid pollutant/environment values to null, removes exact stuck PM2.5 runs of 48 or more hourly readings, excludes stations by the documented sequential thresholds, and reindexes retained stations hourly. Missing observations remain missing; they are not interpolated or filled.

## Features, targets, and splits

Each example uses 24 contiguous hourly inputs and predicts the next 24 hours. Set A inputs are `aqi_pm25`, `hour_sin`, `hour_cos`, `month_sin`, and `month_cos`. Set B adds `temperature` and `humidity`. The final forecast uses B when weather inputs exist and set A as a fallback when they do not. Although PM2.5, PM10, NO2, O3, and CO observations are retained/displayed elsewhere, they are not training inputs: the aggregate does not retain per-reading units, so mixing pollutant values across sensors is not yet safe.

The target is the future AQI minus the last input AQI (delta). Predictions add the last observed AQI back after inference. The window arrays are not pre-scaled; scalers were computed from train windows.

The selected GRU-B training configuration uses two layers, 64 hidden units, dropout 0.2, batch size 256, Adam at learning rate 0.001, Huber loss, gradient clipping at norm 1.0, and a maximum of 30 epochs. Reduce-on-plateau uses factor 0.5 and patience 2; early stopping triggers after five unimproved validation-loss epochs. Seeds 42, 43, and 44 are averaged for the champion. Training scalers are fitted from training windows only.

| Split | UTC dates | Stride | Cap |
|---|---|---:|---:|
| Train | 2025-02-01 to 2026-06-30 | 3 h | 300,000 |
| Validation | 2026-07-02 to 2026-09-30 | 6 h | 60,000 |
| Test | 2026-10-02 to 2026-11-24 | 6 h | 100,000 |

There is a 24-hour gap before validation and test. A window is retained only if all required input and target values are present and inside its split.

## Model and evaluation

The selected architecture is a two-layer GRU with 64 hidden units, dropout 0.2, and 24 output steps. Three seeds (42, 43, 44) are averaged for inference. A separate GRU set-A seed-42 checkpoint handles stations missing temperature or humidity. Validation selected GRU: mean RMSE 23.305 AQI (seed SD 0.0158); LSTM comparison mean RMSE 23.335 (SD 0.0099). The 0.0300 difference exceeded the maximum within-model seed SD of 0.0158, so GRU was selected.

Final test results (all 24-h aggregate means or listed horizons) are from [india_model_evaluation.md](india_model_evaluation.md):

| Predictor | Horizon | MAE | RMSE | R² | Bias |
|---|---:|---:|---:|---:|---:|
| Three-seed ensemble | 1 h | 9.604 | 17.317 | 0.929 | -0.234 |
| Three-seed ensemble | 3 h | 17.885 | 30.349 | 0.792 | -1.196 |
| Three-seed ensemble | 6 h | 21.570 | 34.485 | 0.721 | -2.163 |
| Three-seed ensemble | 12 h | 24.283 | 38.313 | 0.660 | -1.788 |
| Three-seed ensemble | 24 h | 25.755 | 40.278 | 0.628 | -2.156 |
| Three-seed ensemble | Mean h1–h24 | 22.909 | 36.737 | 0.686 | -1.795 |

The ensemble beats persistence, same-hour-yesterday, and blend in RMSE at each reported horizon on this test set. Delhi test breakdown was MAE 42.332 and RMSE 63.070 across 1,978 windows; city and station errors vary substantially. The test split covers one post-monsoon season, not multiple years.

Plots: [test MAE by horizon](../ml/outputs/plots/india_test_mae_by_horizon.png), [actual versus predicted](../ml/outputs/plots/india_test_actual_vs_predicted_stations.png), and [residual histogram](../ml/outputs/plots/india_test_residual_histogram.png).

## Prediction intervals

The service uses residual 10th/90th percentile intervals (nominal 80%), by forecast horizon and last-input AQI band. The original validation calibration reached 74.98% overall test coverage. A later v2 calibration used October test data and was compared on disjoint November windows; November coverage changed from 73.77% (v1) to 75.20% (v2), so v2 is selected by the recorded closer-to-80% comparison. Because November selected between versions, 75.20% is not an untouched final estimate. Details: [interval_calibration.md](interval_calibration.md) and [Recalibration (v2)](interval_calibration.md#recalibration-v2).

## Spatial interpolation

`GET /api/aqi/estimate` uses IDW, selected over ordinary kriging by training-CV RMSE. Training CV was 24.938 AQI RMSE for IDW and 25.523 for kriging; test RMSE was 37.425 versus 38.210. The API uses available stations within its coverage checks and returns `no_estimate` when coverage is inadequate. Confidence labels describe distance/coverage, not calibrated uncertainty. See [IDW vs Kriging comparison](spatial_estimation.md#idw-vs-kriging-comparison).

## Route exposure

`POST /api/route/exposure` compares routes using roughly 500 m segments. Segment AQI is obtained from forecast values where usable and observed fallback otherwise; segments without sufficient station coverage are marked `no_data` and reduce coverage. It reports time-weighted mean AQI, peak, minutes above 100 and 150, coverage, provider, and recommendation reason. The lower-AQI option is recommended only when coverage is at least 70%, its mean AQI is at least 5% below the fastest route, and it adds no more than 20% travel time; otherwise the fastest route is recommended. AQI-minutes are a route comparison metric, not a personal dose estimate. See [route_estimator.md](route_estimator.md).

## API reference

Interactive schema: `http://127.0.0.1:8008/docs`.

### `GET /api/forecast/aqi`

Example: `GET /api/forecast/aqi?lat=19.076&lon=72.8777&hours=1&as_of=2026-11-20T08:00:00Z`.

Returns a location, source, champion version, station list, observed values, confidence, and hourly forecast points. Each point includes `timestamp`, `hour_ahead`, integer `aqi`, `lower`, `upper`, category, and public/sensitive-group guidance. Archive mode is selected when `as_of` is provided; otherwise live mode is used.

Observed example from that request: `model_version=v001`, first point `2026-11-20T09:00:00+00:00`, AQI 115, interval 101–130, category “Unhealthy for Sensitive Groups.”

### `GET /api/aqi/estimate`

Example: `GET /api/aqi/estimate?lat=19.076&lon=72.8777&as_of=2026-11-20T08:00:00Z`.

Returns `aqi`, `method`, `stations_used`, nearest distance, confidence, source, and message; inadequate coverage returns HTTP 200 with `status: no_estimate` and a reason.

Observed example from that request: status `ok`, AQI 127, method `idw`, 7 reporting stations, nearest station 1.635 km, confidence `high`.

### `POST /api/route/exposure`

Example body: `{"origin":{"lat":19.0544,"lon":72.8402},"destination":{"lat":19.1197,"lon":72.8464},"depart_at":"2026-11-20T08:00:00Z","as_of":"2026-11-20T08:00:00Z","travel_mode":"car"}`.

Each route reports distance, duration, exposure metrics, recommendation reason, provider, source, and segments. Invalid coordinates or identical endpoints return 422; routing provider failure returns 502.

Observed example for the Mumbai Bandra–Andheri request: recommended route `tomtom-1`, 10,531 m, 1,628 s, time-weighted mean AQI 126.62, peak 138.31, coverage 100%. The reason returned was “Fastest route recommended because the AQI reduction is under 5% versus the fastest route.”

### `GET /api/model/info`

Example: `GET /api/model/info`.

Returns `champion_version`, training date, data range, validation and test metrics, plus version statuses.

Observed example: champion `v001`, training date `2026-11-28`, data range `2025-02-01` through `2026-11-24`; validation GRU mean RMSE 23.3054 and test mean h1–h24 RMSE 36.7375.

## Setup and run

From the repository root in PowerShell:

```powershell
venv\Scripts\Activate.ps1
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8008
```

Set provider credentials in `backend/.env` without committing that file. Open `/docs` for API calls. `run_india_overnight.bat` downloads/aggregates archive data; `run_india_stage1.bat` trains the four baseline combinations. Neither command is needed to run the serving API. The weekly command and scheduler instructions are in [retraining_and_versioning.md](retraining_and_versioning.md); weekly ingestion/promotion currently remains gated pending verified incremental sensor mapping.

## Known limitations

- One winter/training cycle; monsoon validation and post-monsoon test do not establish year-round generalization.
- Large errors occur in some cities and stations, including Delhi (test RMSE 63.070).
- Active validation-calibrated intervals under-cover: test coverage was 74.98%, below the nominal 80%. The October-calibrated v2 intervals are exploratory and are not active because November results were used to select them.
- AQI is derived from PM2.5 using the US EPA scale; it is not a direct measurement of every pollutant or individual exposure.
- Live OpenAQ requests can lag or take too long; one uncached request exceeded the test client's 35-second timeout, while the final cached request returned `no_forecast` successfully.
- Public/free-tier provider limits and outages can affect live observations and routes.
- CPU inference/training only is the supported project setup; training can take hours.
- Forecast horizon is limited to 24 hours and uses station history, not weather forecasts.
- Weekly retraining remains gated until incremental station-to-sensor ingestion, rolling splits, candidate evaluation, and interval recalibration are implemented and verified.
