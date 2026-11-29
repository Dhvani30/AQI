"""Small, dependency-light spatial estimates for station AQI observations."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import pandas as pd
from pathlib import Path
import json


EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2, lon2) -> np.ndarray:
    """Return great-circle distances in kilometres from one point to arrays of points."""
    lat1_rad = math.radians(float(lat1))
    lon1_rad = math.radians(float(lon1))
    lat2_rad = np.radians(np.asarray(lat2, dtype=np.float64))
    lon2_rad = np.radians(np.asarray(lon2, dtype=np.float64))
    delta_lat = lat2_rad - lat1_rad
    delta_lon = lon2_rad - lon1_rad
    term = np.sin(delta_lat / 2.0) ** 2 + math.cos(lat1_rad) * np.cos(lat2_rad) * np.sin(delta_lon / 2.0) ** 2
    term = np.clip(term, 0.0, 1.0)
    return 2.0 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(term))


def idw_estimate(
    lat: float,
    lon: float,
    stations: pd.DataFrame,
    power: float = 2,
    k: int | None = None,
    max_radius_km: float | None = None,
) -> float:
    """Estimate AQI using inverse-distance weighting from station rows.

    ``stations`` must contain ``latitude``, ``longitude`` and ``aqi_pm25``.
    For distances d_i in kilometres, weights are w_i = 1 / d_i**power and
    the estimate is sum(w_i * AQI_i) / sum(w_i). If the requested point is
    less than 0.1 km from a station, that station's observed AQI is returned
    directly. Optional k limits the estimate to the nearest k stations, and
    max_radius_km excludes stations beyond that distance. Returns NaN when
    no usable station remains.
    """
    if power <= 0:
        raise ValueError("power must be greater than zero")
    if k is not None and k < 1:
        raise ValueError("k must be None or a positive integer")
    if max_radius_km is not None and max_radius_km < 0:
        raise ValueError("max_radius_km must be non-negative")
    needed = {"latitude", "longitude", "aqi_pm25"}
    missing = needed.difference(stations.columns)
    if missing:
        raise ValueError(f"stations is missing columns: {', '.join(sorted(missing))}")
    if stations.empty:
        return float("nan")

    coords = stations[["latitude", "longitude", "aqi_pm25"]].to_numpy(dtype=np.float64, copy=True)
    valid = np.isfinite(coords).all(axis=1)
    coords = coords[valid]
    if not len(coords):
        return float("nan")

    distances = haversine_km(lat, lon, coords[:, 0], coords[:, 1])
    coincident = np.flatnonzero(distances < 0.1)
    if len(coincident):
        return float(coords[coincident[np.argmin(distances[coincident])], 2])

    if max_radius_km is not None:
        keep = distances <= max_radius_km
        distances, coords = distances[keep], coords[keep]
    if not len(distances):
        return float("nan")
    if k is not None and len(distances) > k:
        nearest = np.argpartition(distances, k - 1)[:k]
        distances, coords = distances[nearest], coords[nearest]
    weights = 1.0 / np.power(distances, power)
    return float(np.dot(weights, coords[:, 2]) / weights.sum())


def _local_xy(latitudes: np.ndarray, longitudes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Project a compact local station set to east/north kilometres."""
    center_lat = float(np.mean(latitudes))
    center_lon = float(np.mean(longitudes))
    x = EARTH_RADIUS_KM * np.cos(np.radians(center_lat)) * np.radians(longitudes - center_lon)
    y = EARTH_RADIUS_KM * np.radians(latitudes - center_lat)
    return x, y


def kriging_estimate(lat, lon, stations, variogram="spherical", variogram_parameters=None):
    """Ordinary kriging estimate using PyKrige and local east/north kilometres.

    With ``variogram_parameters=None``, PyKrige fits the chosen variogram to
    the supplied hour's observations. To reuse a pooled fit, pass PyKrige's
    parameter dictionary with ``sill``, ``range``, and ``nugget`` keys.
    """
    required = {"latitude", "longitude", "aqi_pm25"}
    missing = required.difference(stations.columns)
    if missing:
        raise ValueError(f"stations is missing columns: {', '.join(sorted(missing))}")
    values = stations[["latitude", "longitude", "aqi_pm25"]].to_numpy(dtype=np.float64, copy=True)
    values = values[np.isfinite(values).all(axis=1)]
    if len(values) < 3:
        return float("nan")
    d = haversine_km(lat, lon, values[:, 0], values[:, 1])
    coincident = np.flatnonzero(d < 0.1)
    if len(coincident):
        return float(values[coincident[np.argmin(d[coincident])], 2])
    x, y = _local_xy(values[:, 0], values[:, 1])
    center_lat = float(np.mean(values[:, 0]))
    center_lon = float(np.mean(values[:, 1]))
    target_x = EARTH_RADIUS_KM * np.cos(np.radians(center_lat)) * np.radians(float(lon) - center_lon)
    target_y = EARTH_RADIUS_KM * np.radians(float(lat) - center_lat)
    try:
        from pykrige.ok import OrdinaryKriging
    except ImportError as exc:
        raise ImportError("PyKrige is required for ordinary kriging") from exc
    model = OrdinaryKriging(
        x, y, values[:, 2], variogram_model=variogram,
        variogram_parameters=variogram_parameters, coordinates_type="euclidean",
        pseudo_inv=True, exact_values=True, verbose=False, enable_plotting=False,
    )
    estimate, _variance = model.execute("points", np.asarray([target_x]), np.asarray([target_y]))
    return float(np.asarray(estimate).reshape(-1)[0])


def _load_hour_stations(timestamp=None, station_ids=None) -> tuple[pd.DataFrame, pd.Timestamp | None]:
    """Read one UTC hour from India station parquet files, never the full archive."""
    root = Path(__file__).resolve().parents[1]
    source = root / "data" / "india" / "station_table.csv"
    if not source.exists():
        raise FileNotFoundError(f"Missing station table: {source}")
    requested = pd.Timestamp(timestamp).tz_localize("UTC") if timestamp is not None and pd.Timestamp(timestamp).tzinfo is None else (pd.Timestamp(timestamp).tz_convert("UTC") if timestamp is not None else None)
    requested = requested.floor("h") if requested is not None else None
    coordinates = _load_station_coordinates()
    if requested is None:
        # Station table is ordered by metadata; use the most recently available last hour.
        end_col = pd.read_csv(source, usecols=["last_timestamp"])["last_timestamp"]
        requested = pd.to_datetime(end_col, utc=True, errors="coerce").max().floor("h")
    if requested is None or pd.isna(requested):
        return pd.DataFrame(columns=["station_id", "latitude", "longitude", "aqi_pm25"]), None
    records = []
    archive = root / "data" / "india" / "clean"
    ids = coordinates["station_id"].astype(int).tolist() if station_ids is None else [int(sid) for sid in station_ids]
    for sid in ids:
        path = archive / f"station_id={sid}" / "part-0.parquet"
        if not path.exists():
            continue
        try:
            row = pd.read_parquet(path, columns=["timestamp", "aqi_pm25"])
            times = pd.to_datetime(row["timestamp"], utc=True, errors="coerce").dt.floor("h")
            match = row.loc[times == requested, "aqi_pm25"].dropna()
            if not match.empty:
                coord = coordinates.loc[coordinates.station_id == sid].iloc[0]
                records.append({"station_id": sid, "latitude": float(coord.latitude), "longitude": float(coord.longitude),
                                "aqi_pm25": float(match.iloc[-1])})
            del row
        except (OSError, ValueError, KeyError):
            continue
    return pd.DataFrame.from_records(records, columns=["station_id", "latitude", "longitude", "aqi_pm25"]), requested


@lru_cache(maxsize=1)
def _load_station_coordinates() -> pd.DataFrame:
    """Cache the compact India station coordinate table."""
    root = Path(__file__).resolve().parents[1]
    source = root / "data" / "india" / "station_table.csv"
    frame = pd.read_csv(source, usecols=["station_id", "latitude", "longitude"])
    for name in ("station_id", "latitude", "longitude"):
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
    return frame.dropna(subset=["station_id", "latitude", "longitude"]).drop_duplicates("station_id").reset_index(drop=True)


def _stations_with_values(station_values) -> pd.DataFrame:
    """Join caller-provided station AQI values to the cached station coordinates."""
    coordinates = _load_station_coordinates()
    if not isinstance(station_values, dict):
        raise ValueError("station_values must map station_id to an AQI value or value/source object")
    values = []
    for station_id, item in station_values.items():
        if isinstance(item, dict):
            raw = item.get("aqi", item.get("value"))
        else:
            raw = item
        try:
            number = float(raw)
        except (TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(number):
            values.append({"station_id": int(station_id), "aqi_pm25": number})
    if not values:
        return pd.DataFrame(columns=["station_id", "latitude", "longitude", "aqi_pm25"])
    return pd.DataFrame.from_records(values).merge(coordinates, on="station_id", how="inner")


def load_station_observations(station_ids, timestamp) -> pd.DataFrame:
    """Load AQI for one UTC hour from only the requested station parquet files."""
    root = Path(__file__).resolve().parents[1]
    hour = pd.Timestamp(timestamp)
    hour = hour.tz_localize("UTC") if hour.tzinfo is None else hour.tz_convert("UTC")
    hour = hour.floor("h")
    coords = _load_station_coordinates().set_index("station_id")
    rows = []
    for raw_sid in station_ids:
        sid = int(raw_sid)
        path = root / "data" / "india" / "clean" / f"station_id={sid}" / "part-0.parquet"
        if not path.exists() or sid not in coords.index:
            continue
        try:
            frame = pd.read_parquet(path, columns=["timestamp", "aqi_pm25"])
            time_col = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce").dt.floor("h")
            values = frame.loc[time_col == hour, "aqi_pm25"].dropna()
            if not values.empty:
                loc = coords.loc[sid]
                rows.append({"station_id": sid, "latitude": float(loc.latitude), "longitude": float(loc.longitude),
                             "aqi_pm25": float(values.iloc[-1])})
            del frame
        except (OSError, ValueError, KeyError):
            continue
    return pd.DataFrame.from_records(rows, columns=["station_id", "latitude", "longitude", "aqi_pm25"])


def estimate_aqi(lat, lon, timestamp=None, method="auto", station_values=None) -> dict:
    """Estimate an hourly AQI at a point, rejecting inadequate station coverage."""
    if station_values is None:
        coordinates = _load_station_coordinates()
        all_distances = haversine_km(lat, lon, coordinates.latitude.to_numpy(), coordinates.longitude.to_numpy())
        nearby = coordinates.loc[all_distances <= 50].copy()
        nearby["_distance"] = all_distances[all_distances <= 50]
        station_ids = nearby.sort_values("_distance").head(8).station_id.astype(int).tolist()
        stations, used_hour = _load_hour_stations(timestamp, station_ids=station_ids)
    else:
        stations = _stations_with_values(station_values)
        used_hour = pd.Timestamp(timestamp) if timestamp is not None else None
    stations = stations.dropna(subset=["latitude", "longitude", "aqi_pm25"])
    n_reporting = len(stations)
    base = {"value": None, "method": method, "n_stations_used": n_reporting,
            "nearest_station_km": None, "confidence": "low", "message": ""}
    if n_reporting:
        distances = haversine_km(lat, lon, stations["latitude"].to_numpy(), stations["longitude"].to_numpy())
        nearest = float(distances.min())
        base["nearest_station_km"] = nearest
        base["confidence"] = "high" if nearest < 5 else ("medium" if nearest < 15 else "low")
    if n_reporting < 3:
        base["message"] = f"Insufficient coverage: only {n_reporting} stations report; at least 3 are required."
        return base
    if base["nearest_station_km"] > 25:
        base["message"] = f"Insufficient coverage: nearest station is {base['nearest_station_km']:.2f} km away (maximum 25 km)."
        return base
    stations = stations.loc[distances <= 25].copy()
    base["n_stations_used"] = len(stations)
    if len(stations) < 3:
        base["message"] = f"Insufficient coverage: only {len(stations)} stations are within 25 km; at least 3 are required."
        return base
    selected_method = method.lower()
    parameters = None
    power, k = 1, None
    if selected_method == "auto":
        config_path = Path(__file__).resolve().parent / "outputs" / "spatial_config.json"
        if config_path.exists():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            selected_method = config.get("selected_method", "idw")
            parameters = config.get("kriging_parameters")
            power = int(config.get("idw_power", 1)); k = config.get("idw_k")
        else:
            selected_method = "idw"
    try:
        if selected_method == "idw":
            value = idw_estimate(lat, lon, stations, power=power, k=k, max_radius_km=25)
        elif selected_method in {"kriging", "ordinary_kriging"}:
            value = kriging_estimate(lat, lon, stations, variogram="spherical", variogram_parameters=parameters)
            selected_method = "ordinary_kriging"
        else:
            raise ValueError("method must be 'auto', 'idw', or 'kriging'")
    except Exception as exc:
        if method.lower() == "auto":
            value = idw_estimate(lat, lon, stations, power=power, k=k, max_radius_km=25)
            selected_method = "idw (fallback)"
            base["message"] = f"Kriging was unavailable for this hour ({exc}); used IDW."
        else:
            base["message"] = f"Could not estimate AQI: {exc}"
            return base
    base["value"] = float(value) if np.isfinite(value) else None
    base["method"] = selected_method
    if not base["message"]:
        base["message"] = f"Estimated from {len(stations)} stations for {used_hour.isoformat() if used_hour is not None else 'the selected hour'}."
    return base
