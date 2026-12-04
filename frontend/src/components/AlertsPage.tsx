import type { Advisory } from '../services/auth';
import type { AqiForecastPoint } from '../services/api';

export interface AlertSnapshot {
  hasLocation: boolean;
  locationLabel: string | null;
  currentAqi: number | null;
  personalThreshold: number | null;
  advisory: Advisory | null;
  currentUpdatedAt: string | null;
  currentLoading: boolean;
  currentError: string | null;
  forecastPoints: AqiForecastPoint[];
  forecastLoading: boolean;
  forecastUnavailable: boolean;
  forecastError: string | null;
}

interface AlertsPageProps {
  snapshot: AlertSnapshot;
  onShowMap: () => void;
  onOpenProfile: () => void;
}

function formatForecastTime(point: AqiForecastPoint): string {
  const timestamp = new Date(point.timestamp);
  if (Number.isNaN(timestamp.getTime())) return `In ${point.hour_ahead} hours`;
  return new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(timestamp);
}

function formatUpdatedAt(timestamp: string | null): string {
  if (!timestamp) return 'Update time unavailable';
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return 'Update time unavailable';
  return `Updated ${new Intl.DateTimeFormat(undefined, {
    hour: 'numeric',
    minute: '2-digit',
  }).format(date)}`;
}

function ForecastAlert({ point, threshold }: { point: AqiForecastPoint; threshold: number | null }) {
  const exceedsThreshold = threshold !== null && point.aqi > threshold;
  return (
    <article className={`forecast-alert${exceedsThreshold ? ' forecast-alert-exceeds' : ''}`}>
      <span className="forecast-alert-icon" aria-hidden="true">{exceedsThreshold ? '!' : '↗'}</span>
      <div className="forecast-alert-copy">
        <strong>{exceedsThreshold ? 'Above your personal limit' : point.category}</strong>
        <span>{formatForecastTime(point)} · {point.hour_ahead}h forecast</span>
      </div>
      <div className="forecast-alert-value">
        <strong>{point.aqi}</strong>
        <span>AQI</span>
      </div>
    </article>
  );
}

export default function AlertsPage({ snapshot, onShowMap, onOpenProfile }: AlertsPageProps) {
  const { currentAqi, personalThreshold, advisory } = snapshot;
  const hasThreshold = personalThreshold !== null;
  const exceedsThreshold = currentAqi !== null && hasThreshold && currentAqi > personalThreshold;
  const currentState = !snapshot.hasLocation
    ? 'waiting'
    : snapshot.currentLoading
      ? 'loading'
      : snapshot.currentError || (currentAqi === null && !snapshot.currentLoading)
        ? 'unavailable'
        : exceedsThreshold
          ? 'alert'
          : hasThreshold
            ? 'clear'
            : 'configure';
  const forecastAlerts = personalThreshold === null
    ? []
    : snapshot.forecastPoints.filter((point) => point.aqi > personalThreshold);
  const forecastItems = personalThreshold === null
    ? snapshot.forecastPoints.slice(0, 3)
    : forecastAlerts.slice(0, 4);
  const statusLabel = {
    alert: 'Above your limit',
    clear: 'Within your limit',
    loading: 'Checking conditions',
    unavailable: 'Reading unavailable',
    waiting: 'Location needed',
    configure: 'Set your limit',
  }[currentState];
  const headline = {
    alert: 'Take extra care outdoors',
    clear: 'Conditions are within your limit',
    loading: 'Checking your local air quality',
    unavailable: 'We couldn’t get a current reading',
    waiting: 'Start with your location',
    configure: 'Personalize your alert threshold',
  }[currentState];

  return (
    <section className="alerts-page" aria-labelledby="alerts-title">
      <header className="alerts-page-heading">
        <div>
          <p className="eyebrow">PERSONAL AIR UPDATES</p>
          <h1 id="alerts-title">Alerts</h1>
          <p>Current conditions and forecast changes that matter to you.</p>
        </div>
        <span className={`alerts-live-badge${snapshot.hasLocation ? '' : ' alerts-live-badge-inactive'}`}>
          <span aria-hidden="true" /> {snapshot.hasLocation ? 'LIVE MONITORING' : 'LOCATION NOT SET'}
        </span>
      </header>

      <section className={`alerts-status-card alerts-status-${currentState}`} aria-live="polite">
        <div className="alerts-status-icon" aria-hidden="true">
          {currentState === 'alert' ? '!' : currentState === 'clear' ? '✓' : currentState === 'configure' ? 'i' : '…'}
        </div>
        <div className="alerts-status-content">
          <div className="alerts-status-meta">
            <span className="eyebrow">CURRENT AIR QUALITY</span>
            <span className="alerts-status-label">{statusLabel}</span>
          </div>
          <h2>{headline}</h2>
          {currentState === 'waiting' && !snapshot.hasLocation ? (
            <p>Share your location on the Map page to see nearby readings and personalized alerts.</p>
          ) : snapshot.currentError ? (
            <p>{snapshot.currentError}</p>
          ) : currentAqi !== null ? (
            <p>
              Current conditions in {snapshot.locationLabel ?? 'your area'}
              {hasThreshold ? ` · Your alert limit is ${personalThreshold} AQI.` : ' · Set a personal limit in your profile.'}
            </p>
          ) : (
            <p>We’ll show your personalized alert as soon as a current reading is available.</p>
          )}
          {advisory && (
            <ul className="alerts-advisory-list">
              {advisory.advisories.map((message) => <li key={message}>{message}</li>)}
            </ul>
          )}
          {currentAqi !== null && (
            <span className="alerts-updated">{formatUpdatedAt(snapshot.currentUpdatedAt)}</span>
          )}
          <div className="alerts-status-actions">
            <button type="button" className="alerts-primary-action" onClick={onShowMap}>
              {snapshot.hasLocation ? 'View air quality' : 'Set up location'}
            </button>
            <button type="button" className="alerts-text-action" onClick={onOpenProfile}>Alert settings</button>
          </div>
        </div>
        {currentAqi !== null && (
          <div className="alerts-current-value" aria-label={`Current AQI ${currentAqi}`}>
            <strong>{currentAqi}</strong>
            <span>AQI</span>
          </div>
        )}
      </section>

      <div className="alerts-page-grid">
        <section className="alerts-feed panel" aria-labelledby="alerts-feed-title">
          <div className="alerts-section-heading">
            <div>
              <p className="eyebrow">LOOKING AHEAD</p>
              <h2 id="alerts-feed-title">Next 24 hours</h2>
            </div>
            {personalThreshold !== null && (
              <span className="alerts-threshold-chip">Limit {personalThreshold} AQI</span>
            )}
          </div>

          {snapshot.forecastLoading ? (
            <p className="alerts-feed-message" role="status">Checking the latest forecast…</p>
          ) : snapshot.forecastError || snapshot.forecastUnavailable ? (
            <p className="alerts-feed-message" role="status">
              {snapshot.forecastError ?? 'A forecast isn’t available for your location right now.'}
            </p>
          ) : !snapshot.hasLocation ? (
            <p className="alerts-feed-message">Add your location to see forecast-based alerts.</p>
          ) : snapshot.forecastPoints.length === 0 ? (
            <p className="alerts-feed-message">No forecast readings are available yet.</p>
          ) : personalThreshold !== null && forecastItems.length === 0 ? (
            <div className="alerts-forecast-clear" role="status">
              <span aria-hidden="true">✓</span>
              <div>
                <strong>No alerts expected</strong>
                <p>Forecast readings stay within your {personalThreshold} AQI limit for the next 24 hours.</p>
              </div>
            </div>
          ) : (
            <div className="alerts-forecast-list">
              {forecastItems.map((point) => (
                <ForecastAlert
                  key={point.timestamp}
                  point={point}
                  threshold={personalThreshold}
                />
              ))}
              {personalThreshold !== null && forecastAlerts.length > forecastItems.length && (
                <p className="alerts-more-count">
                  +{forecastAlerts.length - forecastItems.length} more forecast readings exceed your limit
                </p>
              )}
            </div>
          )}
        </section>

        <aside className="alerts-side-column">
          <section className="alerts-settings-card panel" aria-labelledby="alerts-settings-title">
            <div className="alerts-settings-icon" aria-hidden="true">⌁</div>
            <p className="eyebrow">PERSONALIZED FOR YOU</p>
            <h2 id="alerts-settings-title">Your alert limit</h2>
            <p>
              {personalThreshold !== null
                ? `You’ll see an alert when AQI rises above ${personalThreshold}.`
                : 'Set a personal AQI limit and health sensitivities to tailor your guidance.'}
            </p>
            <button type="button" className="alerts-settings-link" onClick={onOpenProfile}>
              Manage in profile <span aria-hidden="true">→</span>
            </button>
          </section>
          <section className="alerts-note-card" aria-label="About air quality alerts">
            <span className="alerts-note-icon" aria-hidden="true">i</span>
            <p>Alerts use the latest available local reading and your personal threshold. Forecasts are estimates and may change.</p>
          </section>
        </aside>
      </div>
    </section>
  );
}
