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

The saved `route_compare_examples.json` captures one routing-provider outage on 2026-11-28, not a general availability result. All seven requests in that snapshot returned no routes. `as_of` is 2026-11-18 within the stored data period; departures are on 2026-11-28, beyond the model's 24-hour forecast range.

| Pair | Departure UTC | Result |
|---|---|---|
| Bandra–Andheri | 2026-11-28 08:30 | Routing unavailable; no route estimated |
| Bandra–Andheri | 2026-11-28 18:30 | Routing unavailable; no route estimated |
| Colaba–Powai | 2026-11-28 08:30 | Routing unavailable; no route estimated |
| Colaba–Powai | 2026-11-28 18:30 | Routing unavailable; no route estimated |
| Borivali–Sion | 2026-11-28 08:30 | Routing unavailable; no route estimated |
| Borivali–Sion | 2026-11-28 18:30 | Routing unavailable; no route estimated |
| Mumbai–Pune | 2026-11-28 08:30 | Routing unavailable; no route estimated |

This outage snapshot is retained as a failure example. A separate API test run on 2026-11-28 successfully received three TomTom alternatives for eight route scenarios and also verified a clear 502 response when both routing providers were unavailable; those results are time-bound and do not guarantee provider uptime. See [milestone2_test_results.md](milestone2_test_results.md).

Full route-level and segment-level responses are in `ml/outputs/route_compare_examples.json`.

## Known limitations

- AQI is not a linear dose or direct measure of an individual's inhaled pollution.
- Walking and driving exposure differ; route mode and cabin filtration affect actual exposure.
- The model forecast is limited to 24 hours; observed fallback is stale relative to later arrival times.
- Stored station data stops in November, so it cannot represent current conditions.
- The model is the current version and should be replaced after retraining and validation.
- OSRM fallback is not traffic-aware; public routing services can return fewer alternatives or be unavailable.
- Interpolation quality falls where stations are sparse; segments beyond the spatial coverage limit are marked no data.
