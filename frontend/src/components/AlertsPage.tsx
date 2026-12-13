import type { Advisory } from '../services/auth';
import type { AqiForecastPoint } from '../services/api';

export interface AlertSnapshot {
  hasLocation: boolean;
  locationLabel: string | null;
  location: { latitude: number; longitude: number; label: string | null } | null;
  currentAqi: number | null;
  personalThreshold: number | null;
  advisory: Advisory | null;
  currentUpdatedAt: string | null;
  currentLoading: boolean;
  currentError: string | null;
  forecastPoints: AqiForecastPoint[];
  forecastLoading: boolean;
  forecastUnavailable: boolean;
  forecastUnavailableReason: string | null;
  forecastError: string | null;
  forecastStale: boolean;
}

interface AlertsPageProps {
  snapshot: AlertSnapshot;
  personalThreshold: number | null;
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

function toneFor(aqi: number): string {
  if (aqi <= 50) return 'good';
  if (aqi <= 100) return 'moderate';
  if (aqi <= 150) return 'sensitive';
  if (aqi <= 200) return 'unhealthy';
  if (aqi <= 300) return 'very-unhealthy';
  return 'hazardous';
}

function ForecastAlert({ point, threshold }: { point: AqiForecastPoint; threshold: number | null }) {
  const exceedsThreshold = threshold !== null && point.aqi > threshold;
  return (
    <article id={`forecast-hour-${point.hour_ahead}`} className={`forecast-alert${exceedsThreshold ? ' forecast-alert-exceeds' : ''}`}>
      <span className="forecast-alert-icon" aria-hidden="true">{exceedsThreshold ? '!' : '↗'}</span>
      <div className="forecast-alert-copy">
        <strong>{exceedsThreshold ? 'Above your personal limit' : point.category}</strong>
        <span>{formatForecastTime(point)} · {point.hour_ahead}h forecast</span>
      </div>
      <div className={`forecast-alert-value tone-${toneFor(point.aqi)}`}>
        <strong>{point.aqi}</strong>
        <span>AQI</span>
      </div>
    </article>
  );
}

export default function AlertsPage({
  snapshot,
  personalThreshold: effectiveThreshold,
  onShowMap,
  onOpenProfile,
}: AlertsPageProps) {
  const { currentAqi, advisory } = snapshot;
  const personalThreshold = effectiveThreshold ?? snapshot.personalThreshold;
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
  const forecastPointsByHour = snapshot.forecastPoints
    .slice(0, 24)
    .sort((a, b) => a.hour_ahead - b.hour_ahead);
  const forecastHasEstimates = forecastPointsByHour.some((point) => point.is_estimate);
  const forecastItems = forecastPointsByHour;
  const nextForecastExceedance = personalThreshold !== null
    ? forecastPointsByHour.find((point) => point.aqi > personalThreshold)
    : null;
  const highestForecastPoint = forecastPointsByHour.reduce<AqiForecastPoint | null>(
    (highest, point) => highest === null || point.aqi > highest.aqi ? point : highest,
    null,
  );
  const forecastReviewPoint = nextForecastExceedance ?? highestForecastPoint ?? forecastPointsByHour[0] ?? null;
  const canReviewForecast = snapshot.hasLocation
    && !snapshot.forecastLoading
    && !snapshot.forecastError
    && !snapshot.forecastUnavailable
    && forecastReviewPoint !== null;
  const forecastWatchMessage = !hasThreshold
    ? 'Set a personal AQI limit to highlight forecast readings that may exceed it.'
    : !snapshot.hasLocation
      ? 'Add your location to check whether the next 24 hours may exceed your limit.'
      : snapshot.forecastLoading
        ? 'Checking the latest forecast for readings above your limit.'
        : snapshot.forecastError || snapshot.forecastUnavailable
          ? 'The forecast is unavailable right now. Current air quality is still shown above.'
          : nextForecastExceedance
            ? `AQI ${nextForecastExceedance.aqi} may exceed your ${personalThreshold} limit at ${formatForecastTime(nextForecastExceedance)}.`
            : highestForecastPoint
              ? `No readings are forecast above ${personalThreshold}. The highest is ${highestForecastPoint.aqi} at ${formatForecastTime(highestForecastPoint)}.`
              : 'No hourly forecast readings are available yet.';

  const reviewForecast = () => {
    if (!forecastReviewPoint) return;
    document.getElementById(`forecast-hour-${forecastReviewPoint.hour_ahead}`)
      ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };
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
            <p className="alerts-threshold-line">
              {hasThreshold
                ? `Your threshold · ${personalThreshold} US AQI`
                : `Current conditions in ${snapshot.locationLabel ?? 'your area'} · Set a personal limit in your profile.`}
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
              {snapshot.forecastError ?? snapshot.forecastUnavailableReason ?? 'A forecast isn’t available for your location right now.'}
            </p>
          ) : !snapshot.hasLocation ? (
            <p className="alerts-feed-message">Add your location to see forecast-based alerts.</p>
          ) : snapshot.forecastPoints.length === 0 ? (
            <p className="alerts-feed-message">No forecast readings are available yet.</p>
          ) : (
            <div className="alerts-forecast-list">
              {personalThreshold !== null && (
                <p className="alerts-forecast-summary" role="status">
                  {forecastAlerts.length === 0
                    ? `No readings are forecast above your ${personalThreshold} AQI limit.`
                    : `${forecastAlerts.length} of ${forecastItems.length} hourly readings exceed your ${personalThreshold} AQI limit.`}
                </p>
              )}
              {forecastItems.map((point) => (
                <ForecastAlert
                  key={point.timestamp}
                  point={point}
                  threshold={personalThreshold}
                />
              ))}
            </div>
          )}
          {snapshot.forecastPoints.length > 0 && (
            <p className="alerts-forecast-source">
              {snapshot.forecastStale && 'Using saved station readings. '}
              {forecastHasEstimates
                ? 'Some hours are estimates.'
                : <>Forecast generated by the AirTint model using <a href="https://openaq.org/" target="_blank" rel="noreferrer">OpenAQ data</a>.</>}
            </p>
          )}
        </section>

        <aside className="alerts-side-column">
          <section className="alerts-settings-card panel" aria-labelledby="alerts-settings-title">
            <div className="alerts-settings-icon" aria-hidden="true">{nextForecastExceedance ? '!' : '↗'}</div>
            <p className="eyebrow">FORECAST WATCH</p>
            <h2 id="alerts-settings-title">Next 24-hour outlook</h2>
            <p role="status">{forecastWatchMessage}</p>
            <button
              type="button"
              className="alerts-primary-action"
              disabled={hasThreshold && snapshot.forecastLoading}
              onClick={!hasThreshold
                ? onOpenProfile
                : !snapshot.hasLocation || !canReviewForecast
                  ? onShowMap
                  : reviewForecast}
            >
              {!hasThreshold
                ? 'Set alert limit'
                : !snapshot.hasLocation
                  ? 'Set up location'
                  : snapshot.forecastError || snapshot.forecastUnavailable
                  ? 'View current conditions'
                  : snapshot.forecastLoading
                    ? 'Checking forecast…'
                    : nextForecastExceedance
                      ? 'View next forecast alert'
                      : canReviewForecast
                        ? 'Review forecast'
                        : 'View current conditions'}
            </button>
            {hasThreshold && (
              <button type="button" className="alerts-settings-link" onClick={onOpenProfile}>
                Change alert settings <span aria-hidden="true">→</span>
              </button>
            )}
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
