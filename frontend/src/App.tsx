import { useCallback, useEffect, useRef, useState } from 'react';
import type { CSSProperties } from 'react';

import { clearLastKnownLocation, useGeolocation } from './hooks/useGeolocation';
import {
  ApiError,
  evaluateAqi,
  getAqiForecast,
  getCombinedEnvironment,
  getTraffic,
  recordExposure,
  saveLocationHistory,
} from './services/api';
import type { AqiForecastResponse, CombinedEnvironmentResponse, StationInfo, TrafficInfo } from './services/api';
import { authFetch, clearSession, getSession, setSession } from './services/auth';
import type { Advisory, Session } from './services/auth';
import AlertsPage from './components/AlertsPage';
import type { AlertSnapshot } from './components/AlertsPage';
import AqiCard from './components/dashboard/AqiCard';
import DashboardLayout from './components/dashboard/DashboardLayout';
import LocationBanner from './components/dashboard/LocationBanner';
import PollutantGrid from './components/dashboard/PollutantGrid';
import PollutionMap from './components/dashboard/PollutionMap';
import AqiForecastChart from './components/AqiForecastChart';
import AuthPage from './components/AuthPage';
import ErrorBoundary from './components/ErrorBoundary';
import ProfilePage from './components/ProfilePage';
import ExposureHistory from './components/ExposureHistory';
import TripsPage from './components/TripsPage';
import './App.css';
import './DesignSystem.css';

type Page = 'map' | 'trips' | 'alerts' | 'profile';

function initialPage(): Page {
  const page = new URLSearchParams(window.location.search).get('page');
  return page === 'trips' || page === 'alerts' || page === 'profile' ? page : 'map';
}

function parseAqi(value: number | string | null | undefined): number | null {
  if (value === null || value === undefined || value === '-') return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function shortAqiCategory(value: number): { label: string; tone: string } {
  if (value <= 50) return { label: 'Good', tone: 'good' };
  if (value <= 100) return { label: 'Moderate', tone: 'moderate' };
  if (value <= 150) return { label: 'Sensitive', tone: 'sensitive' };
  if (value <= 200) return { label: 'Unhealthy', tone: 'unhealthy' };
  if (value <= 300) return { label: 'Very Unhealthy', tone: 'very-unhealthy' };
  return { label: 'Hazardous', tone: 'hazardous' };
}

function aqiStateFor(value: number | null): string {
  if (value === null) return 'good';
  if (value <= 50) return 'good';
  if (value <= 100) return 'moderate';
  if (value <= 150) return 'sensitive';
  if (value <= 200) return 'unhealthy';
  if (value <= 300) return 'very-unhealthy';
  return 'hazardous';
}

function trafficSummary(traffic: TrafficInfo | null | undefined, available: boolean) {
  if (!traffic) return "Traffic data isn't available here.";
  if (traffic.status === 'unavailable') return traffic.reason ?? "Traffic data isn't available here.";
  if (!available) return "Traffic data isn't available here.";
  if (traffic.is_estimate && traffic.label) return `${traffic.label} (estimated)`;
  if (traffic.label) return traffic.label;
  if (traffic.road_closed) return 'Road closed';
  return 'Unavailable';
}

interface DashboardProps {
  username: string;
  profileRevision: number;
  personalThreshold: number | null;
  onUnauthorized: () => void;
  onPlanTrip: () => void;
  onAlertSnapshotChange: (snapshot: AlertSnapshot) => void;
}

function Dashboard({ username, profileRevision, personalThreshold, onUnauthorized, onPlanTrip, onAlertSnapshotChange }: DashboardProps) {
  const [locationPromptDismissed, setLocationPromptDismissed] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const refreshAfterLocation = useCallback(() => setReloadKey((current) => current + 1), []);
  const { location, loading: locationLoading, error: locationError, requestLocation } = useGeolocation(refreshAfterLocation);
  const [advisoryResult, setAdvisoryResult] = useState<{ key: string; data: Advisory } | null>(null);
  const lastHistoryKey = useRef<string | null>(null);
  const lastExposureKey = useRef<string | null>(null);
  const [environmentResult, setEnvironmentResult] = useState<{
    key: string;
    data?: CombinedEnvironmentResponse;
    error?: string;
  } | null>(null);
  const [forecastResult, setForecastResult] = useState<{
    key: string;
    data?: AqiForecastResponse;
    error?: string;
  } | null>(null);
  const [trafficResult, setTrafficResult] = useState<{
    key: string;
    data?: TrafficInfo;
    error?: string;
  } | null>(null);
  const [selectedStation, setSelectedStation] = useState<StationInfo | null>(null);
  const [forecastRetryKey, setForecastRetryKey] = useState(0);

  const retryEnvironment = useCallback(() => setReloadKey((current) => current + 1), []);
  const retryForecast = useCallback(() => setForecastRetryKey((current) => current + 1), []);
  const showLocationPrompt = !location && !locationPromptDismissed;
  const requestKey = location
    ? `${location.latitude},${location.longitude}:${reloadKey}`
    : null;
  const environment = environmentResult?.key === requestKey ? environmentResult.data ?? null : null;
  const environmentError = environmentResult?.key === requestKey ? environmentResult.error ?? null : null;
  const environmentLoading = Boolean(requestKey && environmentResult?.key !== requestKey);
  const aqi = parseAqi(environment?.aqi?.aqi);
  const forecastRequestKey = requestKey ? `${requestKey}:${forecastRetryKey}:${aqi ?? 'no-current-aqi'}` : null;
  const traffic = trafficResult?.key === requestKey ? trafficResult.data ?? null : null;
  const trafficError = trafficResult?.key === requestKey ? trafficResult.error ?? null : null;
  const trafficLoading = Boolean(requestKey && trafficResult?.key !== requestKey);
  const stations = environment?.stations ?? [];
  const stationsLoading = environmentLoading;
  const stationsError = environmentError
    ?? (environment?.data_quality.aqi.status === 'unavailable'
      ? environment.data_quality.aqi.message
      : null);

  useEffect(() => {
    if (!location) return;
    const controller = new AbortController();
    getCombinedEnvironment(location.latitude, location.longitude, controller.signal)
      .then((data) => {
        setEnvironmentResult({ key: requestKey as string, data });
        setSelectedStation(null);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return;
        setEnvironmentResult({
          key: requestKey as string,
          error: error instanceof Error ? error.message : 'Environmental data is unavailable.',
        });
      });
    return () => controller.abort();
  }, [location, requestKey]);

  useEffect(() => {
    if (!location || !requestKey) return;
    const controller = new AbortController();
    getTraffic(location.latitude, location.longitude, controller.signal)
      .then((data) => setTrafficResult({ key: requestKey, data }))
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return;
        console.error('Could not load local traffic estimate', error);
        setTrafficResult({
          key: requestKey,
          error: 'The local traffic estimate is temporarily unavailable.',
        });
      });
    return () => controller.abort();
  }, [location, requestKey]);

  useEffect(() => {
    if (!location || !forecastRequestKey) return;
    const controller = new AbortController();
    getAqiForecast(location.latitude, location.longitude, controller.signal, undefined, aqi)
      .then((data) => setForecastResult({ key: forecastRequestKey, data }))
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return;
        console.error('Could not load AQI forecast', error);
        setForecastResult({
          key: forecastRequestKey,
          error: 'The forecast is temporarily unavailable. Current air-quality readings remain available.',
        });
      });
    return () => controller.abort();
  }, [location, forecastRequestKey, aqi]);

  const quality = environment?.data_quality;
  const aqiError = environmentError
    ?? (quality?.aqi.status === 'unavailable' ? quality.aqi.message : null);
  const forecast = forecastResult?.key === forecastRequestKey ? forecastResult.data : null;
  const forecastError = forecastResult?.key === forecastRequestKey ? forecastResult.error ?? null : null;
  const forecastLoading = Boolean(forecastRequestKey && forecastResult?.key !== forecastRequestKey);
  const oneHourForecast = forecast?.forecast?.find((point) => point.hour_ahead === 1);
  const twentyFourHourForecast = forecast?.forecast?.find((point) => point.hour_ahead === 24);
  const oneHourAqi = oneHourForecast?.aqi ?? null;
  const twentyFourHourAqi = twentyFourHourForecast?.aqi ?? null;
  const forecastUnavailable = Boolean(forecastError || forecast?.status === 'no_forecast');
  const forecastUnavailableReason = forecastError
    ? 'The forecast is temporarily unavailable. Current air-quality readings remain available.'
    : forecast?.reason_code === 'no_station_nearby'
      ? 'There is no monitoring station within 50 km of this location.'
      : forecast?.reason_code === 'provider_unavailable'
        ? forecast.reason ?? 'A forecast is temporarily unavailable. Current air-quality readings remain available.'
        : forecast?.reason_code === 'api_timeout' || forecast?.reason_code === 'api_error'
          ? 'The forecast is temporarily unavailable. Current air-quality readings remain available.'
          : forecast?.reason_code === 'stale_data' || forecast?.reason_code === 'gaps'
            ? 'Nearby stations do not have enough recent hourly PM2.5 readings to create a reliable forecast.'
            : forecastUnavailable
              ? forecast?.reason ?? 'A forecast is temporarily unavailable. Current air-quality readings remain available.'
              : null;
  const oldForecast = forecast?.is_stale === true;
  const dataAsOfLabel = forecast?.data_as_of
    ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(forecast.data_as_of))
    : null;
  const advisoryKey = aqi === null ? null : `${aqi}:${profileRevision}`;
  const advisory = advisoryResult?.key === advisoryKey ? advisoryResult.data : null;
  const forecastChartPoints = (forecast?.forecast ?? []).map((point) => ({
    hourAhead: point.hour_ahead,
    timestamp: point.timestamp,
    aqi: point.aqi,
    lower: point.lower,
    upper: point.upper,
  }));
  const forecastThreshold = advisory?.personal_threshold ?? personalThreshold;
  const forecastIsEstimate = Boolean(
    forecast?.is_estimate || forecast?.forecast.some((point) => point.is_estimate),
  );

  useEffect(() => {
    if (!location || !environment || aqi === null) return;
    const sourceTimestamp = environment.source_timestamp ?? environment.request_timestamp;
    const exposureKey = `${location.latitude},${location.longitude}:${sourceTimestamp}`;
    if (lastExposureKey.current === exposureKey) return;

    recordExposure({
      latitude: location.latitude,
      longitude: location.longitude,
      aqi,
      source_timestamp: sourceTimestamp,
      location_label: location.label ?? null,
      quality_method: quality?.aqi.method ?? null,
      confidence: quality?.aqi.confidence ?? null,
    })
      .then(() => { lastExposureKey.current = exposureKey; })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) {
          onUnauthorized();
          return;
        }
        console.error('Could not save exposure history', error);
      });
  }, [location, environment, aqi, quality, onUnauthorized]);

  useEffect(() => {
    onAlertSnapshotChange({
      hasLocation: Boolean(location),
      locationLabel: environment?.aqi?.city?.name ?? location?.label ?? null,
      location: location ? {
        latitude: location.latitude,
        longitude: location.longitude,
        label: environment?.aqi?.city?.name ?? location.label ?? null,
      } : null,
      currentAqi: aqi,
      personalThreshold: advisory?.personal_threshold ?? personalThreshold,
      advisory,
      currentUpdatedAt: environment?.source_timestamp ?? null,
      currentLoading: environmentLoading,
      currentError: aqiError,
      forecastPoints: forecast?.forecast ?? [],
      forecastLoading,
      forecastUnavailable: forecast?.status === 'no_forecast',
      forecastUnavailableReason,
      forecastError,
      forecastStale: forecast?.is_stale === true,
    });
  }, [
    location,
    environment,
    aqi,
    advisory,
    personalThreshold,
    environmentLoading,
    aqiError,
    forecast,
    forecastLoading,
    forecastUnavailableReason,
    forecastError,
    onAlertSnapshotChange,
  ]);

  useEffect(() => {
    if (aqi === null || advisoryKey === null) return;
    const controller = new AbortController();
    evaluateAqi(aqi, controller.signal)
      .then((data) => setAdvisoryResult({ key: advisoryKey, data }))
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return;
        setAdvisoryResult(null);
        if (error instanceof ApiError && error.status === 401) onUnauthorized();
      });
    return () => controller.abort();
  }, [aqi, advisoryKey, onUnauthorized]);

  useEffect(() => {
    if (!location) return;
    const historyKey = `${location.timestamp}:${username}`;
    if (lastHistoryKey.current === historyKey) return;
    lastHistoryKey.current = historyKey;
    saveLocationHistory(location.latitude, location.longitude, username).catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 401) {
        onUnauthorized();
        return;
      }
      console.error('Could not save location history', error);
    });
  }, [location, username, onUnauthorized]);

  return (
    <>
      {showLocationPrompt && !location && (
        <div className="location-dialog-backdrop">
          <section className="location-dialog" role="dialog" aria-modal="true" aria-labelledby="location-dialog-title">
            <p className="eyebrow">LOCATION ACCESS</p>
            <h1 id="location-dialog-title">Use your location?</h1>
            <p>
              Allow location access to show nearby air quality and monitoring stations. Your browser may ask you to confirm permission.
            </p>
            {locationError && <p className="location-dialog-error" role="alert">{locationError}</p>}
            <div className="location-dialog-actions">
              <button type="button" className="location-dialog-later" onClick={() => setLocationPromptDismissed(true)}>
                Maybe later
              </button>
              <button type="button" className="primary-action" onClick={requestLocation} disabled={locationLoading}>
                {locationLoading ? 'Finding location…' : 'Allow location'}
              </button>
            </div>
          </section>
        </div>
      )}
      <div className="map-home">
        <PollutionMap
          location={location}
          stations={stations}
          selectedStation={selectedStation}
          onSelectStation={setSelectedStation}
          loading={stationsLoading}
          error={stationsError}
          onRetry={retryEnvironment}
          searchRadiusKm={quality?.aqi.search_radius_km ?? 100}
        />
        <LocationBanner
          location={location}
          placeName={environment?.aqi?.city?.name ?? null}
          loading={locationLoading}
          error={locationError}
          onRequestLocation={requestLocation}
        />
      </div>
      <div className="air-summary">
        <div className="air-summary-heading"><div><h1>Air near you</h1><p>{environment?.aqi?.city?.name ?? 'Nearby monitoring area'}</p></div></div>
        <AqiCard
          value={aqi}
          dominantPollutant={environment?.aqi?.dominentpol ?? null}
          spatialQuality={quality?.aqi ?? null}
          loading={environmentLoading}
          error={aqiError}
          onRetry={retryEnvironment}
        />
        <PollutantGrid
          pollutants={environment?.pollutants ?? null}
          sourceTimestamp={environment?.source_timestamp ?? null}
          loading={environmentLoading}
          error={environmentError}
          onRetry={retryEnvironment}
        />
        <section className="outlook-panel" aria-labelledby="outlook-title">
          <div className="outlook-heading">
            <h2 id="outlook-title">Forecast and traffic</h2>
            <span>At your current location</span>
          </div>
          <div className="outlook-grid">
            {forecastLoading ? (
              <div className="outlook-loading" role="status" aria-label="Loading AQI forecast">
                <span /><span />
              </div>
            ) : (
              <>
              <AqiOutlook
                label={oneHourForecast?.is_estimate ? 'AQI in 1 hour · estimate' : oldForecast ? `Saved forecast from ${dataAsOfLabel}` : 'AQI in 1 hour'}
                value={oneHourAqi}
                detail={oneHourForecast?.is_estimate
                  ? 'Estimated AQI'
                  : oldForecast && dataAsOfLabel ? `Last received ${dataAsOfLabel}` : undefined}
                unavailable={forecastUnavailable ? 'Unavailable' : undefined}
              />
              <AqiOutlook
                label={twentyFourHourForecast?.is_estimate ? 'AQI in 24 hours · estimate' : oldForecast ? `Saved forecast from ${dataAsOfLabel}` : 'AQI in 24 hours'}
                value={twentyFourHourAqi}
                detail={twentyFourHourForecast?.is_estimate
                  ? 'Estimated AQI'
                  : oldForecast && dataAsOfLabel ? `Last received ${dataAsOfLabel}` : undefined}
                unavailable={forecastUnavailable ? 'Unavailable' : undefined}
              />
              </>
            )}
            <div className="outlook-metric traffic-outlook">
              <span className="outlook-label">Traffic nearby</span>
              <strong className={traffic?.label ? `traffic-${traffic.label.toLowerCase()}` : undefined}>
                {trafficLoading
                  ? 'Loading traffic…'
                  : trafficSummary(traffic, traffic?.status === 'ok')}
              </strong>
              {traffic?.status === 'ok' && !traffic.is_estimate &&
                traffic.slowdown_pct !== null && traffic.slowdown_pct !== undefined && (
                <div className="traffic-outlook-details">
                  <small>
                    {Math.round(traffic.slowdown_pct) === 0
                      ? 'Near free-flow speed.'
                      : `${Math.round(traffic.slowdown_pct)}% slower than usual.`}
                  </small>
                  <small>{traffic.segments_used ?? 0} nearby road segments.</small>
                  {traffic.current_speed !== null && traffic.current_speed !== undefined &&
                    traffic.free_flow_speed !== null && traffic.free_flow_speed !== undefined && (
                      <small>{traffic.current_speed} km/h current · {traffic.free_flow_speed} km/h free flow</small>
                    )}
                </div>
              )}
              {trafficError && (
                <small>{trafficError}</small>
              )}
            </div>
          </div>
          {forecastUnavailableReason && !forecastLoading && (
            <div className="forecast-unavailable-note" role="status">
              <p>{forecastUnavailableReason}</p>
              <button type="button" className="outlook-retry-button" onClick={retryForecast}>
                Retry forecast
              </button>
            </div>
          )}
          {(forecast?.interpolated_hours ?? 0) > 0 && (
            <p className="outlook-data-note">
              Forecast estimates {forecast?.interpolated_hours} missing hourly reading{forecast?.interpolated_hours === 1 ? '' : 's'}.
            </p>
          )}
          {forecast?.status === 'ok' && forecast.is_stale && (
            <p className="outlook-data-note">Using saved station readings; forecast values are estimates.</p>
          )}
          {forecast?.status === 'ok' && forecast.source_url && (
            <p className="outlook-data-note">
              Forecast generated by the AirTint model using{' '}
              <a href={forecast.source_url} target="_blank" rel="noreferrer">
                {forecast.source_label ?? 'OpenAQ station data'}
              </a>.
            </p>
          )}
        </section>
      </div>
      <div className="dashboard-advisory-row">
        <button className="primary-action plan-trip-button" type="button" onClick={onPlanTrip}>Plan a trip</button>
        {advisory && (
        <section
          className={`advisory-banner${advisory.alert ? ' advisory-alert' : ''}`}
          aria-live="polite"
          aria-label="Personalized air quality advisory"
        >
          <div className="advisory-heading">
            <span className={`advisory-status-icon${advisory.alert ? ' is-alert' : ''}`} aria-hidden="true">{advisory.alert ? '!' : '✓'}</span>
            <strong>{advisory.alert ? 'Personal AQI alert' : 'Personal AQI guidance'}</strong>
            <span>{advisory.category}</span>
          </div>
          <p>Personal alert threshold: {advisory.personal_threshold}</p>
          <ul>
            {advisory.advisories.map((message) => <li key={message}>{message}</li>)}
          </ul>
        </section>
        )}
      </div>
      <section
        className="location-forecast-card panel"
        aria-labelledby="location-forecast-title"
        aria-busy={forecastLoading}
      >
        <div className="location-forecast-heading">
          <div>
            <p className="eyebrow">YOUR LOCATION</p>
            <h2 id="location-forecast-title">Next 24 hours</h2>
            <p>Hourly AQI forecast at your current location.</p>
          </div>
          {forecastIsEstimate && <span className="location-forecast-badge">Estimate</span>}
        </div>
        {forecastLoading && <p className="location-forecast-state" role="status">Loading your hourly AQI forecast…</p>}
        {!forecastLoading && forecastChartPoints.length > 0 && !forecastUnavailable && (
          <div className="location-forecast-chart">
            <AqiForecastChart
              points={forecastChartPoints}
              threshold={forecastThreshold}
              thresholdLabel={forecastThreshold === null ? undefined : `Your limit ${forecastThreshold}`}
              title="Next 24 hours AQI forecast at your current location"
              ariaLabel={`Next 24 hours of AQI forecast at your current location${forecastThreshold === null ? '' : `; personal limit ${forecastThreshold}`}`}
            />
          </div>
        )}
        {!forecastLoading && (forecastUnavailable || forecastChartPoints.length === 0) && (
          <p className="location-forecast-state" role="status">
            {location ? 'An hourly AQI forecast is unavailable right now.' : 'Allow location access to see your local forecast.'}
          </p>
        )}
      </section>
      <ExposureHistory
        personalThreshold={forecastThreshold}
        onUnauthorized={onUnauthorized}
      />
    </>
  );
}

function AqiOutlook({ label, value, detail, unavailable }: { label: string; value: number | null; detail?: string; unavailable?: string }) {
  const category = value === null ? null : shortAqiCategory(value);
  return (
    <div className={`outlook-metric${category ? ` tone-${category.tone}` : ''}`}>
      <span className="outlook-label">{label}</span>
      {value === null ? (
        <strong className="outlook-unavailable">{unavailable ?? 'No reading'}</strong>
      ) : (
        <>
          <strong className="outlook-value">{value}</strong>
            <span className={`outlook-category band-pill tone-${category?.tone}`}>{category?.label}</span>
        </>
      )}
      {detail && <small>{detail}</small>}
    </div>
  );
}

interface AuthenticatedAppProps {
  session: Session;
  onLogout: () => void;
  onAccountUpdated: (token: string, username: string) => void;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
}

function AuthenticatedApp({
  session,
  onLogout,
  onAccountUpdated,
  theme,
  onToggleTheme,
}: AuthenticatedAppProps) {
  const [page, setPage] = useState<Page>(initialPage);
  const [profileRevision, setProfileRevision] = useState(0);
  const [personalThreshold, setPersonalThreshold] = useState<number | null>(null);
  const [alertSnapshot, setAlertSnapshot] = useState<AlertSnapshot>({
    hasLocation: false,
    locationLabel: null,
    location: null,
    currentAqi: null,
    personalThreshold: null,
    advisory: null,
    currentUpdatedAt: null,
    currentLoading: false,
    currentError: null,
    forecastPoints: [],
    forecastLoading: false,
    forecastUnavailable: false,
    forecastUnavailableReason: null,
    forecastError: null,
    forecastStale: false,
  });
  const previewAqi = new URLSearchParams(window.location.search).get('aqi');
  const parsedPreviewAqi = previewAqi !== null && /^\d+(?:\.\d+)?$/.test(previewAqi)
    && Number(previewAqi) <= 500
    ? Number(previewAqi)
    : null;
  const aqiState = aqiStateFor(parsedPreviewAqi ?? alertSnapshot.currentAqi);

  useEffect(() => {
    document.documentElement.dataset.aqiState = aqiState;
  }, [aqiState]);
  const onUnauthorized = useCallback(() => onLogout(), [onLogout]);
  useEffect(() => {
    const controller = new AbortController();
    authFetch('/users/me', { signal: controller.signal })
      .then(async (response) => {
        if (response.status === 401) {
          onUnauthorized();
          return;
        }
        if (!response.ok) throw new Error(`Could not load alert settings (HTTP ${response.status}).`);
        const user = await response.json() as { personal_threshold?: unknown };
        if (typeof user.personal_threshold === 'number' && Number.isFinite(user.personal_threshold)) {
          setPersonalThreshold(user.personal_threshold);
        }
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name !== 'AbortError') {
          console.error('Could not load personal alert threshold', error);
        }
      });
    return () => controller.abort();
  }, [session.token, profileRevision, onUnauthorized]);
  const selectedTab = page;
  const pages: { id: Extract<Page, 'map' | 'trips' | 'alerts' | 'profile'>; label: string; icon: string }[] = [
    { id: 'map', label: 'Map', icon: 'map' },
    { id: 'trips', label: 'Trips', icon: 'route' },
    { id: 'alerts', label: 'Alerts', icon: 'bell' },
    { id: 'profile', label: 'Profile', icon: 'person' },
  ];
  const navigation = (
    <nav className="bottom-navigation" aria-label="Main navigation">
      {pages.map(({ id, label, icon }) => (
        <button key={id} type="button" className={selectedTab === id ? 'active' : ''}
          aria-current={selectedTab === id ? 'page' : undefined}
          onClick={() => setPage(id)}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            {icon === 'map' && <><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3z"/><path d="M9 3v15m6-12v15"/></>}
            {icon === 'route' && <><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="6" r="2.5"/><path d="M8.5 18h2a3 3 0 0 0 3-3v-2a3 3 0 0 1 3-3H18"/></>}
            {icon === 'bell' && <><path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/></>}
            {icon === 'person' && <><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></>}
          </svg>
          <span>{label}</span>
        </button>
      ))}
    </nav>
  );

  return (
    <DashboardLayout
      navigation={navigation}
      theme={theme}
      onToggleTheme={onToggleTheme}
      locationLabel={alertSnapshot.locationLabel}
    >
      {parsedPreviewAqi !== null && (
        <div className="aqi-theme-preview" role="status">
          AQI color preview: {Math.round(parsedPreviewAqi)} · {shortAqiCategory(parsedPreviewAqi).label}.
          Real readings are unchanged. Remove <code>?aqi=…</code> from the URL to exit.
        </div>
      )}
      <div className="dashboard-home" hidden={page !== 'map'}>
        <Dashboard
          username={session.username}
          profileRevision={profileRevision}
          personalThreshold={personalThreshold}
          onUnauthorized={onUnauthorized}
          onPlanTrip={() => setPage('trips')}
          onAlertSnapshotChange={setAlertSnapshot}
        />
      </div>
      <div hidden={page !== 'trips'}>
        <TripsPage active={page === 'trips'} />
      </div>

      {page === 'alerts' && (
        <AlertsPage
          snapshot={alertSnapshot}
          personalThreshold={personalThreshold}
          onShowMap={() => setPage('map')}
          onOpenProfile={() => setPage('profile')}
        />
      )}

      {page === 'profile' && (
        <ProfilePage
          onLogout={onLogout}
          onProfileSaved={(threshold) => {
            setPersonalThreshold(threshold);
            setProfileRevision((revision) => revision + 1);
          }}
          onAccountUpdated={onAccountUpdated}
        />
      )}
    </DashboardLayout>
  );
}

export default function App() {
  const [session, setSessionState] = useState<Session | null>(() => getSession());
  const [checkedToken, setCheckedToken] = useState<string | null>(null);
  const [themeMode, setThemeMode] = useState<'system' | 'light' | 'dark'>(() => {
    const savedTheme = window.localStorage.getItem('aqi-color-scheme');
    return savedTheme === 'light' || savedTheme === 'dark' ? savedTheme : 'system';
  });
  const [systemPrefersDark, setSystemPrefersDark] = useState(
    () => window.matchMedia('(prefers-color-scheme: dark)').matches,
  );
  const theme = themeMode === 'system' ? (systemPrefersDark ? 'dark' : 'light') : themeMode;
  const checkingSession = Boolean(session && checkedToken !== session.token);
  const visualStyle = {
    '--card-darkness-percent': '75%',
    '--card-darkness-strong-percent': '86%',
    '--nested-darkness-percent': '63%',
    '--orb-glow-opacity': '.595',
    '--orb-glow-blur': '12.1px',
    '--orb-particle-glow': '2.03px',
    '--pollutant-glow': '24px',
    '--pollutant-glow-opacity': '54%',
  } as CSSProperties;

  const logout = useCallback(() => {
    clearSession();
    clearLastKnownLocation();
    setSessionState(null);
    setCheckedToken(null);
  }, []);

  useEffect(() => {
    if (!session) return;
    const controller = new AbortController();
    authFetch('/users/me', { signal: controller.signal })
      .then((response) => {
        if (response.status === 401) logout();
        else setCheckedToken(session.token);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name !== 'AbortError') setCheckedToken(session.token);
      });
    return () => controller.abort();
  }, [session, logout]);

  const authenticated = useCallback(() => {
    setSessionState(getSession());
  }, []);
  const accountUpdated = useCallback((token: string, username: string) => {
    setSession(token, username);
    setSessionState({ token, username });
    setCheckedToken(token);
  }, []);

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const updateSystemTheme = (event: MediaQueryListEvent) => setSystemPrefersDark(event.matches);
    media.addEventListener('change', updateSystemTheme);
    return () => media.removeEventListener('change', updateSystemTheme);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setThemeMode((current) => {
      const activeTheme = current === 'system' ? (systemPrefersDark ? 'dark' : 'light') : current;
      const nextTheme = activeTheme === 'dark' ? 'light' : 'dark';
      window.localStorage.setItem('aqi-color-scheme', nextTheme);
      return nextTheme;
    });
  }, [systemPrefersDark]);
  if (!session) {
    return (
      <div className="app-root" data-theme={theme} style={visualStyle}>
        <AuthPage onAuthenticated={authenticated} theme={theme} onToggleTheme={toggleTheme} />
      </div>
    );
  }
  if (checkingSession) {
    return <div className="app-root" data-theme={theme} style={visualStyle}><main className="session-check" role="status">Checking your session...</main></div>;
  }
  return (
    <div className="app-root" data-theme={theme} style={visualStyle}>
      <AuthenticatedApp
        session={session}
        onLogout={logout}
        onAccountUpdated={accountUpdated}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
    </div>
  );
}

export function RootApp() {
  return (
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  );
}
