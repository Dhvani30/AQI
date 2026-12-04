# Milestone 2 review

Status reflects implementation and evidence present in the workspace, not only intended scope. “Partial” means the feature or workflow has an important unimplemented part or a recorded runtime failure.

| Day | Task | Status | Evidence |
|---|---|---|---|
| Day 1 | Acquire and summarize OpenAQ India hourly archive | Partial | [india_report.md](../data/india/india_report.md): existing aggregate has 6,515,509 rows/622 stations; a verified staged shard rebuild has 6,745,409 rows/641 stations. The rebuild is not promoted because cleaning and model artifacts must be regenerated first. |
| Day 1 | Clean India hourly observations, no fill, write station partitions/table | Complete | [india_cleaning_report.md](india_cleaning_report.md) |
| Day 1 | Document station exclusions and quality limits | Complete | [india_cleaning_report.md](india_cleaning_report.md) |
| Day 2 | Build complete train/validation/test windows and scalers | Complete | [Training windows](india_cleaning_report.md#training-windows) |
| Day 2 | Train GRU/LSTM set A/B baselines | Complete | [`run_india_stage1.bat`](../run_india_stage1.bat), `ml/outputs/models_india/*_log.csv` |
| Day 3 | Compare validation models and simple baselines | Complete | [Validation comparison](india_model_evaluation.md#validation-comparison), [`india_val_mae_by_horizon.png`](../ml/outputs/plots/india_val_mae_by_horizon.png) |
| Day 3 | Select/evaluate three-seed model on held-out test windows | Complete | [india_model_evaluation.md](india_model_evaluation.md), test plots in `ml/outputs/plots/` |
| Day 3 | Calibrate and independently check prediction intervals | Partial | [interval_calibration.md](interval_calibration.md), [Recalibration (v2)](interval_calibration.md#recalibration-v2); service now uses validation-calibrated v1, measured test coverage remains below 80%, and v2 is exploratory only |
| Day 4 | Forecast API, archive/live recent-data provider, model fallback | Partial | [Milestone 2 API test results](milestone2_test_results.md); final suite passes; cold live request once exceeded 35 s, cached no-data response passed |
| Day 4 | Health category guidance and personal thresholds | Complete | [Milestone 2 API test results](milestone2_test_results.md), [health service](../backend/services/health_service.py) |
| Day 4 | Spatial interpolation endpoint and comparison | Complete | [IDW vs Kriging comparison](spatial_estimation.md#idw-vs-kriging-comparison), [Milestone 2 API test results](milestone2_test_results.md) |
| Day 4 | Route exposure, multiple alternatives, provider fallback | Partial | [route_estimator.md](route_estimator.md), [Milestone 2 API test results](milestone2_test_results.md); route cases pass, provider outage explicitly returns 502 |
| Day 4 | Model registry and `/api/model/info` | Partial | [retraining_and_versioning.md](retraining_and_versioning.md); v001 is registered, rollback code exists, but safe live candidate promotion is gated |
| Day 5 | Weekly incremental ingestion, rolling splits, candidate evaluation/promotion | Pending | [retraining_and_versioning.md](retraining_and_versioning.md); dry-run trains smoke candidates only and is not an evaluation |
| Day 5 | API regression suite and end-to-end flow | Complete with known live-latency limitation | [milestone2_test_results.md](milestone2_test_results.md) (44/44), [milestone2_e2e_results.md](milestone2_e2e_results.md) (7/7) |
| Day 5 | Technical documentation, demo, submission package | Complete | [technical documentation](MILESTONE2_TECHNICAL_DOCUMENTATION.md), [demo script](DEMO_SCRIPT.md), [submission README](../submission_milestone2/README.md) |

## Milestone 1 OpenAQ note

The OpenAQ line in [MILESTONE1_REVIEW.md](MILESTONE1_REVIEW.md) now says OpenAQ v3 archive data is used for India model training, while Milestone 1's live current AQI endpoints retain their original providers.

## Outstanding items

- Make live OpenAQ endpoint response latency bounded and repeat the live acceptance case.
- Complete incremental ingestion with verified station/sensor mapping, then implement rolling-window rebuilding and same-holdout model/interval comparison before allowing promotion.
- Keep selected interval coverage and route-provider failures visible in future reports; neither is concealed by this review.
