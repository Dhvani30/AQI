import type { Pollutants } from '../../services/api';
import SectionState from './SectionState';

interface PollutantGridProps {
  pollutants: Pollutants | null;
  sourceTimestamp: string | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

const pollutantLabels = [
  { key: 'pm25', label: 'PM2.5', sphereTone: 'pm25' },
  { key: 'pm10', label: 'PM10', sphereTone: 'pm10' },
  { key: 'no2', label: 'NO₂', sphereTone: 'no2' },
  { key: 'o3', label: 'O₃', sphereTone: 'o3' },
  { key: 'co', label: 'CO', sphereTone: 'co' },
] as const;

function severityFor(value: number | null | undefined): { label: string; tone: string; progress: number } {
  const missing = value === null || value === undefined || !Number.isFinite(value);
  const progress = missing
    ? 0
    : Math.max(0, Math.min(100, (value / 500) * 100));
  if (missing) return { label: 'Not reported', tone: 'unknown', progress };
  if (value <= 50) return { label: 'Low', tone: 'good', progress };
  if (value <= 100) return { label: 'Moderate', tone: 'moderate', progress };
  if (value <= 150) return { label: 'High', tone: 'sensitive', progress };
  return { label: 'Very high', tone: 'unhealthy', progress };
}

export default function PollutantGrid({ pollutants, sourceTimestamp, loading, error, onRetry }: PollutantGridProps) {
  return (
    <section className="panel pollutant-panel" aria-labelledby="pollutant-title">
      <div className="panel-heading">
        <div><p className="eyebrow">STATION BREAKDOWN</p><h2 id="pollutant-title">Pollutants</h2></div>
        {sourceTimestamp && <span className="muted-label">Observed {new Date(sourceTimestamp).toLocaleTimeString()}</span>}
      </div>
      <SectionState loading={loading} error={error} onRetry={onRetry} label="pollutants">
        <div className="pollutant-grid">
          {pollutantLabels.map(({ key, label, sphereTone }) => {
            const reading = pollutants?.[key];
            const severity = severityFor(reading?.value);
            return (
              <div className="pollutant-reading" key={key}>
                <span className={`pollutant-sphere tone-${sphereTone}`} aria-hidden="true" />
                <span>{label}</span>
                <strong>{reading?.value ?? '—'}</strong>
                <small>{reading?.value === null || reading?.value === undefined ? 'Not reported' : reading.unit}</small>
                <span className={`pollutant-severity tone-${severity.tone}`}>{severity.label}</span>
                <span className={`pollutant-severity-bar tone-${severity.tone}`} aria-hidden="true">
                  <span style={{ width: `${severity.progress}%` }} />
                </span>
              </div>
            );
          })}
        </div>
        <p className="data-note">WAQI individual sub-index values are shown as provided; they are not converted to pollutant concentrations.</p>
      </SectionState>
    </section>
  );
}
