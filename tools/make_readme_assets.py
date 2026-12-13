"""Generate the README SVG assets. Run: python make_assets.py <out_dir>"""
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# Palette taken from the app's dark theme (DesignSystem.css) plus AQI band colours.
BG = "#0E0C0A"
CARD = "#17140F"
INK = "#F7F6F1"
MUTED = "#B8B5AE"
ACCENT = "#FB923C"
LINE = "#3A342C"
BANDS = [
    ("Good", "0-50", "#34D399"),
    ("Moderate", "51-100", "#FACC15"),
    ("Sensitive", "101-150", "#FB923C"),
    ("Unhealthy", "151-200", "#F87171"),
    ("Very unhealthy", "201-300", "#C084FC"),
    ("Hazardous", "301+", "#BE123C"),
]
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "Inter, 'Segoe UI', system-ui, -apple-system, sans-serif"


def write(name, body):
    (OUT / name).write_text(body.strip() + "\n", encoding="utf-8")


def band_gradient(gid):
    stops = "".join(
        f'<stop offset="{i / (len(BANDS) - 1):.2f}" stop-color="{c}"/>'
        for i, (_, _, c) in enumerate(BANDS)
    )
    return f'<linearGradient id="{gid}" x1="0" x2="1" y1="0" y2="0">{stops}</linearGradient>'


# ---------------------------------------------------------------- banner
def banner():
    segs = ""
    x = 64
    w = 84
    for i, (_, _, c) in enumerate(BANDS):
        segs += f'<rect x="{x + i * (w + 6)}" y="276" width="{w}" height="6" rx="3" fill="{c}"/>'
    write("banner.svg", f"""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="1200" height="320" role="img" aria-label="AirTint. Hyperlocal air quality, 24 hour forecasts and alerts tuned to your own health threshold.">
  <defs>
    <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">
      <stop offset="0" stop-color="{ACCENT}" stop-opacity="0.55"/>
      <stop offset="0.55" stop-color="{ACCENT}" stop-opacity="0.12"/>
      <stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="orb" cx="0.38" cy="0.32" r="0.8">
      <stop offset="0" stop-color="#FFD7B0"/>
      <stop offset="0.45" stop-color="{ACCENT}"/>
      <stop offset="1" stop-color="#7C2D12"/>
    </radialGradient>
    <linearGradient id="edge" x1="0" x2="1" y1="0" y2="1">
      <stop offset="0" stop-color="#5EEAD4" stop-opacity="0.7"/>
      <stop offset="1" stop-color="#A78BFA" stop-opacity="0.7"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="1198" height="318" rx="18" fill="{BG}" stroke="url(#edge)" stroke-width="1.5"/>
  <circle cx="990" cy="150" r="230" fill="url(#glow)"/>
  <g fill="none" stroke="{ACCENT}" stroke-opacity="0.35">
    <circle cx="990" cy="150" r="118" stroke-dasharray="3 9">
      <animateTransform attributeName="transform" type="rotate" from="0 990 150" to="360 990 150" dur="90s" repeatCount="indefinite"/>
    </circle>
    <circle cx="990" cy="150" r="150" stroke-dasharray="1 12" stroke-opacity="0.25">
      <animateTransform attributeName="transform" type="rotate" from="360 990 150" to="0 990 150" dur="140s" repeatCount="indefinite"/>
    </circle>
  </g>
  <circle cx="990" cy="150" r="84" fill="url(#orb)"/>
  <circle cx="1096" cy="92" r="3" fill="{ACCENT}"/>
  <circle cx="872" cy="222" r="2.5" fill="#FACC15"/>
  <circle cx="1120" cy="214" r="2" fill="{INK}" fill-opacity="0.7"/>
  <circle cx="900" cy="78" r="2" fill="{INK}" fill-opacity="0.5"/>
  <text x="64" y="84" font-family="{MONO}" font-size="13" letter-spacing="3.2" fill="{ACCENT}">AIR QUALITY  ·  24-HOUR FORECAST  ·  PERSONAL ALERTS</text>
  <text x="62" y="170" font-family="{SANS}" font-size="84" font-weight="800" letter-spacing="-2" fill="{INK}">AirTint</text>
  <text x="64" y="212" font-family="{SANS}" font-size="21" fill="{MUTED}">Hyperlocal air quality, forecast a day ahead,</text>
  <text x="64" y="241" font-family="{SANS}" font-size="21" fill="{MUTED}">with alerts tuned to your own health threshold.</text>
  {segs}
</svg>
""")


# ---------------------------------------------------------------- section headers
SECTIONS = [
    ("01", "OVERVIEW", "section-01-overview.svg"),
    ("02", "WHAT IT DOES", "section-02-features.svg"),
    ("03", "HOW IT WORKS", "section-03-how-it-works.svg"),
    ("04", "BUILT WITH", "section-04-built-with.svg"),
    ("05", "GET RUNNING", "section-05-get-running.svg"),
    ("06", "ROADMAP", "section-06-roadmap.svg"),
    ("07", "DATA AND CREDITS", "section-07-credits.svg"),
]


def section(num, title, fname):
    write(fname, f"""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 64" width="1200" height="64" role="img" aria-label="Section {num}: {title.title()}">
  <defs>{band_gradient("b")}</defs>
  <rect x="1" y="1" width="1198" height="62" rx="12" fill="{CARD}" stroke="{LINE}"/>
  <rect x="1" y="1" width="6" height="62" rx="3" fill="{ACCENT}"/>
  <text x="32" y="40" font-family="{MONO}" font-size="15" fill="{ACCENT}" letter-spacing="2">{num}</text>
  <text x="78" y="40" font-family="{SANS}" font-size="20" font-weight="700" fill="{INK}" letter-spacing="3.5">{title}</text>
  <rect x="640" y="30" width="520" height="3" rx="1.5" fill="url(#b)" fill-opacity="0.8"/>
</svg>
""")


# ---------------------------------------------------------------- AQI scale
def scale():
    cells = ""
    cw = 186
    for i, (name, rng, c) in enumerate(BANDS):
        x = 12 + i * (cw + 6)
        cells += f"""
  <rect x="{x}" y="14" width="{cw}" height="10" rx="5" fill="{c}"/>
  <text x="{x}" y="52" font-family="{SANS}" font-size="14" font-weight="700" fill="{INK}">{name}</text>
  <text x="{x}" y="72" font-family="{MONO}" font-size="12.5" fill="{MUTED}">AQI {rng}</text>"""
    write("aqi-scale.svg", f"""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 96" width="1200" height="96" role="img" aria-label="AQI bands: Good 0 to 50, Moderate 51 to 100, Sensitive 101 to 150, Unhealthy 151 to 200, Very unhealthy 201 to 300, Hazardous 301 and above.">
  <rect x="1" y="1" width="1198" height="94" rx="14" fill="{BG}" stroke="{LINE}"/>{cells}
</svg>
""")


# ---------------------------------------------------------------- architecture
def box(x, y, w, h, title, lines, accent=False, dashed=False):
    stroke = ACCENT if accent else "#5B5347"
    fill = "#2A1A0C" if accent else CARD
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="{1.6 if accent else 1.2}"{dash}/>'
    out += f'<text x="{x + 16}" y="{y + 28}" font-family="{SANS}" font-size="15" font-weight="700" fill="{INK}">{title}</text>'
    for i, line in enumerate(lines):
        out += f'<text x="{x + 16}" y="{y + 52 + i * 20}" font-family="{MONO}" font-size="12.5" fill="{MUTED}">{line}</text>'
    return out


def arrow(d, dashed=False):
    dash = ' stroke-dasharray="5 5"' if dashed else ""
    return f'<path d="{d}" fill="none" stroke="#8A8174" stroke-width="1.4"{dash} marker-end="url(#ah)"/>'


def architecture():
    parts = []
    # column labels
    for x, label in ((40, "CLIENTS"), (430, "BACKEND (FASTAPI)"), (870, "DATA AND PROVIDERS")):
        parts.append(f'<text x="{x}" y="64" font-family="{MONO}" font-size="12" letter-spacing="3" fill="{ACCENT}">{label}</text>')
    # clients
    parts.append(box(40, 84, 310, 118, "Web app / PWA", ["React 19 + Vite + TypeScript", "Map, Trips, Alerts, Profile", "Leaflet map, forecast charts"], accent=True))
    parts.append(box(40, 226, 310, 100, "Mobile app (planned)", ["Same React bundle in Capacitor", "Android + iOS shell"], dashed=True))
    parts.append(box(40, 350, 310, 78, "Place search", ["Photon (OpenStreetMap) geocoder", "called from the browser"]))
    # backend
    parts.append(box(430, 84, 350, 148, "Routers", ["/api/environment · AQI, weather, traffic", "/api/forecast · 24 h hourly forecast", "/api/route · route exposure", "/users, /location · auth, profile, history"], accent=True))
    parts.append(box(430, 256, 350, 100, "ForecastService", ["PyTorch GRU / LSTM ensembles", "nearest station within 50 km", "interval bands + estimate flags"]))
    parts.append(box(430, 380, 350, 100, "Alert policy (planned)", ["one backend rule: aqi > threshold", "scheduled worker + push providers"], dashed=True))
    # data
    parts.append(box(870, 84, 290, 96, "SQLite  users.db", ["accounts, health profile,", "thresholds, exposure history"]))
    parts.append(box(870, 204, 290, 78, "InfluxDB (optional)", ["environmental + location series"]))
    parts.append(box(870, 306, 290, 96, "Station cache", ["hourly PM2.5 windows from", "OpenAQ station data"]))
    parts.append(box(870, 426, 290, 78, "Weather + traffic", ["TomTom traffic, weather feed"]))
    # arrows
    parts.append(arrow("M350 143 H430"))
    parts.append(arrow("M350 276 H390 V205 H430", dashed=True))
    parts.append(arrow("M605 232 V256"))
    parts.append(arrow("M780 130 H870"))
    parts.append(arrow("M780 170 H830 V243 H870"))
    parts.append(arrow("M780 306 H870"))
    parts.append(arrow("M605 356 V380", dashed=True))
    parts.append(arrow("M780 200 H810 V465 H870"))
    body = "\n  ".join(parts)
    write("architecture.svg", f"""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 540" width="1200" height="540" role="img" aria-label="Architecture: the React web app calls FastAPI routers, which use a PyTorch forecast service, SQLite, optional InfluxDB, an OpenAQ station cache and weather and traffic providers. A Capacitor mobile app and an alert policy worker are planned.">
  <defs>
    <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#8A8174"/></marker>
  </defs>
  <rect x="1" y="1" width="1198" height="538" rx="16" fill="{BG}" stroke="{LINE}"/>
  <text x="40" y="38" font-family="{SANS}" font-size="20" font-weight="700" fill="{INK}">One backend decides. Every client just displays.</text>
  {body}
</svg>
""")


banner()
for n, t, f in SECTIONS:
    section(n, t, f)
scale()
architecture()
print("wrote", sorted(p.name for p in OUT.iterdir()))
