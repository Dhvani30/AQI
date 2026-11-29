# Milestone 2 API test results

Run against the local server on 2026-11-28. Timing is per HTTP/test case; live and route calls include external service latency.

| Test name | Expected | Actual | Result | Seconds |
|---|---|---|---|---:|
| Forecast Mumbai 1h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.57 |
| Forecast Mumbai 6h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=6; fields/ranges=True | PASS | 0.103 |
| Forecast Mumbai 24h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=24; fields/ranges=True | PASS | 0.224 |
| Forecast Delhi 1h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.5 |
| Forecast Delhi 6h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=6; fields/ranges=True | PASS | 0.096 |
| Forecast Delhi 24h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=24; fields/ranges=True | PASS | 0.236 |
| Forecast Chennai 1h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.553 |
| Forecast Chennai 6h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=6; fields/ranges=True | PASS | 0.077 |
| Forecast Chennai 24h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=24; fields/ranges=True | PASS | 0.188 |
| Forecast Bhopal (small city) 1h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.474 |
| Forecast Bhopal (small city) 6h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=6; fields/ranges=True | PASS | 0.103 |
| Forecast Bhopal (small city) 24h @Nov20 | 200 ok + complete point fields | HTTP 200; status=ok; points=24; fields/ranges=True | PASS | 0.218 |
| Forecast Mumbai older archive | 200 ok | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.21 |
| Forecast Delhi older archive | 200 ok | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.155 |
| Forecast Chennai older archive | 200 ok | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.176 |
| Forecast Bhopal (small city) older archive | 200 ok | HTTP 200; status=ok; points=1; fields/ranges=True | PASS | 0.425 |
| Forecast live mode | 200, no_forecast or insufficient_data without crash | ReadTimeout: HTTPConnectionPool(host='127.0.0.1', port=8000): Read timed out. (read timeout=35) | FAIL | 35.004 |
| Invalid hours 0 | 422 | HTTP 422 | PASS | 0.02 |
| Invalid hours 25 | 422 | HTTP 422 | PASS | 0.015 |
| Invalid coordinates | 422 | HTTP 422 | PASS | 0.007 |
| Far forecast point | 200 no_forecast | HTTP 200; no_forecast | PASS | 0.021 |
| Health AQI band edges | all 10 edge classifications | 50:Good; 51:Moderate; 100:Moderate; 101:Unhealthy for Sensitive Groups; 150:Unhealthy for Sensitive Groups; 151:Unhealthy; 200:Unhealthy; 201:Very Unhealthy; 300:Very Unhealthy; 301:Hazardous | PASS | 0.0 |
| Register demo asthma user | 201 and token | HTTP 201 | PASS | 0.0 |
| Set asthma threshold 50 | 200 threshold 50 | HTTP 200; {"message":"Health profile updated","personal_threshold":50} | PASS | 0.0 |
| Asthma AQI 60 threshold flag | AQI 60 exceeds asthma threshold 50 | HTTP 200; threshold=50; exceeds=True | PASS | 0.036 |
| Milestone 1 login and /users/me | login + profile | login=200 | PASS | 0.146 |
| Location update | 200 location saved | HTTP 200; {"message":"Location received","latitude":19.076,"longitude":72.8777,"stored":true} | PASS | 0.842 |
| Health advice evaluate | 200 and advice | HTTP 200; {"aqi":60.0,"personal_threshold":50,"exceeds_personal_threshold":true,"category":"Moderate","alert":true,"advisories":[" | PASS | 0.008 |
| Spatial estimate at station | estimate within 1 AQI of source station | HTTP 200; {"status":"ok","aqi":163,"method":"idw","stations_used":[{"id":10484,"distance_km":0.0,"aqi":163.0},{"id":6148686,"distance_km":1.244,"aqi":179.0},{"id":6254663,"distance_km":2.355 | PASS | 0.647 |
| Spatial outside coverage | 200 no_estimate | HTTP 200; no_estimate | PASS | 0.024 |
| Route Mumbai Bandra-Andheri 08:00 | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 5.663 |
| Route Mumbai Bandra-Andheri 18:00 | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 2.763 |
| Route Mumbai Colaba-Powai 08:00 | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 5.721 |
| Route Mumbai Colaba-Powai 18:00 | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 4.921 |
| Route Mumbai Borivali-Sion 08:00 | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 3.914 |
| Route Mumbai Borivali-Sion 18:00 | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 7.756 |
| Route Delhi | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 2.815 |
| Route Mumbai-Pune | 200 with exposure/reason | HTTP 200; routes=3; provider=['tomtom']; exposure_fields=True | PASS | 20.084 |
| Route same origin/destination | 422 | HTTP 422 | PASS | 0.021 |
| Route invalid coordinates | 422 | HTTP 422 | PASS | 0.022 |
| Routing provider failure (env overrides) | 502 clear provider error | HTTP 502; invalid TomTom key and unreachable OSRM | PASS | 20.947 |
| Model info | champion version and metrics present | HTTP 200; version=v001 | PASS | 0.052 |
| Milestone 1 /health | HTTP 200 | HTTP 200; {"status":"healthy","database_connected":true} | PASS | 0.833 |
| Milestone 1 environment combined | HTTP 200 or upstream 502 documented | HTTP 200; {"location":{"lat":19.076,"lon":72.8777},"aqi":{"aqi":131,"dominentpol":"pm25","city":{"name":"IDW estimate from 6 stati | PASS | 1.745 |

PASS=43 FAIL=1 TOTAL=44
