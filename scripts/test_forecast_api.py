"""Smoke-test the local India forecast HTTP endpoint; start backend first."""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = "http://127.0.0.1:8008/api/forecast/aqi"
CASES = [
    ("Mumbai archive", {"lat": 19.0760, "lon": 72.8777, "hours": 24, "as_of": "2026-11-20T08:00:00Z"}, 200),
    ("Delhi archive", {"lat": 28.6139, "lon": 77.2090, "hours": 24, "as_of": "2026-11-20T08:00:00Z"}, 200),
    ("Sea / far away", {"lat": 16.0, "lon": 68.0, "hours": 24, "as_of": "2026-11-20T08:00:00Z"}, 200),
    ("hours=0", {"lat": 19.0760, "lon": 72.8777, "hours": 0}, 422),
    ("hours=25", {"lat": 19.0760, "lon": 72.8777, "hours": 25}, 422),
    ("invalid coordinates", {"lat": 91, "lon": 181, "hours": 24}, 422),
]


def request_case(params: dict) -> tuple[int, dict | str]:
    url = f"{BASE}?{urlencode(params)}"
    try:
        with urlopen(url, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = str(exc.reason)
        return exc.code, payload
    except URLError as exc:
        return 0, f"server unavailable: {exc.reason}"


def main() -> int:
    rows = []
    failed = False
    for name, params, expected in CASES:
        status, payload = request_case(params)
        okay = status == expected
        if name == "Sea / far away" and isinstance(payload, dict):
            okay = okay and payload.get("status") == "no_forecast"
        detail = payload.get("status", "") if isinstance(payload, dict) else str(payload)
        if name in {"Mumbai archive", "Delhi archive"} and isinstance(payload, dict) and payload.get("status") == "ok":
            points = payload.get("forecast", [])
            has_point_fields = bool(points) and all(all(k in p for k in ("lower", "upper", "category")) for p in points)
            has_confidence = payload.get("confidence") in {"high", "medium", "low"}
            okay = okay and has_point_fields and has_confidence
            detail = f"{detail}; lower/upper/category={'yes' if has_point_fields else 'no'}, confidence={'yes' if has_confidence else 'no'}"
        if isinstance(payload, dict) and payload.get("reason"):
            detail = f"{detail}: {payload['reason']}"
        rows.append((name, status, "PASS" if okay else "FAIL", detail))
        failed |= not okay
    widths = [max(len(str(row[i])) for row in [("Case", "HTTP", "Result", "Detail"), *rows]) for i in range(4)]
    print(f"| {'Case':<{widths[0]}} | {'HTTP':<{widths[1]}} | {'Result':<{widths[2]}} | {'Detail':<{widths[3]}} |")
    print(f"|-{'-'*widths[0]}-|-{'-'*widths[1]}-|-{'-'*widths[2]}-|-{'-'*widths[3]}-|")
    for row in rows:
        print(f"| {row[0]:<{widths[0]}} | {row[1]:<{widths[1]}} | {row[2]:<{widths[2]}} | {row[3]:<{widths[3]}} |")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
