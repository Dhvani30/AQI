# Route AQI estimator

## Objective and flow

Compare up to three road alternatives by predicted or observed AQI along the route, while showing distance and time costs. The flow is: request route alternatives and provider metadata; split each route into roughly 500 m pieces; assign each piece its expected arrival time from the routing provider's time profile or average route speed; round arrival to the nearest UTC hour; obtain station forecasts or observed fallback values through `ml/forecast_source.py`; estimate AQI at each midpoint with `ml/spatial.py`; then sum segment exposure and compare alternatives.

Segments without adequate station coverage remain `no data`. They do not contribute to exposure or time-weighted mean, and count against data coverage.

## Formulas

- Segment exposure (AQI-minutes) = segment AQI estimate × segment travel time in minutes.
- Route exposure = sum of covered segment exposures.
- Time-weighted mean AQI = route exposure ÷ minutes with an AQI estimate.
- Coverage = covered segment travel time ÷ total route travel time × 100.
- Extra time/distance versus fastest = (alternative − fastest) ÷ fastest × 100.

AQI-minutes are a comparison measure, not a health-dose calculation.

## Recommendation rule

Recommend the lowest-mean-AQI route only when its covered route time is at least 70%, its time-weighted mean AQI is at least 5% below the fastest route, and it adds no more than 20% travel time. Otherwise recommend the fastest route and return a specific reason. Every route also reports its AQI rank, providers, estimation methods, observed/forecast sources, and extra distance and time relative to the fastest route.

## Route checks

The table uses real route-provider responses for three Mumbai pairs at morning and evening departures, plus Mumbai–Pune. `as_of` is 2026-11-18 within the stored data period; departures are on 2026-11-28, ten days later and beyond the model's 24-hour forecast range, so AQI uses observed fallback when available. Values depend on live routing responses.

| Pair | Departure UTC | Alternatives | Provider | Recommended mean AQI | Coverage | Route | Reason |
|---|---|---:|---|---:|---:|---|---|
| Bandra–Andheri | 2026-11-28T08:30:00+00:00 | 3 | tomtom | 160.00962862747522 | 100.0% | tomtom-1 | Fastest route recommended because the AQI reduction is under 5% versus the fastest route. |
| Bandra–Andheri | 2026-11-28T18:30:00+00:00 | 3 | tomtom | 160.00962862747525 | 100.0% | tomtom-1 | Fastest route recommended because the AQI reduction is under 5% versus the fastest route. |
| Colaba–Powai | 2026-11-28T08:30:00+00:00 | 3 | tomtom | 160.19276019663477 | 100.0% | tomtom-1 | Fastest route recommended because the AQI reduction is under 5% versus the fastest route. |
| Colaba–Powai | 2026-11-28T18:30:00+00:00 | 3 | tomtom | 160.30052218916106 | 100.0% | tomtom-1 | Fastest route recommended because the AQI reduction is under 5% versus the fastest route. |
| Borivali–Sion | 2026-11-28T08:30:00+00:00 | 3 | tomtom | 177.99384530491912 | 100.0% | tomtom-1 | Fastest route recommended because the lower-AQI route adds 49.1% travel time; the limit is 20%. |
| Borivali–Sion | 2026-11-28T18:30:00+00:00 | 3 | tomtom | 180.01861037853683 | 100.0% | tomtom-1 | Fastest route recommended because the lower-AQI route adds 35.3% travel time; the limit is 20%. |
| Mumbai–Pune | 2026-11-28T08:30:00+00:00 | 3 | tomtom | 157.054679914688 | 70.2% | tomtom-1 | Fastest route recommended because the lowest-AQI route has only 67.4% AQI coverage; at least 70% is required. |

Example output: For Bandra–Andheri departing 2026-11-28T08:30:00+00:00, the recommendation was `tomtom-1` (10531 m, 1536 s, time-weighted mean AQI 160.00962862747522, 100.0% covered). Reason: Fastest route recommended because the AQI reduction is under 5% versus the fastest route.

Full route-level and segment-level responses are in `ml/outputs/route_compare_examples.json`.

## Known limitations

- AQI is not a linear dose or direct measure of an individual's inhaled pollution.
- Walking and driving exposure differ; route mode and cabin filtration affect actual exposure.
- The model forecast is limited to 24 hours; observed fallback is stale relative to later arrival times.
- Stored station data stops in November, so it cannot represent current conditions.
- The model is the current version and should be replaced after retraining and validation.
- TomTom routes include traffic estimates; OSRM fallback routes do not. Routing reports an error if both providers are unavailable.
- Interpolation quality falls where stations are sparse; segments beyond the spatial coverage limit are marked no data.
