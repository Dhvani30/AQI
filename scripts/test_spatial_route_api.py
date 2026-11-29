"""Timed smoke checks for India spatial-estimate and route-exposure endpoints."""
from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8008"
ARCHIVE = "2026-11-20T08:00:00Z"
CASES = []


def add_get(name, params, expected=200):
    CASES.append((name, "GET", "/api/aqi/estimate?" + urlencode(params), None, expected))


def add_route(name, origin, destination, hour="08:00:00", expected=200):
    depart = f"2026-11-20T{hour}Z"
    as_of = depart
    body = {"origin": origin, "destination": destination, "depart_at": depart,
            "travel_mode": "car", "as_of": as_of}
    CASES.append((name, "POST", "/api/route/exposure", body, expected))


add_get("Mumbai estimate", {"lat": 19.0760, "lon": 72.8777, "as_of": ARCHIVE})
add_get("Delhi estimate", {"lat": 28.6139, "lon": 77.2090, "as_of": ARCHIVE})
add_get("Far estimate", {"lat": 16.0, "lon": 68.0, "as_of": ARCHIVE})

mumbai_pairs = [
    ("Bandra-Andheri", {"lat": 19.0544, "lon": 72.8402}, {"lat": 19.1197, "lon": 72.8464}),
    ("Colaba-Powai", {"lat": 18.9067, "lon": 72.8147}, {"lat": 19.1176, "lon": 72.9060}),
    ("Borivali-Sion", {"lat": 19.2307, "lon": 72.8567}, {"lat": 19.0434, "lon": 72.8619}),
]
for name, start, end in mumbai_pairs:
    for hour in ("08:00:00", "18:00:00"):
        add_route(f"{name} {hour[:2]}h", start, end, hour)
for hour in ("08:00:00", "18:00:00"):
    add_route(f"Delhi {hour[:2]}h", {"lat": 28.6304, "lon": 77.2177}, {"lat": 28.6129, "lon": 77.2295}, hour)
add_route("Mumbai-Pune", {"lat": 18.9220, "lon": 72.8347}, {"lat": 18.5204, "lon": 73.8567})
add_route("Same origin", {"lat": 19.0760, "lon": 72.8777}, {"lat": 19.0760, "lon": 72.8777}, expected=422)
add_route("Invalid coordinates", {"lat": 91, "lon": 72.8}, {"lat": 19.1, "lon": 72.9}, expected=422)


def request(method, path, body):
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    try:
        with urlopen(req, timeout=90) as response:
            status = response.status
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        status = exc.code
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = {"detail": str(exc.reason)}
    except URLError as exc:
        status, payload = 0, {"error": str(exc.reason)}
    elapsed = time.perf_counter() - started
    return status, payload, elapsed


def main():
    rows = []
    failures = 0
    for name, method, path, body, expected in CASES:
        status, payload, elapsed = request(method, path, body)
        okay = status == expected
        if name == "Far estimate" and isinstance(payload, dict):
            okay = okay and payload.get("status") == "no_estimate"
        if name in {"Mumbai estimate", "Delhi estimate"} and isinstance(payload, dict):
            okay = okay and payload.get("status") == "ok"
        if method == "POST" and name not in {"Same origin", "Invalid coordinates"} and isinstance(payload, dict):
            okay = okay and payload.get("status") == "ok" and bool(payload.get("routes"))
        routes = payload.get("routes", []) if isinstance(payload, dict) else []
        key = ""
        if routes:
            first = routes[0]
            exp = first.get("exposure", {})
            key = (f"routes={len(routes)} dist={first.get('distance_m')}m duration={first.get('duration_s')}s; "
                   f"mean={exp.get('time_weighted_mean_aqi')} peak={exp.get('peak_aqi')} "
                   f"coverage={exp.get('coverage_pct')}% source={first.get('data_source')}")
        elif isinstance(payload, dict):
            key = payload.get("status", payload.get("detail", ""))
            if isinstance(key, dict):
                key = key.get("message", str(key))
            if payload.get("aqi") is not None:
                key = f"AQI={payload.get('aqi')} stations={len(payload.get('stations_used', []))} conf={payload.get('confidence')}"
        else:
            key = str(payload)
        rows.append((name, status, f"{elapsed:.2f}s", "PASS" if okay else "FAIL", key))
        failures += not okay
    print("| Case | HTTP | Time | Result | Key values |")
    print("|---|---:|---:|---|---|")
    for row in rows:
        print("| " + " | ".join(str(cell).replace("|", "/") for cell in row) + " |")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
