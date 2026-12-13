import type { AqiSpatialQuality } from '../../services/api';
import SectionState from './SectionState';
import AqiOrb from './AqiOrb';

interface AqiCardProps {
  value: number | null;
  dominantPollutant: string | null;
  spatialQuality: AqiSpatialQuality | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

function categoryFor(value: number | null): { label: string; tone: string } {
  if (value === null) return { label: 'Waiting for a reading', tone: 'unknown' };
  if (value <= 50) return { label: 'Good', tone: 'good' };
  if (value <= 100) return { label: 'Moderate', tone: 'moderate' };
  if (value <= 150) return { label: 'Unhealthy for sensitive groups', tone: 'sensitive' };
  if (value <= 200) return { label: 'Unhealthy', tone: 'unhealthy' };
  if (value <= 300) return { label: 'Very unhealthy', tone: 'very-unhealthy' };
  return { label: 'Hazardous', tone: 'hazardous' };
}

function guidanceFor(value: number | null): string {
  if (value === null) return 'Waiting for a nearby air-quality reading.';
  if (value <= 50) return 'Air quality is good for outdoor activity.';
  if (value <= 100) return 'Air quality is acceptable for most people.';
  if (value <= 150) return 'Limit long outdoor activity if you are sensitive to pollution.';
  if (value <= 200) return 'Reduce prolonged outdoor exertion.';
  if (value <= 300) return 'Avoid prolonged outdoor activity.';
  return 'Stay indoors and keep windows closed.';
}

export default function AqiCard({
  value,
  dominantPollutant,
  spatialQuality,
  loading,
  error,
  onRetry,
}: AqiCardProps) {
  const category = categoryFor(value);
  const distance = spatialQuality?.nearest_station_km;

  return (
    <section className={`panel aqi-card tone-${category.tone}`} aria-labelledby="aqi-title">
      <div className="aqi-contours" aria-hidden="true" />
      <div className="panel-topline"><p className="eyebrow">Real-time index · US AQI</p></div>
      {value !== null && <AqiOrb value={value} />}
      <h2 id="aqi-title" className="visually-hidden">Current air quality</h2>
      <SectionState loading={loading} error={error} onRetry={onRetry} label="air quality">
        {spatialQuality?.method === 'no_data' ? (
          <p className="aqi-no-data" role="status">No air quality data available for this region yet.</p>
        ) : (
          <>
            <div className="aqi-reading">
              <strong>{value ?? '—'}</strong>
              <div><span className="aqi-category"><i aria-hidden="true" />{category.label}</span><span className="aqi-scale">US AQI</span></div>
            </div>
            <p className="aqi-guidance">{guidanceFor(value)}</p>
            <div className="aqi-card-meta">
              <span className="aqi-state-chip">AQI state</span>
              {dominantPollutant && <span className="dominant-pill">Dominant: {dominantPollutant.toUpperCase().replace('PM25', 'PM2.5')}</span>}
            </div>
            {spatialQuality && spatialQuality.method !== 'station_direct' && (
              <details className={`spatial-quality quality-${spatialQuality.confidence}`}>
                <summary>How this is estimated</summary>
                <p role="status">
                  {spatialQuality.method === 'idw_interpolated'
                    ? `Estimated from ${spatialQuality.stations_used} stations using inverse-distance weighting. Nearest station: ${distance?.toFixed(1)} km.`
                    : `Only one reporting station was found. Showing its reading without interpolation. Station distance: ${distance?.toFixed(1)} km.`}
                </p>
              </details>
            )}
          </>
        )}
      </SectionState>
    </section>
  );
}
