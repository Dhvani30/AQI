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
| Bandra–Andheri | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |
| Bandra–Andheri | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |
| Colaba–Powai | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |
| Colaba–Powai | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |
| Borivali–Sion | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |
| Borivali–Sion | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |
| Mumbai–Pune | — | 0 | — | — | 0% | — | Routing providers are unavailable; no route was estimated. |

Example output: No route comparison completed successfully in this run.

Full route-level and segment-level responses are in `ml/outputs/route_compare_examples.json`.

## Known limitations

- AQI is not a linear dose or direct measure of an individual's inhaled pollution.
- Walking and driving exposure differ; route mode and cabin filtration affect actual exposure.
- The model forecast is limited to 24 hours; observed fallback is stale relative to later arrival times.
- Stored station data stops in November, so it cannot represent current conditions.
- The model is the current version and should be replaced after retraining and validation.
- OSRM fallback is not traffic-aware; public routing services can return fewer alternatives or be unavailable.
- Interpolation quality falls where stations are sparse; segments beyond the spatial coverage limit are marked no data.

## Routing provider

### Provider and behavior

`ml/30_routing.py` reads `TOMTOM_API_KEY` from the backend environment file without logging or returning the key. It calls TomTom Routing API v1 first with traffic enabled, the requested departure time and travel mode, and asks for up to three routes. On a missing key, HTTP/API failure, or unusable TomTom geometry, it falls back to `router.project-osrm.org`. The provider is included on each returned route. TomTom durations use its route summary; OSRM durations are non-traffic estimates.

OSRM's public demo can return fewer alternatives than requested. The function does not geocode place names; callers provide `(latitude, longitude)`. Coordinates and alternative count are validated before network calls. If both providers fail, it raises a concise `RuntimeError` without printing the request URL or secret.

### Segments

`ml/route_utils.py` splits geometry into approximately 500 m segments using haversine distance along the path. It interpolates cumulative time from TomTom progress points or OSRM per-edge durations when returned, otherwise it uses route average speed. Each segment has start/end/midpoint, length, estimated time, cumulative time, and expected arrival timestamp. Coordinates are represented as `(latitude, longitude)`.

### Real route checks

These requests were made at the same UTC departure time. Three are in the Mumbai station area; Mumbai-to-Pune is outside it. Results may vary by departure time and provider.

| Pair | Routes returned |
| --- | --- |
| Bandra to Andheri | tomtom-1 via tomtom: 7603 m, 1469 s, 16 segments; tomtom-2 via tomtom: 10014 m, 1665 s, 21 segments; tomtom-3 via tomtom: 9908 m, 1811 s, 20 segments |
| Colaba to Powai | tomtom-1 via tomtom: 35028 m, 3615 s, 71 segments; tomtom-2 via tomtom: 30849 m, 3945 s, 62 segments; tomtom-3 via tomtom: 33865 m, 4036 s, 68 segments |
| Borivali to Sion | tomtom-1 via tomtom: 26684 m, 3086 s, 54 segments; tomtom-2 via tomtom: 26502 m, 4134 s, 54 segments; tomtom-3 via tomtom: 27850 m, 4060 s, 56 segments |
| Mumbai to Pune | tomtom-1 via tomtom: 149177 m, 9283 s, 299 segments; tomtom-2 via tomtom: 153203 m, 11998 s, 307 segments; tomtom-3 via tomtom: 154646 m, 10402 s, 310 segments |

The full first route and its segments are saved in `ml/outputs/route_example.json`. This task does not calculate AQI.

### Limits and failure handling

- Invalid coordinate ranges, malformed pairs, or an alternative count outside 1–3 raise `ValueError` before any request.
- If TomTom is unavailable, fallback OSRM uses road-network routing but has no departure-time traffic awareness.
- If both providers fail, the function raises `RuntimeError`; no synthetic route is returned.
- The public OSRM demo may throttle requests, may not support every travel profile, and does not guarantee alternatives.
- Provider distances and times are estimates. Traffic and road conditions can change after the request.
