<p align="center">
  <img src="docs/assets/banner.svg" alt="AirTint: Air, in color." width="100%">
</p>
 
<h3 align="center">AirTint turns live air-quality data into decisions:<br>what to breathe, when to go out, which route to take.</h3>
 
<p align="center">
  <img alt="React" src="https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white">
  <img alt="Vite" src="https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white">
  <img alt="PyTorch" src="https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white">
  <img alt="Status" src="https://img.shields.io/badge/status-internship%20project-FB923C?style=for-the-badge">
</p>
 
<p align="center">
  <a href="#01--about-airtint">About</a> ·
  <a href="#02--what-you-can-explore">Features</a> ·
  <a href="#04--a-look-inside">Screenshots</a> ·
  <a href="#05--get-airtint-running">Run it</a> ·
  <a href="#07--how-the-signals-flow">Architecture</a> ·
  <a href="#11--status-and-honest-limitations">Limitations</a>
</p>
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 01 · About AirTint
 
AirTint is a location-aware air-quality web app. It combines nearby AQI readings and monitoring stations with weather and traffic context, 24-hour forecasts, health-profile thresholds, route exposure comparisons and saved exposure history.
 
The whole interface is tinted by the **real current AQI**: the accent color, the logo and the glass orb shift with the six bands below. Air, in color.
 
<p align="center">
  <img src="docs/assets/Six%20adaptive%20atmospheres.png" alt="The six AirTint logo and theme states, from Good through Hazardous AQI" width="100%">
</p>
 
> AirTint reports environmental information and forecasts. It is not medical advice.
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 02 · What you can explore
 
| Feature | What it helps you do |
| --- | --- |
| **Live map and stations** | See AQI near you and at nearby monitoring stations. Location is requested only after you grant permission. |
| **24-hour forecast** | Check how the air is expected to change before you head out. Results are labeled as model, fallback, stale or unavailable. |
| **Route exposure** | Compare routes by how much pollution you would breathe, not just by travel time. |
| **Personal alert limits** | Set a threshold from your health profile and see when conditions cross it. |
| **Exposure history** | Review saved readings from your own trips and days (sign-in required). |
| **Adaptive AQI theme** | The accent, logo and orb follow the real current AQI. |
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 03 · How to read the numbers
 
**AQI bands**
 
| AQI | Band |
| --- | --- |
| 0–50 | Good |
| 51–100 | Moderate |
| 101–150 | Unhealthy for sensitive groups |
| 151–200 | Unhealthy |
| 201–300 | Very unhealthy |
| 300+ | Hazardous |
 
**Personal alert logic.** AirTint uses the *lowest* threshold among the health conditions you select:
 
| Profile | Threshold |
| --- | --- |
| Asthma | 50 |
| Elderly or children | 75 |
| Otherwise | Your custom value, or the default of 100 |
 
An alert triggers only when the AQI is **strictly greater** than your threshold.
 
**Forecast labels.** A model forecast needs a complete, continuous hourly input window. When that is missing, AirTint says so: results are labeled *fallback*, *stale* or *unavailable* instead of being shown as a full forecast.
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 04 · A look inside
 
<!-- Add your screenshots to docs/assets/screenshots/ using the exact file names below. -->
 
<table>
  <tr>
    <td colspan="2" align="center">
      <!-- Combined home/map and forecast feature -->
      <img src="docs/assets/forecast.svg" alt="AirTint home, AQI map and 24-hour forecast" width="100%"><br>
      <sub><b>Home, map and 24-hour forecast.</b> Check live AQI and stations, then see how air quality may change through the day.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <!-- CAPTURE: Route comparison with 3 routes (green cleanest, amber, red highest) -->
      <img src="docs/assets/trips.svg" alt="Route exposure comparison" width="100%"><br>
      <sub><b>Route exposure.</b> Cleaner routes in green, higher exposure in red.</sub>
    </td>
    <td width="50%" align="center">
      <!-- CAPTURE: Profile with health thresholds -->
      <img src="docs/assets/profile.png" alt="Profile and health limits" width="100%"><br>
      <sub><b>Profile and health limits.</b> Thresholds that match you.</sub>
    </td>
  </tr>
</table>
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 05 · Get AirTint running
 
Three steps. Run them from the repository root unless noted.
 
| Step | What you do |
| --- | --- |
| **1 · Prepare** | Create a Python virtual environment, install dependencies, add `backend/.env` |
| **2 · Start the API** | Run the FastAPI server from `backend/` |
| **3 · Start the frontend** | Install and run the Vite app from `frontend/` |
 
### Step 1 · Prepare the backend
 
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-backend.txt
```
 
<details>
<summary>macOS / Linux equivalent</summary>
 
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-backend.txt
```
</details>
 
Create `backend/.env` for your local secrets (see [Configuration](#06--configuration)). **Never commit that file.**
 
### Step 2 · Start the API
 
From `backend/`:
 
```powershell
python -m uvicorn main:app --reload --reload-dir . --reload-dir ../ml
```
 
### Step 3 · Start the frontend
 
From `frontend/`:
 
```powershell
npm ci
npm run dev
```
 
For local development, the Vite dev server runs on port 5173 and proxies API requests to `http://127.0.0.1:8000`. Production uses one Render service for both the frontend and API.
 
| What | URL |
| --- | --- |
| Frontend | `http://localhost:5173` |
| API root | `http://127.0.0.1:8000/` |
| Health check | `http://127.0.0.1:8000/health` |
| Interactive API docs | `http://127.0.0.1:8000/docs` |
| OpenAPI schema | `http://127.0.0.1:8000/openapi.json` |
 
Other frontend commands: `npm run build`, `npm run lint`, `npm run preview`.

### Deploy the full app as one Render service

The root `render.yaml` and `Dockerfile` build the React frontend and serve it from FastAPI. The site and API share one origin and one Render web service.

1. Push this repository to GitHub.
2. In Render, choose **New → Blueprint** and select the repository. Keep the repository root as the Blueprint root.
3. Apply the Blueprint. It creates one web service with a persistent disk mounted at `/var/data`; `AIR_TINT_DATA_DIR` and a generated `JWT_SECRET` are configured automatically.
4. Add any provider keys you use (`WAQI_API_TOKEN`, `OPENAQ_API_KEY`, `OPENWEATHERMAP_API_KEY`, or `TOMTOM_API_KEY`) in the service's Environment settings, then deploy.

After deployment, the service URL serves the app. The API remains available on that same URL at `/health` and `/docs`. The Blueprint uses a paid Render plan and disk so model inference has memory and SQLite user data persists across deployments.
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 06 · Configuration
 
Set these in `backend/.env` locally, or in your host's secret settings. No real values belong in this repository.
 
| Variable | Needed | Used for |
| --- | --- | --- |
| `JWT_SECRET` | Required | Signing auth tokens (at least 32 bytes) |
| `CORS_ORIGINS` | Optional | Comma-separated browser origins allowed to call the API. Same-origin deployment does not need this; local Vite origins are the default. |
| `WAQI_API_TOKEN` | Recommended | Current AQI and station data |
| `OPENAQ_API_KEY` | Recommended | Hourly station data used for forecasts |
| `OPENWEATHERMAP_API_KEY` | Optional | Weather context |
| `TOMTOM_API_KEY` | Optional | Live traffic context |
| `INFLUXDB_URL`, `INFLUXDB_TOKEN`, `INFLUXDB_ORG`, `INFLUXDB_BUCKET` | Optional | Writing environmental and location readings to InfluxDB |
| `AIR_TINT_DATA_DIR` | Optional | Data root on a persistent disk (stores the user database and live caches) |
 
Frontend variables:
 
| Variable | Used for |
| --- | --- |
| `VITE_API_BASE_URL` | Optional API origin for a separately hosted API. Leave empty for local proxying and the single-origin Render deployment. |
| `VITE_API_TARGET` | Local Vite proxy target for development |
 
> **Warning:** never put backend credentials in `VITE_*` variables. Vite embeds them in public client code.
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 07 · How the signals flow
 
<img src="docs/assets/architecture.svg" alt="AirTint architecture diagram" width="100%">
 
1. The browser asks for location only after you grant permission.
2. The React app calls the FastAPI backend for the current environment, nearby AQI and stations, forecasts, route exposure, profile and history.
3. The backend combines WAQI and OpenAQ air data with OpenWeatherMap and TomTom context when configured. Photon handles place search, and OSRM is the routing fallback.
4. OpenAQ hourly station values are cached in SQLite. The forecast service loads the registered GRU and LSTM models from `ml/model_registry/` and labels fallback, stale and unavailable results.
5. SQLite stores accounts and exposure history. InfluxDB is optional and only receives readings; it is not the account database.
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 08 · Tech stack
 
| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Forecast model | GRU + LSTM ensemble (PyTorch), registered in `ml/model_registry/` |
| Air and context data | WAQI, OpenAQ, OpenWeatherMap, TomTom |
| Search and routing | Photon, OSRM |
| Storage | SQLite, optional InfluxDB |
 
<details>
<summary><b>Project structure</b></summary>
 
```text
.
├── frontend/                  React app, styles and Vite config
├── backend/
│   ├── main.py                FastAPI app, CORS, routers, root and health routes
│   ├── router/                API routes
│   ├── services/              Providers, aggregation, forecast, spatial, auth and history
│   ├── model/                 Pydantic request models and schemas
│   └── tests/                 Unit and integration tests
├── ml/
│   └── model_registry/        Versioned model config, weights, metrics, interval calibration
├── data/india/station_table.csv   Forecast station coordinates
├── docs/assets/               README images
├── scripts/                   Local verification and end-to-end helpers
├── submission/                Milestone guide and checklist
├── Dockerfile                 Builds frontend and backend into one service image
├── render.yaml                Single-service Render deployment with persistent storage
├── requirements.txt           Core Python dependencies
├── requirements-backend.txt   Core plus backend forecast runtime
└── requirements-ml.txt        Model development and training
```
</details>
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 09 · API overview
 
Open `/docs` on a running API for exact fields and authentication requirements.
 
<details>
<summary><b>Main routes</b></summary>
 
| Route | What it does |
| --- | --- |
| `GET /health` | API status and optional InfluxDB connectivity |
| `GET /api/environment/combined` | Combined AQI, weather, traffic and source quality |
| `GET /api/environment/traffic` | Traffic data |
| `GET /api/aqi/current` | Current AQI from WAQI |
| `GET /api/aqi/stations` | Nearby WAQI stations |
| `GET /api/aqi/estimate` | Spatial AQI estimate |
| `GET /api/forecast/aqi` | Forecast output (optional auth adds your personal threshold) |
| `POST /api/route/exposure` | Route exposure comparison |
| `POST /auth/register`, `POST /auth/login` | Create an account and sign in |
| `GET /users/me` | Authenticated profile |
| `PUT /users/me/profile`, `PUT /users/me/health-profile` | Update profile and health profile |
| `POST /users/me/evaluate` | Personal advisory evaluation |
| `/location/...` | Location and exposure history |
| `GET /api/model/info` | Registered model information |
| `/api/cache/...` | Cache status and operations |
</details>
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 10 · Roadmap
 
- [x] Configure a single Render service to serve the frontend and API together
- [ ] Provision the archive data if historical forecasts are needed in production
- [ ] City-level analytics
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
## 11 · Status and honest limitations
 
- **Single-service deployment configured for Render.** The React frontend is built into the Docker image and served by FastAPI. `render.yaml` configures one web service and persistent storage at `/var/data`.
- **Persistent storage is required.** SQLite stores accounts and history, so a host without a persistent disk will lose them. Free Render web services do not support persistent disks.
- **Forecasts need a complete input window.** Without one, results are labeled fallback, stale or unavailable.
- **Large archive data is not in the repo.** `data/india/clean/` is ignored by Git, so archive-backed historical forecasts may be unavailable on a fresh deployment.
- **Push notifications were removed on purpose.** They are not part of the current product.
- **Heavier backend build.** `requirements-backend.txt` includes PyTorch. Use a plan with enough memory for inference.
- **Location is permission-gated.** The app does not assume a location.
 
<img src="docs/assets/divider.svg" alt="" width="100%">
 
