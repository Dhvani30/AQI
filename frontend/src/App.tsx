import { useCallback, useEffect, useRef, useState } from 'react';

import { useGeolocation } from './hooks/useGeolocation';
import {
  ApiError,
  evaluateAqi,
  getAqiForecast,
  getCombinedEnvironment,
  recordExposure,
  saveLocationHistory,
} from './services/api';
import type { AqiForecastResponse, CombinedEnvironmentResponse, StationInfo, TrafficInfo } from './services/api';
import { authFetch, clearSession, getSession } from './services/auth';
import type { Advisory, Session } from './services/auth';
import AlertsPage from './components/AlertsPage';
import type { AlertSnapshot } from './components/AlertsPage';
import AqiCard from './components/dashboard/AqiCard';
import DashboardLayout from './components/dashboard/DashboardLayout';
import LocationBanner from './components/dashboard/LocationBanner';
import PollutantGrid from './components/dashboard/PollutantGrid';
import PollutionMap from './components/dashboard/PollutionMap';
import AuthPage from './components/AuthPage';
import ErrorBoundary from './components/ErrorBoundary';
import ProfilePage from './components/ProfilePage';
import TripsPage from './components/TripsPage';
import './App.css';

type Page = 'map' | 'trips' | 'alerts' | 'profile';

function parseAqi(value: number | string | null | undefined): number | null {
  if (value === null || value === undefined || value === '-') return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function shortAqiCategory(value: number): { label: string; tone: string } {
  if (value <= 50) return { label: 'Good', tone: 'good' };
  if (value <= 100) return { label: 'Moderate', tone: 'moderate' };
  if (value <= 150) return { label: 'Sensitive', tone: 'sensitive' };
  if (value <= 200) return { label: 'Poor', tone: 'unhealthy' };
  if (value <= 300) return { label: 'Very poor', tone: 'very-unhealthy' };
  return { label: 'Hazardous', tone: 'hazardous' };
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
  onUnauthorized: () => void;
  onPlanTrip: () => void;
  onAlertSnapshotChange: (snapshot: AlertSnapshot) => void;
}

function Dashboard({ username, profileRevision, onUnauthorized, onPlanTrip, onAlertSnapshotChange }: DashboardProps) {
  const { location, loading: locationLoading, error: locationError, requestLocation } = useGeolocation();
  const [showMapAqiNotice, setShowMapAqiNotice] = useState(true);
  const [locationPromptDismissed, setLocationPromptDismissed] = useState(false);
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
  const [selectedStation, setSelectedStation] = useState<StationInfo | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const retryEnvironment = useCallback(() => setReloadKey((current) => current + 1), []);
  const showLocationPrompt = !location && !locationPromptDismissed;
  const requestKey = location
    ? `${location.latitude},${location.longitude}:${reloadKey}`
    : null;
  const environment = environmentResult?.key === requestKey ? environmentResult.data ?? null : null;
  const environmentError = environmentResult?.key === requestKey ? environmentResult.error ?? null : null;
  const environmentLoading = Boolean(requestKey && environmentResult?.key !== requestKey);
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
    getAqiForecast(location.latitude, location.longitude, controller.signal)
      .then((data) => setForecastResult({ key: requestKey, data }))
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return;
        setForecastResult({
          key: requestKey,
          error: error instanceof Error ? error.message : 'Forecast data is unavailable.',
        });
      });
    return () => controller.abort();
  }, [location, requestKey]);

  const quality = environment?.data_quality;
  const aqiError = environmentError
    ?? (quality?.aqi.status === 'unavailable' ? quality.aqi.message : null);
  const aqi = parseAqi(environment?.aqi?.aqi);
  const forecast = forecastResult?.key === requestKey ? forecastResult.data : null;
  const forecastError = forecastResult?.key === requestKey ? forecastResult.error ?? null : null;
  const forecastLoading = Boolean(requestKey && forecastResult?.key !== requestKey);
  const oneHourAqi = forecast?.forecast?.find((point) => point.hour_ahead === 1)?.aqi ?? null;
  const twentyFourHourAqi = forecast?.forecast?.find((point) => point.hour_ahead === 24)?.aqi ?? null;
  const oldForecast = forecast?.hours_old !== null && forecast?.hours_old !== undefined && forecast.hours_old > 0;
  const dataAsOfLabel = forecast?.data_as_of
    ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(forecast.data_as_of))
    : null;
  const advisoryKey = aqi === null ? null : `${aqi}:${profileRevision}`;
  const advisory = advisoryResult?.key === advisoryKey ? advisoryResult.data : null;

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
      locationLabel: location?.label ?? null,
      currentAqi: aqi,
      personalThreshold: advisory?.personal_threshold ?? null,
      advisory,
      currentUpdatedAt: environment?.source_timestamp ?? null,
      currentLoading: environmentLoading,
      currentError: aqiError,
      forecastPoints: forecast?.forecast ?? [],
      forecastLoading,
      forecastUnavailable: forecast?.status === 'no_forecast',
      forecastError,
    });
  }, [
    location,
    environment,
    aqi,
    advisory,
    environmentLoading,
    aqiError,
    forecast,
    forecastLoading,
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
        {aqi !== null && showMapAqiNotice && (
          <div className="map-air-note" role="status">
            <span>Air quality is {aqi} AQI nearby. Check conditions before you leave.</span>
            <button
              type="button"
              className="map-air-note-close"
              aria-label="Dismiss air quality map notice"
              onClick={() => setShowMapAqiNotice(false)}
            >
              ×
            </button>
          </div>
        )}
        <LocationBanner
          location={location}
          loading={locationLoading}
          error={locationError}
          onRequestLocation={requestLocation}
        />
      </div>
      <div className="air-summary">
        <div className="air-summary-heading"><div><h1>Air near you</h1><p>{environment?.aqi?.city?.name ?? 'Nearby monitoring area'}</p></div><span>Updated {environment?.source_timestamp ? new Date(environment.source_timestamp).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '—'}</span></div>
        <AqiCard
          value={aqi}
          dominantPollutant={environment?.aqi?.dominentpol ?? null}
          station={environment?.aqi?.city?.name ?? null}
          sourceTimestamp={environment?.source_timestamp ?? null}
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
                label={oldForecast ? `Forecast from ${dataAsOfLabel}` : 'AQI in 1 hour'}
                value={oneHourAqi}
                detail={oldForecast && dataAsOfLabel ? `Based on data up to ${dataAsOfLabel}` : undefined}
                unavailable={forecastError || forecast?.status === 'no_forecast' ? 'Forecast unavailable' : undefined}
              />
              <AqiOutlook
                label={oldForecast ? `Forecast from ${dataAsOfLabel}` : 'AQI in 24 hours'}
                value={twentyFourHourAqi}
                detail={oldForecast && dataAsOfLabel ? `Based on data up to ${dataAsOfLabel}` : undefined}
                unavailable={forecastError || forecast?.status === 'no_forecast' ? 'Forecast unavailable' : undefined}
              />
              </>
            )}
            <div className="outlook-metric traffic-outlook">
              <span className="outlook-label">Traffic nearby</span>
              <strong className={environment?.traffic?.label ? `traffic-${environment.traffic.label.toLowerCase()}` : undefined}>
                {trafficSummary(environment?.traffic, quality?.traffic.status === 'ok')}
              </strong>
              {quality?.traffic.status === 'unavailable' && quality.traffic.message?.includes('TOMTOM_API_KEY') && (
                <small>Add TOMTOM_API_KEY to enable traffic.</small>
              )}
              {quality?.traffic.status === 'ok' && !environment?.traffic?.is_estimate &&
                environment?.traffic?.slowdown_pct !== null && environment?.traffic?.slowdown_pct !== undefined && (
                <>
                  <small>
                    {Math.round(environment.traffic.slowdown_pct) === 0
                      ? 'Traffic is near free-flow speed.'
                      : `About ${Math.round(environment.traffic.slowdown_pct)}% slower than usual.`}
                  </small>
                  <small>Based on {environment.traffic.segments_used ?? 0} nearby road segments.</small>
                  {environment.traffic.current_speed !== null && environment.traffic.current_speed !== undefined &&
                    environment.traffic.free_flow_speed !== null && environment.traffic.free_flow_speed !== undefined && (
                      <small>{environment.traffic.current_speed} km/h current · {environment.traffic.free_flow_speed} km/h free flow</small>
                    )}
                </>
              )}
              {quality?.traffic.status === 'ok' && environment?.traffic?.reason && (
                <small>{environment.traffic.reason}</small>
              )}
            </div>
          </div>
          {(forecast?.interpolated_hours ?? 0) > 0 && (
            <p className="outlook-data-note">
              Forecast estimates {forecast?.interpolated_hours} missing hourly reading{forecast?.interpolated_hours === 1 ? '' : 's'}.
            </p>
          )}
        </section>
        <button className="primary-action plan-trip-button" type="button" onClick={onPlanTrip}>Plan a trip</button>
      </div>
      {advisory && (
        <section
          className={`advisory-banner${advisory.alert ? ' advisory-alert' : ''}`}
          aria-live="polite"
          aria-label="Personalized air quality advisory"
        >
          <div className="advisory-heading">
            <strong>{advisory.alert ? 'Personal AQI alert' : 'Personal AQI guidance'}</strong>
            <span>{advisory.category}</span>
          </div>
          <p>Personal alert threshold: {advisory.personal_threshold}</p>
          <ul>
            {advisory.advisories.map((message) => <li key={message}>{message}</li>)}
          </ul>
        </section>
      )}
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
          <span className="outlook-category">{category?.label}</span>
        </>
      )}
      {detail && <small>{detail}</small>}
    </div>
  );
}

interface AuthenticatedAppProps {
  session: Session;
  onLogout: () => void;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
}

function AuthenticatedApp({ session, onLogout, theme, onToggleTheme }: AuthenticatedAppProps) {
  const [page, setPage] = useState<Page>('map');
  const [profileRevision, setProfileRevision] = useState(0);
  const [alertSnapshot, setAlertSnapshot] = useState<AlertSnapshot>({
    hasLocation: false,
    locationLabel: null,
    currentAqi: null,
    personalThreshold: null,
    advisory: null,
    currentUpdatedAt: null,
    currentLoading: false,
    currentError: null,
    forecastPoints: [],
    forecastLoading: false,
    forecastUnavailable: false,
    forecastError: null,
  });
  const onUnauthorized = useCallback(() => onLogout(), [onLogout]);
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
    <DashboardLayout navigation={navigation} theme={theme} onToggleTheme={onToggleTheme}>
      <div className="dashboard-home" hidden={page !== 'map'}>
        <Dashboard
          username={session.username}
          profileRevision={profileRevision}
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
          onShowMap={() => setPage('map')}
          onOpenProfile={() => setPage('profile')}
        />
      )}

      {page === 'profile' && (
        <ProfilePage
          onLogout={onLogout}
          onProfileSaved={() => setProfileRevision((revision) => revision + 1)}
          onShowMap={() => setPage('map')}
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

  const logout = useCallback(() => {
    clearSession();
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
      <div className="app-root" data-theme={theme}>
        <AuthPage onAuthenticated={authenticated} theme={theme} onToggleTheme={toggleTheme} />
      </div>
    );
  }
  if (checkingSession) {
    return <div className="app-root" data-theme={theme}><main className="session-check" role="status">Checking your session...</main></div>;
  }
  return (
    <div className="app-root" data-theme={theme}>
      <AuthenticatedApp
        key={session.token}
        session={session}
        onLogout={logout}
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
