export type PollutantKey = 'pm25' | 'pm10' | 'no2' | 'o3' | 'co';

export interface PollutantReading {
  value: number | null;
  unit: string;
}

export type Pollutants = Record<PollutantKey, PollutantReading>;

export interface WaqiAqiData {
  aqi: number | string | null;
  dominentpol?: string | null;
  city?: { name?: string; geo?: [number, number] };
  time?: { iso?: string; s?: string; v?: number };
}

export interface WeatherInfo {
  temperature: number | null;
  humidity: number | null;
  pressure: number | null;
  weather: string | null;
  wind_speed: number | null;
  wind_direction: number | null;
}

export interface TrafficInfo {
  status?: 'ok' | 'unavailable';
  reason?: string | null;
  label?: 'Light' | 'Moderate' | 'Heavy' | null;
  source?: 'tomtom' | 'historical_tomtom_model' | 'time_of_day_fallback';
  training_samples?: number | null;
  slowdown_pct?: number | null;
  segments_used?: number;
  average_current_speed?: number | null;
  is_estimate?: boolean;
  current_speed: number | null;
  free_flow_speed: number | null;
  traffic_index: number | null;
  confidence: 'high' | 'medium' | 'low' | null;
  road_closed: boolean | null;
  jam_factor: number | null;
  speed_limit: number | null;
}

export interface ServiceQuality {
  status: 'ok' | 'unavailable';
  message: string | null;
}

export interface AqiSpatialQuality extends ServiceQuality {
  method: 'station_direct' | 'idw_interpolated' | 'nearest_station_far' | 'no_data';
  nearest_station_km: number | null;
  confidence: 'high' | 'medium' | 'low' | 'none';
  stations_used: number;
  search_radius_km: number;
}

export interface CombinedEnvironmentResponse {
  location: { lat: number; lon: number };
  aqi: WaqiAqiData | null;
  weather: WeatherInfo | null;
  traffic: TrafficInfo | null;
  timestamp: number;
  pollutants: Pollutants;
  source_timestamp: string | null;
  request_timestamp: string;
  data_quality: {
    aqi: AqiSpatialQuality;
    weather: ServiceQuality;
    traffic: ServiceQuality;
    method: AqiSpatialQuality['method'];
    nearest_station_km: number | null;
    confidence: AqiSpatialQuality['confidence'];
  };
  stations: StationInfo[];
}

export interface AqiForecastPoint {
  timestamp: string;
  hour_ahead: number;
  aqi: number;
  lower: number | null;
  upper: number | null;
  is_estimate?: boolean;
  category: string;
  color_name: string;
  guidance: { general_public?: string; sensitive_groups?: string };
}

export interface AqiForecastResponse {
  status?: string;
  reason_code?: string | null;
  reason?: string | null;
  source_label?: string | null;
  source_url?: string | null;
  is_stale?: boolean;
  is_estimate?: boolean;
  is_model_forecast?: boolean;
  estimate_reason?: string | null;
  forecast: AqiForecastPoint[];
  data_source: 'live' | 'archive';
  data_as_of?: string | null;
  forecast_from?: string | null;
  hours_old?: number | null;
  interpolated_hours?: number;
}

export interface StationInfo {
  uid: number;
  name: string;
  latitude: number;
  longitude: number;
  aqi: number | string | null;
  dominant_pollutant?: string | null;
  pollutants: Pollutants;
  source_timestamp: string | null;
  distance_km: number;
}

export interface ExposureRecordInput {
  latitude: number;
  longitude: number;
  aqi: number;
  source_timestamp: string;
  location_label: string | null;
  quality_method: AqiSpatialQuality['method'] | null;
  confidence: AqiSpatialQuality['confidence'] | null;
}

export interface ExposureRecord extends ExposureRecordInput {
  id: number;
  recorded_at: string;
}

export interface ExposureHistorySummary {
  average_aqi: number | null;
  peak_aqi: number | null;
  above_threshold_count: number | null;
}

export interface ExposureDailySummary {
  date: string;
  average_aqi: number;
  peak_aqi: number;
  samples: number;
}

export interface ExposureHistoryResponse {
  records: ExposureRecord[];
  total: number;
  summary: ExposureHistorySummary;
  daily: ExposureDailySummary[];
  days: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface PlaceSuggestion {
  label: string;
  latitude: number;
  longitude: number;
}

export interface RouteExposureRequest {
  origin: { lat: number; lon: number };
  destination: { lat: number; lon: number };
  depart_at: string;
  travel_mode: 'car' | 'walking' | 'bicycle';
}

export type RouteGeometryPoint = [number, number];

export interface RouteExposureRoute {
  id: string;
  distance_m: number;
  duration_s: number;
  routing_provider: string;
  traffic_aware: boolean;
  traffic_delay_s: number | null;
  no_traffic_duration_s: number | null;
  exposure_status: string;
  exposure: {
    time_weighted_mean_aqi: number | null;
    peak_aqi: number | null;
    minutes_above_100: number | null;
    minutes_above_150: number | null;
    coverage_pct: number;
    aqi_minutes: number | null;
  };
  recommendation: { recommended: boolean; reason: string };
  data_source: string;
  warnings: string[];
  geometry: RouteGeometryPoint[];
  segments: Array<{
    segment_id: number;
    aqi: number | null;
    coverage_status: 'covered' | 'no_data';
    reason: string | null;
    data_source: string | null;
  }>;
}

export interface RouteExposureResponse {
  status: 'ok';
  origin: { lat: number; lon: number };
  destination: { lat: number; lon: number };
  depart_at: string;
  as_of: string;
  data_source: string;
  travel_mode: RouteExposureRequest['travel_mode'];
  recommendation: { route_id: string; reason: string };
  routing_provider: string[];
  routes: RouteExposureRoute[];
  message: string;
}

import { authFetch } from './auth';
import type { Advisory } from './auth';

export type { Advisory, HealthProfile, UserProfile } from './auth';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  return readJson<T>(response);
}

async function requestAuthenticatedJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  return readJson<T>(await authFetch(path, init));
}

async function readJson<T>(response: Response): Promise<T> {
  const body = await response.json().catch(() => null) as unknown;
  if (!response.ok) {
    const detail = typeof body === 'object' && body !== null && 'detail' in body
      ? body.detail
      : null;
    const detailMessage = typeof detail === 'object' && detail !== null && 'message' in detail
      ? detail.message
      : null;
    const message = typeof detail === 'string'
      ? detail
      : typeof detailMessage === 'string'
        ? detailMessage
        : `Request failed with HTTP ${response.status}`;
    throw new ApiError(message, response.status);
  }
  return body as T;
}

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  return requestJson<T>(path, { signal });
}

export function getCombinedEnvironment(
  lat: number,
  lon: number,
  signal: AbortSignal,
): Promise<CombinedEnvironmentResponse> {
  const query = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  return getJson<CombinedEnvironmentResponse>(`/api/environment/combined?${query}`, signal);
}

export function getTraffic(
  lat: number,
  lon: number,
  signal: AbortSignal,
): Promise<TrafficInfo> {
  const query = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  return getJson<TrafficInfo>(`/api/environment/traffic?${query}`, signal);
}

export function getAqiForecast(
  lat: number,
  lon: number,
  signal: AbortSignal,
  asOf?: string,
  fallbackAqi?: number | null,
): Promise<AqiForecastResponse> {
  const query = new URLSearchParams({ lat: String(lat), lon: String(lon), hours: '24' });
  if (asOf) query.set('as_of', asOf);
  if (fallbackAqi !== null && fallbackAqi !== undefined) query.set('fallback_aqi', String(fallbackAqi));
  return getJson<AqiForecastResponse>(`/api/forecast/aqi?${query}`, signal);
}

export function getStations(
  lat: number,
  lon: number,
  signal: AbortSignal,
): Promise<{ stations: StationInfo[] }> {
  const query = new URLSearchParams({ lat: String(lat), lon: String(lon), radius_km: '25' });
  return getJson<{ stations: StationInfo[] }>(`/api/aqi/stations?${query}`, signal);
}

export async function searchPlaces(query: string, signal: AbortSignal): Promise<PlaceSuggestion[]> {
  const coordinate = query.trim().match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (coordinate) {
    const latitude = Number(coordinate[1]);
    const longitude = Number(coordinate[2]);
    if (latitude >= -90 && latitude <= 90 && longitude >= -180 && longitude <= 180) {
      return [{
        label: `Coordinates ${latitude.toFixed(5)}, ${longitude.toFixed(5)}`,
        latitude,
        longitude,
      }];
    }
  }

  const url = new URL('https://photon.komoot.io/api/');
  url.searchParams.set('q', query);
  url.searchParams.set('limit', '5');
  const response = await fetch(url, { signal, headers: { Accept: 'application/json' } });
  const payload = await readJson<{
    features?: Array<{
      geometry?: { coordinates?: unknown };
      properties?: {
        name?: string;
        street?: string;
        district?: string;
        city?: string;
        state?: string;
        country?: string;
      };
    }>;
  }>(response);

  return (payload.features ?? []).flatMap((feature) => {
    const coordinates = feature.geometry?.coordinates;
    if (!Array.isArray(coordinates) || coordinates.length < 2) return [];
    const longitude = Number(coordinates[0]);
    const latitude = Number(coordinates[1]);
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return [];

    const properties = feature.properties ?? {};
    const name = properties.name ?? properties.street ?? properties.district ?? properties.city;
    if (!name) return [];
    const context = [properties.city, properties.state, properties.country]
      .filter((part) => part && part !== name);
    return [{
      label: [name, ...context].join(', '),
      latitude,
      longitude,
    }];
  });
}

export function getRouteExposure(
  request: RouteExposureRequest,
  signal: AbortSignal,
): Promise<RouteExposureResponse> {
  return requestJson<RouteExposureResponse>('/api/route/exposure', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  });
}

export function evaluateAqi(aqi: number, signal?: AbortSignal): Promise<Advisory> {
  return requestAuthenticatedJson('/users/me/evaluate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ aqi }),
    signal,
  });
}

export function saveLocationHistory(
  latitude: number,
  longitude: number,
  username: string,
): Promise<{ stored: boolean }> {
  const query = new URLSearchParams({ username });
  return requestAuthenticatedJson(`/location/update?${query}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ latitude, longitude }),
  });
}

export function recordExposure(
  reading: ExposureRecordInput,
): Promise<ExposureRecord> {
  return requestAuthenticatedJson<ExposureRecord>('/location/exposure-history', {
    method: 'POST',
    body: JSON.stringify(reading),
  });
}

export function getExposureHistory(
  days: number,
  limit: number,
  offset: number,
  signal: AbortSignal,
): Promise<ExposureHistoryResponse> {
  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
    offset: String(offset),
  });
  return requestAuthenticatedJson<ExposureHistoryResponse>(
    `/location/exposure-history?${query}`,
    { signal },
  );
}

export function clearExposureHistory(): Promise<{ deleted: number }> {
  return requestAuthenticatedJson('/location/exposure-history', { method: 'DELETE' });
}
