# Machine learning pipeline

This folder contains the scripts for preparing and evaluating hourly AQI forecasts. Run commands from the repository root in PowerShell with the project virtual environment.

```powershell
$python = "D:\Projects\AQI\venv\Scripts\python.exe"
```

## Data sources

- **Training:** `data/raw/openaq_hourly.csv` contains real hourly measurements from OpenAQ monitoring stations. `ml/00_download_openaq.py` downloads and resumes this dataset. The target `aqi_pm25` is computed from measured PM2.5 using the US EPA breakpoint table.
- **Live/app readings:** `data/raw/environmental_data.csv` contains readings collected by this app. `ml/collect_live.py` writes readings through backend storage; `ml/00_export_influx.py` can export stored readings to the CSV. This set is kept separate from model training.

## Main pipeline, in run order

Run each step after its input files exist. The download and AQI calculation are needed when refreshing training data; cleaning can also add the AQI target if absent.

1. **Download training observations**

   ```powershell
   & $python ml/00_download_openaq.py
   ```

   Reads OpenAQ API configuration from the environment. Writes raw observations, hourly station data, progress, and failed-request details in `data/raw/`.

2. **Calculate the training target**

   ```powershell
   & $python ml/01_add_aqi_pm25.py
   ```

   Reads and updates `data/raw/openaq_hourly.csv`, adding `aqi_pm25` from PM2.5.

3. **Profile and clean both datasets**

   ```powershell
   & $python ml/02_clean_data.py
   ```

   Reads the OpenAQ hourly file and app live CSV. Writes `train_clean.csv`, `live_clean.csv`, `docs/archive/mumbai_first_pass/dataset_profile.md`, and `docs/archive/mumbai_first_pass/cleaning_report.md`.

4. **Audit station coverage**

   ```powershell
   & $python ml/02a_station_audit.py
   ```

   Reads `data/processed/train_clean.csv`; writes `docs/archive/mumbai_first_pass/station_audit.md`.

5. **Explore the cleaned data**

   ```powershell
   & $python ml/03_eda.py
   ```

   Writes plots in `ml/outputs/plots/` and findings in `docs/eda_findings.md`.

6. **Prepare chronological forecasting tables**

   ```powershell
   & $python ml/04_prepare_dataset.py
   ```

   Writes scaled train/validation/test tables, unscaled training data, live features, scaler metadata, and `docs/ml_preprocessing.md`.

7. **Build recurrent-model sequences**

   ```powershell
   & $python ml/05_build_sequences.py
   ```

   Writes feature-set sequence arrays under `data/processed/sequences/` and their scaler/configuration files under `ml/outputs/`.

8. **Train a model**

   ```powershell
   & $python ml/06_train.py --model lstm --features B
   & $python ml/06_train.py --model gru --features B
   ```

   Trains on the training arrays and uses validation arrays for early stopping. Checkpoints, epoch logs, and loss plots go under `ml/outputs/`.

9. **Evaluate and package**

   ```powershell
   & $python ml/07_evaluate.py
   ```

   Selects a model using validation RMSE, evaluates the held-out test set, writes `docs/archive/mumbai_first_pass/model_evaluation.md`, forecast examples, evaluation plots, metrics, and the package in `ml/outputs/models/final/`.

## Separate utilities

- `ml/00_export_influx.py` exports the app's stored readings to `data/raw/environmental_data.csv` using configured InfluxDB settings.
- `ml/collect_live.py` collects live app readings through backend services. It requires the app's configured API and storage credentials.
- `ml/predict.py` provides `predict_next_24h(station_id, as_of)` using the selected package and the most recent complete 24-hour history window for that station. Missing hours or required values return an error.
- `ml/models.py` defines the shared LSTM and GRU architectures used by training and inference.

## Re-running

From the repository root, run the numbered pipeline steps with the venv Python shown above. Re-run cleaning before EDA/preparation when raw data changes; rebuild sequences before training when cleaned data or features change; train before evaluation when a new checkpoint is needed. The evaluation script expects existing B-feature LSTM and GRU checkpoints. The scripts can be re-run and replace their generated outputs.

## Known limitations

- The test window is post-monsoon and has substantially higher AQI than the monsoon training period, so results include distribution shift.
- Persistence and the Blend baseline are strong. In the current evaluation the selected GRU does not beat the best baseline at 1h, 3h, 6h, or 24h.
- Model windows require continuous hourly records and the required features. No values are imputed for missing input hours.
- The app live set is small, has a different AQI definition, and does not contain the training pollutant measurements. It has not been evaluated. A preliminary live check needs at least 72 consecutive hourly rows at one location and compatible AQI/features.
- The current model uses PM2.5-derived US EPA AQI from OpenAQ; results do not establish performance for another AQI definition or causal effects.
