import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  ApiError,
  clearExposureHistory,
  getExposureHistory,
} from '../services/api';
import type { ExposureHistoryResponse, ExposureRecord } from '../services/api';
import { clearSession } from '../services/auth';

interface ExposureHistoryProps {
  personalThreshold: number | null;
  onUnauthorized: () => void;
}

const PAGE_SIZE = 50;

function categoryFor(aqi: number): string {
  if (aqi <= 50) return 'Good';
  if (aqi <= 100) return 'Moderate';
  if (aqi <= 150) return 'Sensitive groups';
  if (aqi <= 200) return 'Unhealthy';
  if (aqi <= 300) return 'Very unhealthy';
  return 'Hazardous';
}

function toneFor(aqi: number): string {
  if (aqi <= 50) return 'good';
  if (aqi <= 100) return 'moderate';
  if (aqi <= 150) return 'sensitive';
  if (aqi <= 200) return 'unhealthy';
  if (aqi <= 300) return 'very-unhealthy';
  return 'hazardous';
}

function formatRecordedAt(timestamp: string): string {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return 'Time unavailable';
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date);
}

function csvCell(value: string | number | null): string {
  const text = String(value ?? '');
  const safeText = /^[\t\r=+\-@]/.test(text) ? `'${text}` : text;
  return `"${safeText.replaceAll('"', '""')}"`;
}

function downloadCsv(records: ExposureRecord[], days: number) {
  const rows = [
    ['Recorded at', 'Source reading at', 'Latitude', 'Longitude', 'Location', 'AQI', 'Estimation method', 'Confidence'],
    ...records.map((record) => [
      record.recorded_at,
      record.source_timestamp,
      record.latitude,
      record.longitude,
      record.location_label ?? '',
      record.aqi,
      record.quality_method ?? '',
      record.confidence ?? '',
    ]),
  ];
  const csv = rows.map((row) => row.map(csvCell).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `aqi-exposure-last-${days}-days.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

export default function ExposureHistory({
  personalThreshold,
  onUnauthorized,
}: ExposureHistoryProps) {
  const [days, setDays] = useState(30);
  const [history, setHistory] = useState<ExposureHistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const handleError = useCallback((reason: unknown) => {
    if (reason instanceof ApiError && reason.status === 401) {
      clearSession();
      onUnauthorized();
      return;
    }
    setError(reason instanceof Error ? reason.message : 'Could not load exposure history.');
  }, [onUnauthorized]);

  const refreshHistory = () => {
    setLoading(true);
    setError(null);
    setMessage(null);
    setRefreshKey((current) => current + 1);
  };

  const changeRange = (range: number) => {
    setDays(range);
    setLoading(true);
    setError(null);
    setMessage(null);
  };

  useEffect(() => {
    const controller = new AbortController();
    getExposureHistory(days, PAGE_SIZE, 0, controller.signal)
      .then(setHistory)
      .catch((reason: unknown) => {
        if (reason instanceof Error && reason.name === 'AbortError') return;
        handleError(reason);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [days, personalThreshold, refreshKey, handleError]);

  const dailyReadings = useMemo(() => (
    [...(history?.daily ?? [])].slice(0, 14).reverse()
  ), [history?.daily]);
  const chartMaximum = Math.max(50, personalThreshold ?? 0, ...dailyReadings.map((day) => day.peak_aqi)) * 1.15;
  const [showAllReadings, setShowAllReadings] = useState(false);

  const loadMore = async () => {
    if (!history?.has_more || loadingMore) return;
    setLoadingMore(true);
    setError(null);
    try {
      const next = await getExposureHistory(days, PAGE_SIZE, history.records.length, new AbortController().signal);
      setHistory((current) => current
        ? { ...next, records: [...current.records, ...next.records] }
        : next);
    } catch (reason) {
      handleError(reason);
    } finally {
      setLoadingMore(false);
    }
  };

  const loadAllReadings = async () => {
    if (!history?.has_more || loadingMore) {
      setShowAllReadings(true);
      return;
    }
    setLoadingMore(true);
    setError(null);
    try {
      let latest = history;
      const records = [...history.records];
      while (latest.has_more) {
        latest = await getExposureHistory(days, PAGE_SIZE, records.length, new AbortController().signal);
        if (latest.records.length === 0) break;
        records.push(...latest.records);
      }
      setHistory({ ...latest, records, has_more: false });
      setShowAllReadings(true);
    } catch (reason) {
      handleError(reason);
    } finally {
      setLoadingMore(false);
    }
  };

  const exportHistory = async () => {
    setExporting(true);
    setError(null);
    try {
      const records: ExposureRecord[] = [];
      let offset = 0;
      let hasMore = true;
      while (hasMore) {
        const page = await getExposureHistory(days, 500, offset, new AbortController().signal);
        records.push(...page.records);
        offset += page.records.length;
        hasMore = page.has_more;
      }
      downloadCsv(records, days);
    } catch (reason) {
      handleError(reason);
    } finally {
      setExporting(false);
    }
  };

  const deleteHistory = async () => {
    const total = history?.total ?? 0;
    if (!total || !window.confirm(`Delete all ${total} exposure records? This cannot be undone.`)) return;
    setDeleting(true);
    setError(null);
    setMessage(null);
    try {
      const result = await clearExposureHistory();
      setHistory((current) => current
        ? {
          ...current,
          records: [],
          total: 0,
          summary: { average_aqi: null, peak_aqi: null, above_threshold_count: 0 },
          daily: [],
          has_more: false,
        }
        : current);
      setMessage(`Deleted ${result.deleted} exposure record${result.deleted === 1 ? '' : 's'}.`);
    } catch (reason) {
      handleError(reason);
    } finally {
      setDeleting(false);
    }
  };

  const summary = history?.summary;
  const total = history?.total ?? 0;
  const average = summary?.average_aqi ?? null;
  const peak = summary?.peak_aqi ?? null;

  return (
    <section className="panel exposure-history" aria-labelledby="exposure-history-title">
      <header className="exposure-history-header">
        <div>
          <p className="eyebrow">YOUR AIR QUALITY LOG</p>
          <h2 id="exposure-history-title">Exposure history</h2>
          <p>Recorded AQI samples at locations you’ve shared.</p>
        </div>
        <div className="exposure-history-actions">
          <button type="button" onClick={refreshHistory} disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
          <button type="button" onClick={exportHistory} disabled={!total || exporting}>
            {exporting ? 'Preparing CSV…' : 'Export CSV'}
          </button>
          <button
            type="button"
            className="exposure-delete-button"
            onClick={deleteHistory}
            disabled={!total || deleting}
          >
            {deleting ? 'Deleting…' : 'Clear history'}
          </button>
        </div>
      </header>

      <div className="exposure-history-toolbar">
        <div className="exposure-range-control" role="group" aria-label="Exposure history date range">
          {[7, 30, 90].map((range) => (
            <button
              key={range}
              type="button"
              aria-pressed={days === range}
              className={days === range ? 'active' : ''}
              onClick={() => changeRange(range)}
            >
              {range} days
            </button>
          ))}
        </div>
        {personalThreshold !== null && (
          <span className="exposure-threshold">Personal limit: {personalThreshold} AQI</span>
        )}
      </div>

      {message && <p className="exposure-history-message" role="status">{message}</p>}
      {error && (
        <div className="exposure-history-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={refreshHistory}>Try again</button>
        </div>
      )}

      {loading ? (
        <p className="exposure-history-state" role="status">Loading your recorded readings…</p>
      ) : total === 0 ? (
        <div className="exposure-history-empty">
          <span className="exposure-empty-icon" aria-hidden="true">⌁</span>
          <h3>{error ? 'History could not be loaded' : 'No exposure readings yet'}</h3>
          <p>
            {error
              ? 'Try refreshing to check your saved records.'
              : days !== 30
              ? `There are no recorded readings in the last ${days} days.`
              : 'Your history starts after the app records an AQI reading for a shared location. Earlier location fixes did not include saved AQI readings.'}
          </p>
        </div>
      ) : (
        <>
          <div className="exposure-summary-grid">
            <div className="exposure-summary-card">
              <span>Recorded samples</span>
              <strong>{total}</strong>
              <small>Last {days} days</small>
            </div>
            <div className="exposure-summary-card">
              <span>Sampled average</span>
              <strong>{average === null ? '—' : Math.round(average)}</strong>
              <small>AQI across recorded samples</small>
            </div>
            <div className="exposure-summary-card">
              <span>Highest reading</span>
              <strong>{peak === null ? '—' : Math.round(peak)}</strong>
              <small>{peak === null ? 'No data' : categoryFor(peak)}</small>
            </div>
            <div className="exposure-summary-card">
              <span>Above your limit</span>
              <strong>{summary?.above_threshold_count ?? '—'}</strong>
              <small>{personalThreshold === null ? 'Set a personal limit in profile' : `Readings above ${personalThreshold} AQI`}</small>
            </div>
          </div>

          <div className="exposure-history-content">
            <section className="exposure-daily-panel" aria-labelledby="exposure-daily-title">
              <div className="exposure-subheading">
                <div>
                  <p className="eyebrow">DAY BY DAY</p>
                  <h3 id="exposure-daily-title">Daily sampled average</h3>
                </div>
                <span>Up to 14 days</span>
              </div>
              <div
                className="exposure-daily-chart"
                role="img"
                aria-label={`Daily average AQI from saved readings${personalThreshold === null ? '' : `, personal limit ${personalThreshold} AQI`}. These are sample summaries, not a time-weighted personal dose.`}
              >
                <div className="exposure-daily-plot">
                  {personalThreshold !== null && (
                    <div
                      className="exposure-limit-line"
                      aria-hidden="true"
                      style={{ bottom: `${Math.min(100, (personalThreshold / chartMaximum) * 100)}%` }}
                    />
                  )}
                  {dailyReadings.map((day) => {
                    const averageHeight = Math.max(4, (day.average_aqi / chartMaximum) * 100);
                    return (
                      <div className={`exposure-day-column tone-${toneFor(day.average_aqi)}`} key={day.date} title={`${day.date}: average ${Math.round(day.average_aqi)}, peak ${Math.round(day.peak_aqi)} AQI, ${day.samples} sample${day.samples === 1 ? '' : 's'}`}>
                        <div className="exposure-day-value" style={{ top: `${100 - averageHeight}%` }}>{Math.round(day.average_aqi)}</div>
                        <span className="exposure-day-bar" style={{ height: `${averageHeight}%` }} />
                      </div>
                    );
                  })}
                </div>
                <div className="exposure-day-labels" aria-hidden="true">
                  {dailyReadings.map((day) => (
                    <span className="exposure-day-label" key={day.date}>
                      {new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
                    </span>
                  ))}
                </div>
              </div>
              <p className="exposure-chart-note">Averages are calculated only from saved readings; gaps between readings are not estimated.</p>
            </section>

            <section className="exposure-records-panel" aria-labelledby="exposure-records-title">
              <div className="exposure-subheading">
                <div>
                  <p className="eyebrow">RECENT READINGS</p>
                  <h3 id="exposure-records-title">Your recorded history</h3>
                </div>
                <span>{total} total</span>
              </div>
              <div className="exposure-record-list">
                {history?.records.slice(0, showAllReadings ? history.records.length : 5).map((record) => {
                  const aboveLimit = personalThreshold !== null && record.aqi > personalThreshold;
                  return (
                    <article className={`exposure-record${aboveLimit ? ' exposure-record-above-limit' : ''}`} key={record.id}>
                      <div className="exposure-record-icon" aria-hidden="true">{aboveLimit ? '!' : '•'}</div>
                      <div className="exposure-record-copy">
                        {record.location_label ? (
                          <strong>{record.location_label}</strong>
                        ) : (
                          <strong className="exposure-record-coordinates">{record.latitude.toFixed(3)}, {record.longitude.toFixed(3)}</strong>
                        )}
                        <span>{formatRecordedAt(record.recorded_at)}</span>
                        <small>
                          {record.quality_method?.replaceAll('_', ' ') ?? 'AQI reading'}
                          {record.confidence ? ` · ${record.confidence} confidence` : ''}
                        </small>
                      </div>
                      <div className={`exposure-record-aqi tone-${toneFor(record.aqi)}`}>
                        <strong>{Math.round(record.aqi)}</strong>
                        <span>{categoryFor(record.aqi)}</span>
                      </div>
                    </article>
                  );
                })}
              </div>
              {!showAllReadings && total > 5 && (
                <button className="exposure-load-more" type="button" onClick={loadAllReadings} disabled={loadingMore}>
                  {loadingMore ? 'Loading all readings…' : `Show all (${total})`}
                </button>
              )}
              {history?.has_more && showAllReadings && (
                <button className="exposure-load-more" type="button" onClick={loadMore} disabled={loadingMore}>
                  {loadingMore ? 'Loading…' : 'Load more readings'}
                </button>
              )}
            </section>
          </div>
        </>
      )}

      <p className="exposure-history-disclaimer">
        AQI summaries describe recorded readings only. They are not a continuous exposure measurement or medical dose estimate.
      </p>
    </section>
  );
}
