# India weekly retraining and model versions

## Registry

`ml/model_registry/registry.json` selects the active package. Version `v001` is the current GRU, feature-set B, delta-target three-seed ensemble copied from the existing final package, plus the set-A fallback checkpoint. A version directory is immutable after registration; reports are stored under `ml/model_registry/reports/`.

The FastAPI forecast service reads the registry champion during startup. `GET /api/model/info` returns its version, training date, data range, metrics, and the status of every registered version. Registry operations are available in `ml/registry.py`:

The service uses the package's validation-calibrated `intervals.json`. `intervals_v2.json` is not activated: it was calibrated on October test data and selected based on November comparison coverage, so its score is not an independent estimate.

```powershell
python -c "from ml.registry import list_versions, get_champion; print(get_champion()); print(list_versions())"
python -c "from ml.registry import rollback; print(rollback())"
```

Promotion preserves the former champion as `previous_champion`. Rollback promotes that version and retains the rolled-back version in the registry for audit.

## Weekly workflow and promotion policy

The intended production workflow fetches new OpenAQ hourly records, applies the existing no-fill cleaning rules, creates rolling train/validation/hold-out windows with 24-hour gaps, trains three GRU-B-delta seeds, compares candidate and champion on identical hold-out windows, recalibrates intervals on validation, reports hold-out interval coverage, and promotes only when every configured criterion passes:

1. Mean h1–h24 RMSE improves by at least 1% over the champion.
2. RMSE beats persistence at 1, 3, 6, 12, and 24 hours.
3. Absolute mean bias is below 5 AQI.
4. Candidate interval coverage is no more than 3 percentage points below champion coverage.

**Production ingestion and promotion are currently gated.** The local project does not provide an explicit station-to-OpenAQ sensor mapping for incremental append, and an unsafe guess could mix locations or duplicate readings. `ml/70_weekly_retrain.py` therefore refuses a non-dry run. The dry run uses an offline two-station fixture, temporary window files, and three 1-epoch training smoke runs; it does not perform real cleaning, rolling-date rebuilding, hold-out scoring, interval recalibration, candidate registration, or promotion. The workflow must be completed with verified sensor mapping before scheduling a real run. Do not treat the dry-run report as model evaluation.

## Dry run result

Run:

```powershell
python ml/70_weekly_retrain.py --dry-run --subset 5000
```

The completed run is documented in [`ml/model_registry/reports/dryrun_20261128_185733.md`](../ml/model_registry/reports/dryrun_20261128_185733.md). It exercised the temporary-array and training paths for stations 17 and 50. It selected 1,456 train, 161 validation, and 147 hold-out windows after the two-station filter. Each one-epoch seed process took 8.7–10.6 seconds; the whole dry run took 29.7 seconds. No champion or production data changed.

## Runtime estimate

The existing full-data GRU-B training logs show roughly 80–160 seconds per epoch, varying by seed and system load. At three seeds, 30 epochs would take approximately 2–4 hours of model training alone; validation, window construction, API rate limits, and interval evaluation add time. Early stopping may reduce the epoch count. CPU-only operation is expected, OpenAQ rate limits apply, and the laptop must remain powered on and connected for a scheduled run.

## Commands after ingestion is completed

The intended command is:

```powershell
python ml/70_weekly_retrain.py
```

At present it exits with a safety message instead of performing a stale-data training run. A weekly Sunday 02:00 Task Scheduler command, to use only after that gate is removed following sensor-mapping verification, is:

```powershell
schtasks /Create /TN "AQI India Weekly Retrain" /SC WEEKLY /D SUN /ST 02:00 /TR "cmd.exe /c cd /d D:\Projects\AQI && python ml\70_weekly_retrain.py >> ml\model_registry\reports\weekly_task.log 2>&1"
```

This command is provided for later use; no scheduled task was created or run.
