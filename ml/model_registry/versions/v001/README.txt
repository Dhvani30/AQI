India PM2.5 AQI 24-hour forecast package

Selected model: GRU three-seed ensemble (seeds 42, 43, 44).
Median-validation single seed: 44.
Input: last 24 contiguous hourly UTC rows, feature set B. Target: 24 future AQI values represented as deltas from the last input AQI.
The included checkpoints are model weights and scaling metadata; arrays are not pre-scaled. See config.json and metrics.json.
Run from the repository root with: python -c "from ml.predict_india import predict_next_24h; print(predict_next_24h(STATION_ID, '2026-11-24T23:00:00Z'))"
