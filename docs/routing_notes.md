# Routing notes

## Provider and behavior

`ml/30_routing.py` reads `TOMTOM_API_KEY` from `backend/.env` without logging or returning the key. It calls TomTom Routing API v1 first with traffic enabled, the requested departure time and travel mode, and asks for up to three routes. On a missing key, HTTP/API failure, or unusable TomTom geometry, it falls back to `router.project-osrm.org`. The provider is included on each returned route. TomTom durations use its route summary; OSRM durations are non-traffic estimates.

OSRM's public demo can return fewer alternatives than requested. The function does not geocode place names; callers provide `(latitude, longitude)`. Coordinates and alternative count are validated before network calls. If both providers fail, it raises a concise `RuntimeError` without printing the request URL or secret.

## Segments

`ml/route_utils.py` splits geometry into approximately 500 m segments using haversine distance along the path. It interpolates cumulative time from TomTom progress points or OSRM per-edge durations when returned, otherwise it uses route average speed. Each segment has start/end/midpoint, length, estimated time, cumulative time, and expected arrival timestamp. Coordinates are represented as `(latitude, longitude)`.

## Real route checks

These requests were made at the same UTC departure time. Three are in the Mumbai station area; Mumbai-to-Pune is outside it. Results may vary by departure time and provider.

| Pair | Routes returned |
| --- | --- |
| Bandra to Andheri | tomtom-1 via tomtom: 7603 m, 1469 s, 16 segments; tomtom-2 via tomtom: 10014 m, 1665 s, 21 segments; tomtom-3 via tomtom: 9908 m, 1811 s, 20 segments |
| Colaba to Powai | tomtom-1 via tomtom: 35028 m, 3615 s, 71 segments; tomtom-2 via tomtom: 30849 m, 3945 s, 62 segments; tomtom-3 via tomtom: 33865 m, 4036 s, 68 segments |
| Borivali to Sion | tomtom-1 via tomtom: 26684 m, 3086 s, 54 segments; tomtom-2 via tomtom: 26502 m, 4134 s, 54 segments; tomtom-3 via tomtom: 27850 m, 4060 s, 56 segments |
| Mumbai to Pune | tomtom-1 via tomtom: 149177 m, 9283 s, 299 segments; tomtom-2 via tomtom: 153203 m, 11998 s, 307 segments; tomtom-3 via tomtom: 154646 m, 10402 s, 310 segments |

The full first route and its segments are saved in `ml/outputs/route_example.json`. This task does not calculate AQI.

## Limits and failure handling

- Invalid coordinate ranges, malformed pairs, or an alternative count outside 1–3 raise `ValueError` before any request.
- If TomTom is unavailable, fallback OSRM uses road-network routing but has no departure-time traffic awareness.
- If both providers fail, the function raises `RuntimeError`; no synthetic route is returned.
- The public OSRM demo may throttle requests, may not support every travel profile, and does not guarantee alternatives.
- Provider distances and times are estimates. Traffic and road conditions can change after the request.
