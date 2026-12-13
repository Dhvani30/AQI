<div align="center">

<img src="docs/assets/banner.svg" alt="AirTint. Hyperlocal air quality, forecasts and alerts tuned to your health threshold." width="100%">

<br>

![React](https://img.shields.io/badge/React_19-0E0C0A?style=flat-square&logo=react&logoColor=61DAFB&labelColor=0E0C0A&color=3A342C)
![TypeScript](https://img.shields.io/badge/TypeScript-0E0C0A?style=flat-square&logo=typescript&logoColor=3178C6&labelColor=0E0C0A&color=3A342C)
![Vite](https://img.shields.io/badge/Vite-0E0C0A?style=flat-square&logo=vite&logoColor=FBBF24&labelColor=0E0C0A&color=3A342C)
![FastAPI](https://img.shields.io/badge/FastAPI-0E0C0A?style=flat-square&logo=fastapi&logoColor=34D399&labelColor=0E0C0A&color=3A342C)
![PyTorch](https://img.shields.io/badge/PyTorch-0E0C0A?style=flat-square&logo=pytorch&logoColor=FB923C&labelColor=0E0C0A&color=3A342C)
![SQLite](https://img.shields.io/badge/SQLite-0E0C0A?style=flat-square&logo=sqlite&logoColor=7DD3FC&labelColor=0E0C0A&color=3A342C)
![InfluxDB](https://img.shields.io/badge/InfluxDB-optional-0E0C0A?style=flat-square&logo=influxdb&logoColor=A78BFA&labelColor=0E0C0A&color=3A342C)
![Leaflet](https://img.shields.io/badge/Leaflet-0E0C0A?style=flat-square&logo=leaflet&logoColor=34D399&labelColor=0E0C0A&color=3A342C)

**[Overview](#overview)** &nbsp;·&nbsp; **[What it does](#what-it-does)** &nbsp;·&nbsp; **[How it works](#how-it-works)** &nbsp;·&nbsp; **[Get running](#get-running)** &nbsp;·&nbsp; **[Data and credits](#data-and-credits)**

</div>

<br>

> **Know what you are breathing now, and what you may breathe tomorrow.**
> AirTint reads nearby monitoring stations, forecasts the next 24 hours, and compares conditions with a limit based on your health profile.

<br>

<img src="docs/assets/section-01-overview.svg" alt="Section 01: Overview" width="100%">

AirTint is a location-aware air-quality web app. It shows nearby AQI and monitoring stations on a map, hourly forecasts, route exposure comparisons, and personalized alerts. Browser location is requested only with your permission.

<img src="docs/assets/aqi-scale.svg" alt="AQI bands: Good 0 to 50, Moderate 51 to 100, Sensitive 101 to 150, Unhealthy 151 to 200, Very unhealthy 201 to 300, Hazardous 301 and above." width="100%">

<br>

<img src="docs/assets/section-02-features.svg" alt="Section 02: What it does" width="100%">

| Area | What it does |
| :-- | :-- |
| **Map** | Nearby monitoring stations, current AQI and a confidence description for the spatial estimate |
| **Pollutants and conditions** | Pollutant readings, weather and traffic information when providers return data |
| **24-hour forecast** | Hourly AQI from the registered PyTorch GRU/LSTM ensemble, with uncertainty bounds and clear estimate or stale-data labels |
| **Personal alerts** | Compares current and forecast AQI with a threshold derived from your health profile |
| **Trips** | Compares route air-quality exposure, peak AQI, time-weighted AQI and time above AQI limits for supported travel modes |
| **Exposure history** | Review or delete saved exposure history for your account |
| **Accounts and themes** | Sign in, edit profile and health settings, and use light, dark or system appearance |

### Personal thresholds

The lowest selected health threshold applies. An alert means AQI is **strictly above** the threshold.

| Profile | Alert threshold (US AQI) |
| :-- | :--: |
| Asthma | **50** |
| Elderly | **75** |
| Children in the household | **75** |
| Custom limit | Your configured value when no sensitivity option is selected |
| No sensitivity selection | **100** |

<br>

<img src="docs/assets/section-03-how-it-works.svg" alt="Section 03: How it works" width="100%">

<img src="docs/assets/architecture.svg" alt="AirTint architecture: React frontend connects to FastAPI backend, forecast model, SQLite, optional InfluxDB, station cache and data providers." width="100%">

### How the forecast is made

1. The service searches for station readings within **50 km** and uses cached hourly PM2.5-derived AQI inputs.
2. A full model forecast needs 24 consecutive observed hours; gaps are not silently filled with fabricated observations.
3. The registered ensemble predicts the next 24 hours and calibrated bounds describe uncertainty.
4. If a suitable window is unavailable, the response explains the limitation or returns a clearly labelled fallback estimate when possible.

Cached readings can be up to 72 hours old. The app labels stale inputs and estimates so they are distinguishable from a forecast based on recent observations. Forecasts can be wrong and are not medical advice.

<br>

<img src="docs/assets/section-04-built-with.svg" alt="Section 04: Built with" width="100%">

| Layer | Technology |
| :-- | :-- |
| **Frontend** | React 19, TypeScript, Vite, Leaflet and react-leaflet |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic and HTTPX |
| **Forecasting** | PyTorch GRU/LSTM ensemble, NumPy and pandas; registered model files in `ml/model_registry/` |
| **Accounts and local data** | SQLite |
| **Optional time series** | InfluxDB Cloud |
| **External data** | WAQI, OpenAQ, OpenWeatherMap, TomTom, OSRM fallback and Photon place search |

<br>

<img src="docs/assets/section-05-get-running.svg" alt="Section 05: Get running" width="100%">

**Requirements:** Python 3.10 or newer (3.11+ recommended), Node.js and npm. InfluxDB is optional. Provider credentials are needed for the live data sources you plan to use.

### 1. Install backend dependencies

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2. Configure the backend

Create `backend/.env`. Keep real credentials private; `.env` files are ignored by Git.

```dotenv
WAQI_API_TOKEN=your-waqi-token
OPENAQ_API_KEY=your-openaq-key
OPENWEATHERMAP_API_KEY=your-openweathermap-key
TOMTOM_API_KEY=your-tomtom-key

# Optional time-series storage
INFLUXDB_URL=https://your-instance.example
INFLUXDB_TOKEN=your-influxdb-token
INFLUXDB_ORG=your-influxdb-org
INFLUXDB_BUCKET=aqi_data

# Optional: set this to a persistent mounted directory when deploying the API
# AIR_TINT_DATA_DIR=/var/data
# CORS_ORIGINS=https://your-app.vercel.app

# Required for authenticated endpoints; use a random secret of at least 32 bytes
JWT_SECRET=replace-with-a-random-secret-at-least-32-bytes-long

```

SQLite databases and local caches are created by the backend as needed. Model forecasts use the registered assets in `ml/model_registry/versions/`.

### 3. Start the backend

In a terminal, from the `backend` directory:

```powershell
uvicorn main:app --reload --reload-dir . --reload-dir ../ml
```

### 4. Start the frontend

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open the local URL printed by Vite. The dev server proxies API requests to `http://127.0.0.1:8000`. Geolocation requires browser permission; localhost is considered a secure context by modern browsers.

### Useful commands

Run these frontend commands from `frontend/`:

```powershell
npm run build
npm run lint
npm run preview
```

Optional verification scripts run from the repository root after installing their dependencies:

```powershell
python scripts/verify_database.py
python scripts/e2e_test.py
```

FastAPI's interactive API documentation is available at `http://127.0.0.1:8000/docs`. Main routes include `/api/environment/combined`, `/api/aqi/current`, `/api/aqi/stations`, `/api/aqi/estimate`, `/api/forecast/aqi`, `/api/route/exposure` and `/location/exposure-history`. Authenticated routes require a bearer token.

### Deploy the frontend to Vercel

The Vercel project serves the Vite frontend. The FastAPI API must be deployed separately to a host that provides persistent storage for SQLite. Vercel Functions have a read-only filesystem with temporary scratch space, so the current account and exposure databases cannot safely live there.

1. Push this repository to GitHub or another Vercel-connected Git provider, then import it into Vercel.
2. Set the Vercel **Root Directory** to `frontend`. The checked-in `frontend/vercel.json` configures the Vite build, static output and SPA route fallback.
3. Add the frontend environment variable `VITE_API_BASE_URL` with the HTTPS origin of the deployed API, such as `https://api.example.com` (no trailing slash). Set it for Production and Preview as needed, then redeploy. Do not put secrets in `VITE_*` variables; frontend variables are public.
4. Deploy the backend on a Python host with a persistent disk or mounted volume. Install dependencies from the repository root with `pip install -r requirements-backend.txt`; start the service from `backend/` with `uvicorn main:app --host 0.0.0.0 --port $PORT`.
5. On the API host, set `AIR_TINT_DATA_DIR` to the persistent mount path, `CORS_ORIGINS` to the exact Vercel site origin (for example `https://your-app.vercel.app`), `JWT_SECRET` to a random secret, and the provider credentials needed by your enabled data sources. Keep secrets only in the backend host's environment settings.
6. Confirm the deployed API's `/health` endpoint is reachable over HTTPS, then redeploy the Vercel frontend after setting its API URL.

`data/india/station_table.csv` is included for forecast station coordinates. The much larger `data/india/clean/` archive is local and ignored by Git, so archive-backed historical data is not included in a fresh deployment unless you provision it separately.

<br>

<img src="docs/assets/section-06-roadmap.svg" alt="Section 06: Project status" width="100%">

- [x] Current AQI, pollutants and nearby stations on a map
- [x] 24-hour forecast with uncertainty ranges and reliability labels
- [x] Personal thresholds and forecast alerts
- [x] Route comparison by air-quality exposure
- [x] Exposure history
- [ ] Native Android and iOS applications using Capacitor

<br>

<img src="docs/assets/section-07-credits.svg" alt="Section 07: Data and credits" width="100%">

- Air-quality readings from [WAQI](https://aqicn.org/) and station data from [OpenAQ](https://openaq.org/).
- Place search by [Photon](https://photon.komoot.io/) and map data by [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
- Maps rendered with [Leaflet](https://leafletjs.com/).
- Weather and traffic use OpenWeatherMap and TomTom when configured; OSRM provides a route fallback.

For implementation details, see [technical documentation](docs/TECHNICAL_DOCUMENTATION.md), [milestone 2 documentation](docs/MILESTONE2_TECHNICAL_DOCUMENTATION.md), and the [submission checklist](submission/CHECKLIST.md).

AirTint provides environmental information, not medical advice. AQI readings and forecasts can be incomplete or wrong.

<br>

<div align="center">
<sub>Built so that the air you breathe is never a surprise.</sub>
</div>
