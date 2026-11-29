# Milestone 2 end-to-end results

Calls were made sequentially against the local FastAPI server. Each step is marked from the HTTP response and expected fields.

| Step | HTTP | Key result | Status | Seconds |
|---|---:|---|---|---:|
| 1. User account / login | 201 | account created HTTP 201 | PASS | 0.23 |
| 2. Location save (Mumbai) | 200 | {"message":"Location received","latitude":19.076,"longitude":72.8777,"stored":true} | PASS | 0.35 |
| 3. Archive forecast | 200 | status=ok version=v001 first=115 | PASS | 0.13 |
| 4. Health advice for asthma profile | 200 | category=Moderate threshold=50 exceeds=True | PASS | 0.14 |
| 5. Observed spatial estimate | 200 | status=ok AQI=127 method=idw | PASS | 0.09 |
| 6. Route comparison | 200 | status=ok provider=tomtom mean_AQI=126.62081411234375 recommendation=tomtom-1 | PASS | 1.53 |
| 7. Model version and metrics | 200 | champion=v001 training_date=2026-11-28 | PASS | 0.12 |

Overall: **PASS** (7/7 steps).
