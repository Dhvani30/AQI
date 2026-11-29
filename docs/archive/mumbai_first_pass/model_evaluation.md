# Model evaluation

## Setup

The LSTM and GRU each use two recurrent layers, hidden size 64, dropout 0.2 and a linear 24-output head. Both were trained on feature set B (AQI, hour/month sine and cosine, temperature and humidity), with CPU-only PyTorch, seed 42, Adam at 0.001, Huber loss, batch size 128, gradient clipping at 1.0, ReduceLROnPlateau and early stopping (patience 10, maximum 100 epochs). The saved checkpoints and epoch logs are under `ml/outputs/models/`.

## Validation-only model selection

The model was selected by validation RMSE only. LSTM validation RMSE was 29.467 AQI; GRU validation RMSE was 26.437 AQI. The selected model is **GRU**. The test split was not used for selection.

## Held-out test results

All rows below use the same 3,577 test windows. MAE and RMSE are in AQI units; R² is dimensionless. The h1–h24 row pools all forecast outputs. Blend uses persistence at h1–h3 and same-hour-yesterday at h4–h24.

| method | horizon | MAE | RMSE | R2 |
| --- | --- | --- | --- | --- |
| LSTM | 1h | 19.433 | 32.338 | 0.448 |
| LSTM | 3h | 27.459 | 41.854 | 0.107 |
| LSTM | 6h | 31.579 | 45.882 | -0.058 |
| LSTM | 24h | 36.615 | 49.472 | -0.235 |
| LSTM | h1-h24 mean | 31.490 | 44.706 | -0.019 |
| GRU | 1h | 14.893 | 28.669 | 0.566 |
| GRU | 3h | 23.703 | 38.075 | 0.261 |
| GRU | 6h | 30.273 | 44.996 | -0.018 |
| GRU | 24h | 29.578 | 42.797 | 0.076 |
| GRU | h1-h24 mean | 29.077 | 42.800 | 0.066 |
| Persistence | 1h | 9.046 | 19.337 | 0.803 |
| Persistence | 3h | 18.838 | 36.912 | 0.305 |
| Persistence | 6h | 27.460 | 48.888 | -0.201 |
| Persistence | 24h | 22.072 | 38.195 | 0.264 |
| Persistence | h1-h24 mean | 27.286 | 47.225 | -0.137 |
| Same-hour-yesterday | 1h | 21.965 | 39.183 | 0.189 |
| Same-hour-yesterday | 3h | 21.700 | 38.904 | 0.228 |
| Same-hour-yesterday | 6h | 21.397 | 38.453 | 0.257 |
| Same-hour-yesterday | 24h | 22.072 | 38.195 | 0.264 |
| Same-hour-yesterday | h1-h24 mean | 21.332 | 37.398 | 0.287 |
| Blend | 1h | 9.046 | 19.337 | 0.803 |
| Blend | 3h | 18.838 | 36.912 | 0.305 |
| Blend | 6h | 21.397 | 38.453 | 0.257 |
| Blend | 24h | 22.072 | 38.195 | 0.264 |
| Blend | h1-h24 mean | 20.376 | 36.314 | 0.328 |


![Test MAE by horizon](../../../ml/outputs/plots/evaluation_mae_by_horizon.png)

![Test MAE per station](../../../ml/outputs/plots/evaluation_mae_per_station.png)

### Numeric observations

1. The validation-only selection chose **GRU** (26.44 AQI validation RMSE).
2. The worst RMSE horizon was h24 for LSTM (49.47 AQI) and h7 for GRU (46.89 AQI); persistence peaked at h12, while same-hour-yesterday peaked at h1.
3. The highest mean MAE stations across the two neural models were 3409487 (43.97 AQI), 3409477 (38.38 AQI), 3409511 (37.64 AQI).
4. Mean residual (prediction minus actual) was -26.62 AQI for LSTM and -21.26 AQI for GRU; positive values indicate overprediction and negative values underprediction.
5. GRU test MAE/RMSE were 29.08/42.80 AQI versus persistence at 27.29/47.23 AQI.
6. Train-period mean AQI was 60.96, compared with 129.86 in the test period (+68.90 AQI); the saved splits identify the train period as monsoon and the Oct 28–Nov 18 test period as post-monsoon, a distribution shift.

### Chosen model versus best baseline by horizon

For this comparison, the best baseline at each horizon is the one with the lowest RMSE among Persistence, Same-hour-yesterday, and Blend. MAE is shown too, and the report gives both metrics so the winner is clear.

| Horizon | GRU MAE (AQI) | GRU RMSE (AQI) | GRU bias (AQI) | Best baseline by RMSE | Baseline MAE | Baseline RMSE | Beats baseline? |
| --- | ---: | ---: | ---: | --- | ---: | ---: | --- |
| 1h | 14.893 | 28.669 | -2.888 | Persistence | 9.046 | 19.337 | **No** |
| 3h | 23.703 | 38.075 | -13.910 | Persistence | 18.838 | 36.912 | **No** |
| 6h | 30.273 | 44.996 | -22.353 | Same-hour-yesterday | 21.397 | 38.453 | **No** |
| 24h | 29.578 | 42.797 | -23.037 | Persistence | 22.072 | 38.195 | **No** |


Bias is prediction minus actual AQI. A positive value means overprediction; a negative value means underprediction. The GRU does not beat the best baseline at 1h, does not beat it at 3h, does not beat it at 6h, and does not beat it at 24h by RMSE. This baseline comparison remains central: aggregate MAE/RMSE are also shown above.

### Baseline conclusion

The selected model does not beat persistence on both overall test MAE and RMSE. This is a clear baseline limitation; the recurrent model should not be presented as a reliable improvement over persistence.

## Plots

Three high-window-count test stations are shown over their first test week for h1 and h24: 3409476, 3409469, 3409483. Residual histograms and per-horizon/per-station comparisons are saved in `ml/outputs/plots/`.

## Forecast helper and package

`ml/predict.py` exposes `predict_next_24h(station_id, as_of)`. It forms a 24-hour UTC window from `data/processed/train_clean.csv`, applies the saved feature scaler, runs the selected checkpoint on CPU, and returns 24 timestamps and AQI values in original units. A missing/non-hourly window or missing feature returns an error rather than an estimated value. Three sample forecasts from complete validation windows are in `ml/outputs/forecast_sample.csv`.

The final package is in `ml/outputs/models/final/` and contains both candidate weights, selected model metadata in `seq_config.json`, `metrics.json`, and `README.txt`.

## Distribution shift and limitations

Training data is real OpenAQ hourly station data with PM2.5-derived US EPA AQI. The held-out Oct 28–Nov 18 period is post-monsoon and has higher AQI than the monsoon training period. That shift limits generalization claims. Windows are station observations and adjacent windows overlap. Feature set B requires temperature and humidity availability. This evaluation does not establish causal effects or performance for other AQI definitions.

The live set was **not evaluated**: it has only 27 rows, uses a different AQI definition, and has no pollutant measurements. A preliminary live check needs at least 72 consecutive hourly rows at one location, with an AQI definition aligned to training and the required model inputs present.
