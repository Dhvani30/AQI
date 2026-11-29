# Milestone 2 submission package

This package contains source code, the v001 model package, selected reports/evidence, plots, and the sample forecast CSV. It excludes `.env`, virtual environments, raw/processed datasets, window arrays, and `_to_delete`.

## Complete file inventory

- `backend/main.py`
- `backend/router/forecast.py`
- `backend/router/model_info.py`
- `backend/router/routes.py`
- `backend/router/spatial.py`
- `backend/services/advisory_service.py`
- `backend/services/forecast_service.py`
- `backend/services/health_service.py`
- `backend/services/recent_data.py`
- `docs/DEMO_SCRIPT.md`
- `docs/MILESTONE1_REVIEW.md`
- `docs/MILESTONE2_REVIEW.md`
- `docs/MILESTONE2_TECHNICAL_DOCUMENTATION.md`
- `docs/india_cleaning_report.md`
- `docs/india_model_evaluation.md`
- `docs/india_report.md`
- `docs/india_val_comparison.md`
- `docs/india_windows_report.md`
- `docs/interval_calibration.md`
- `docs/interval_calibration_v2.md`
- `docs/milestone2_e2e_results.md`
- `docs/milestone2_test_results.md`
- `docs/retraining_and_versioning.md`
- `docs/route_estimator.md`
- `docs/spatial_comparison.md`
- `ml/00_download_openaq.py`
- `ml/00_export_influx.py`
- `ml/01_add_aqi_pm25.py`
- `ml/02_clean_data.py`
- `ml/02a_station_audit.py`
- `ml/03_eda.py`
- `ml/04_prepare_dataset.py`
- `ml/05_build_sequences.py`
- `ml/06_train.py`
- `ml/07_evaluate.py`
- `ml/10_download_india.py`
- `ml/11_aggregate_india.py`
- `ml/12_report_india.py`
- `ml/13_clean_india.py`
- `ml/20_stations_idw.py`
- `ml/21_spatial_comparison.py`
- `ml/22_spatial_maps.py`
- `ml/30_routing.py`
- `ml/31_exposure.py`
- `ml/32_route_compare.py`
- `ml/50_build_windows_india.py`
- `ml/51_train_india.py`
- `ml/52_compare_val_india.py`
- `ml/53_final_eval_india.py`
- `ml/60_calibrate_intervals.py`
- `ml/61_recalibrate_intervals_v2.py`
- `ml/70_weekly_retrain.py`
- `ml/collect_live.py`
- `ml/forecast_source.py`
- `ml/india_config.json`
- `ml/model_registry/registry.json`
- `ml/model_registry/versions/v001/README.txt`
- `ml/model_registry/versions/v001/config.json`
- `ml/model_registry/versions/v001/gru_A_delta_s42.pt`
- `ml/model_registry/versions/v001/gru_B_delta_s42.pt`
- `ml/model_registry/versions/v001/gru_B_delta_s43.pt`
- `ml/model_registry/versions/v001/gru_B_delta_s44.pt`
- `ml/model_registry/versions/v001/india_scalers.json`
- `ml/model_registry/versions/v001/intervals.json`
- `ml/model_registry/versions/v001/intervals_v2.json`
- `ml/model_registry/versions/v001/metrics.json`
- `ml/models.py`
- `ml/outputs/forecast_sample_india.csv`
- `ml/outputs/models_india/final/README.txt`
- `ml/outputs/models_india/final/config.json`
- `ml/outputs/models_india/final/gru_B_delta_s42.pt`
- `ml/outputs/models_india/final/gru_B_delta_s43.pt`
- `ml/outputs/models_india/final/gru_B_delta_s44.pt`
- `ml/outputs/models_india/final/india_scalers.json`
- `ml/outputs/models_india/final/intervals.json`
- `ml/outputs/models_india/final/intervals_v2.json`
- `ml/outputs/models_india/final/metrics.json`
- `ml/outputs/models_india/gru_A_delta_s42.pt`
- `ml/outputs/plots/india_test_actual_vs_predicted_stations.png`
- `ml/outputs/plots/india_test_mae_by_horizon.png`
- `ml/outputs/plots/india_test_residual_histogram.png`
- `ml/outputs/plots/india_val_best_residual_histogram.png`
- `ml/outputs/plots/india_val_mae_by_horizon.png`
- `ml/predict.py`
- `ml/predict_india.py`
- `ml/registry.py`
- `ml/route_utils.py`
- `ml/spatial.py`
- `ml/tests/test_routes.py`
- `ml/tests/test_spatial.py`
- `requirements-ml.txt`
- `run_india_overnight.bat`
- `run_india_stage1.bat`
- `scripts/e2e_milestone2.py`
- `scripts/test_milestone2.py`
- `README.md`

## Run the API

From the original repository root, activate `venv`, then run `python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8008`. Provider credentials must be configured separately in `backend/.env`; that file is deliberately not included.

## Test evidence

The recorded local API suite passed 44/44 checks; the end-to-end flow passed 7/7. See the included Markdown results. One cold live OpenAQ request exceeded the client timeout before a cached retry returned `no_forecast`. Weekly production retraining remains gated as documented.
