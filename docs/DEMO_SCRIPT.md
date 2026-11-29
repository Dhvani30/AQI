# Milestone 2 demo walkthrough (7 minutes)

Start from the repository root. The API should be running at `http://127.0.0.1:8008`.

| Time | Step and exact URL/command | What to say |
|---|---|---|
| 0:00–0:45 | `Get-Content data/india/india_report.md -TotalCount 30` | “The model data comes from the OpenAQ India archive. This report describes the source coverage before we turn observations into hourly station data.” |
| 0:45–1:30 | Open `docs/india_cleaning_report.md` | “We remove invalid and stuck readings and keep missing values missing. The final cleaned archive has 584 stations; the report shows exclusion rules and city counts.” |
| 1:30–2:30 | Open `docs/india_model_evaluation.md` and `ml/outputs/plots/india_test_mae_by_horizon.png` | “Validation selected a three-seed GRU. On this one held-out post-monsoon period, its mean h1–h24 RMSE was 36.737 AQI and it beat the tested baselines at the reported horizons.” |
| 2:30–3:15 | Open `http://127.0.0.1:8008/docs`; try `GET /api/forecast/aqi?lat=19.076&lon=72.8777&hours=1&as_of=2026-11-20T08:00:00Z` | “The archive forecast returns AQI, an interval, category guidance, and which nearby stations supplied inputs. Archive mode makes this demonstration repeatable.” |
| 3:15–4:00 | In the docs page, call `POST /users/me/evaluate` with a signed-in asthma profile and `{"aqi":60}` | “The personal alert threshold is 50 for the asthma profile, so AQI 60 sets the exceedance flag and includes asthma guidance.” |
| 4:00–4:45 | Try `GET /api/aqi/estimate?lat=19.076&lon=72.8777&as_of=2026-11-20T08:00:00Z` | “This is an observed spatial estimate using IDW. If nearby coverage is insufficient, the API reports no estimate instead of guessing.” |
| 4:45–6:00 | In the docs page, call `POST /api/route/exposure` with Mumbai Bandra/Andheri coordinates from the technical docs | “The service samples route segments and reports coverage alongside exposure. For the tested route, TomTom returned alternatives and the recommendation reason is included.” |
| 6:00–7:00 | Try `GET /api/model/info`; open `docs/retraining_and_versioning.md` | “The API identifies registry champion v001. Weekly live retraining is not enabled yet; its dry run is a smoke test, not evidence for promoting a new model.” |

## Likely questions

- **Does an 80% interval contain 80% of outcomes?** Not on the measured test data: the v1 overall was 74.98%; the selected November v2 comparison was 75.20% and is not an untouched estimate because it was used for selection.
- **Does the forecast use weather predictions?** No. It uses recent station AQI, temperature, humidity, and calendar features when available; there are no weather forecasts.
- **Does it generalize to every Indian city or season?** The available test is one post-monsoon period. Delhi's measured test RMSE was 63.070 AQI, so performance is not uniform.
- **Is live mode always quick?** No. In this test run, its request exceeded 35 seconds. The archive mode is the reliable demo path.
- **Does the route AQI equal personal inhaled dose?** No. It is an AQI-based comparison metric and does not model cabin filtration, individual breathing, or exposure dose.
- **Can we schedule weekly training now?** Not safely. Incremental station-to-sensor ingestion and full same-holdout candidate evaluation still need implementation and verification.
