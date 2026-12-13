import { useEffect, useId, useRef, useState } from 'react';

export interface ForecastChartPoint {
  hourAhead: number;
  timestamp: string;
  aqi: number;
  lower: number | null;
  upper: number | null;
}

interface AqiForecastChartProps {
  points: ForecastChartPoint[];
  threshold?: number | null;
  thresholdLabel?: string;
  title: string;
  ariaLabel: string;
}

export default function AqiForecastChart({
  points,
  threshold,
  thresholdLabel,
  title,
  ariaLabel,
}: AqiForecastChartProps) {
  const [width, setWidth] = useState(440);
  const [selectedHour, setSelectedHour] = useState<number | null>(null);
  const chartFrameRef = useRef<HTMLDivElement>(null);
  const chartId = useId().replaceAll(':', '');
  const height = 132;
  const left = 42;
  const right = threshold === null || threshold === undefined ? 12 : 90;
  const top = 10;
  const bottom = 38;

  useEffect(() => {
    const frame = chartFrameRef.current;
    if (!frame) return;

    const observer = new ResizeObserver(([entry]) => {
      const nextWidth = Math.floor(entry.contentRect.width);
      if (nextWidth > 0) setWidth(nextWidth);
    });
    observer.observe(frame);
    return () => observer.disconnect();
  }, []);

  if (points.length === 0) return null;

  const plotRight = width - right;
  const plotBottom = height - bottom;
  const plotWidth = plotRight - left;
  const pointSpacing = plotWidth / Math.max(1, points.length - 1);
  const labelInterval = points.length >= 12 ? Math.max(3, Math.ceil(points.length / 8)) : 1;
  const compactTimeLabels = pointSpacing < 24;
  const values = points.flatMap((point) => [
    point.aqi,
    ...(point.lower === null ? [] : [point.lower]),
    ...(point.upper === null ? [] : [point.upper]),
  ]);
  const minValue = threshold === null || threshold === undefined
    ? Math.min(...values)
    : Math.min(threshold, ...values);
  const maxValue = threshold === null || threshold === undefined
    ? Math.max(...values)
    : Math.max(threshold, ...values);
  const minAqi = Math.max(0, Math.floor((minValue - 10) / 10) * 10);
  const maxAqi = Math.ceil((maxValue + 10) / 10) * 10;
  const range = Math.max(10, maxAqi - minAqi);
  const yTicks = [...new Set([
    minAqi,
    ...[1, 2, 3].map((step) => Math.round((minAqi + (range * step) / 4) / 10) * 10),
    maxAqi,
  ])].sort((leftValue, rightValue) => leftValue - rightValue);
  const firstHour = points[0].hourAhead;
  const lastHour = points[points.length - 1].hourAhead;
  const xFor = (point: ForecastChartPoint) => (
    left + ((point.hourAhead - firstHour) / Math.max(1, lastHour - firstHour)) * plotWidth
  );
  const yFor = (value: number) => top + ((maxAqi - value) / range) * (plotBottom - top);
  const selectedPoint = points.find((point) => point.hourAhead === selectedHour) ?? points[0];
  const barTone = (aqi: number) => aqi <= 50 ? 'var(--aqi-good)'
    : aqi <= 100 ? 'var(--aqi-moderate)'
      : aqi <= 150 ? 'var(--aqi-sensitive)'
        : aqi <= 200 ? 'var(--aqi-unhealthy)'
          : aqi <= 300 ? 'var(--aqi-very-unhealthy)' : 'var(--aqi-hazardous)';
  const barWidth = Math.max(3, Math.min(12, pointSpacing * .58));
  const areaPath = points.every((point) => point.lower !== null && point.upper !== null)
    ? [
      ...points.map((point, index) => `${index === 0 ? 'M' : 'L'} ${xFor(point)} ${yFor(point.upper ?? point.aqi)}`),
      ...[...points].reverse().map((point) => `L ${xFor(point)} ${yFor(point.lower ?? point.aqi)}`),
      'Z',
    ].join(' ')
    : null;
  const labelIndexes = points
    .map((_, index) => index)
    .filter((index) => index === 0 || index === points.length - 1 || index % labelInterval === 0);
  const formatTimeLabel = (timestamp: string) => {
    const date = new Date(timestamp);
    if (!compactTimeLabels) {
      return new Intl.DateTimeFormat(undefined, { hour: 'numeric' }).format(date);
    }
    const parts = new Intl.DateTimeFormat(undefined, { hour: 'numeric' }).formatToParts(date);
    const hour = parts.find((part) => part.type === 'hour')?.value;
    const dayPeriod = parts.find((part) => part.type === 'dayPeriod')?.value;
    return hour && dayPeriod
      ? `${hour}${dayPeriod[0].toLowerCase()}`
      : new Intl.DateTimeFormat(undefined, { hour: 'numeric' }).format(date);
  };

  return (
    <div className="trip-forecast-chart-frame" ref={chartFrameRef}>
      <p className="forecast-selected-hour" role="status">
        {new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: 'numeric' }).format(new Date(selectedPoint.timestamp))}
        <strong>{Math.round(selectedPoint.aqi)} AQI</strong>
      </p>
      <svg
        className="trip-forecast-graph"
        viewBox={`0 0 ${width} ${height}`}
        role="group"
        aria-label={ariaLabel}
      >
        <title>{title}</title>
        <defs>
          {points.map((point) => (
            <linearGradient key={point.hourAhead} id={`${chartId}-bar-${point.hourAhead}`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor={barTone(point.aqi)} stopOpacity="1" />
              <stop offset="100%" stopColor={barTone(point.aqi)} stopOpacity=".35" />
            </linearGradient>
          ))}
        </defs>
        {areaPath && <path d={areaPath} className="trip-forecast-range" />}
        {yTicks.map((tick) => (
          <g key={tick}>
            <line x1={left} x2={plotRight} y1={yFor(tick)} y2={yFor(tick)} className="trip-forecast-gridline" />
            <text x={left - 7} y={yFor(tick) + 3} textAnchor="end" className="trip-forecast-axis-tick">{tick}</text>
          </g>
        ))}
        <line x1={left} x2={left} y1={top} y2={plotBottom} className="trip-forecast-axis-line" />
        <line x1={left} x2={plotRight} y1={plotBottom} y2={plotBottom} className="trip-forecast-axis-line" />
        {threshold !== null && threshold !== undefined && (
          <>
            <line
              x1={left}
              x2={plotRight + 5}
              y1={yFor(threshold)}
              y2={yFor(threshold)}
              className="trip-forecast-limit"
              strokeDasharray="2 5"
            />
            <text x={plotRight + 10} y={yFor(threshold) - 5} textAnchor="start" className="trip-forecast-limit-label">
              {thresholdLabel ?? `Limit ${threshold}`}
            </text>
          </>
        )}
        <line x1={xFor(selectedPoint)} x2={xFor(selectedPoint)} y1={top} y2={plotBottom} className="trip-forecast-selected-line" />
        {points.map((point) => {
          const x = xFor(point);
          const y = yFor(point.aqi);
          const selected = point.hourAhead === selectedPoint.hourAhead;
          const selectPoint = () => setSelectedHour(point.hourAhead);
          return (
            <rect
              key={point.hourAhead}
              x={x - barWidth / 2}
              y={y}
              width={barWidth}
              height={Math.max(3, plotBottom - y)}
              rx="4"
              className={`trip-forecast-bar${selected ? ' selected' : ''}`}
              fill={`url(#${chartId}-bar-${point.hourAhead})`}
              role="button"
              tabIndex={0}
              aria-pressed={selected}
              aria-label={`${formatTimeLabel(point.timestamp)}: AQI ${Math.round(point.aqi)}`}
              onClick={selectPoint}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  selectPoint();
                }
              }}
            />
          );
        })}
        {labelIndexes.map((index) => (
          <g key={points[index].hourAhead}>
            <line
              x1={xFor(points[index])}
              x2={xFor(points[index])}
              y1={plotBottom}
              y2={plotBottom + 3}
              className="trip-forecast-axis-tick-line"
            />
            <text
              x={xFor(points[index])}
              y={plotBottom + 13}
              textAnchor={index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'}
              className="trip-forecast-time-label"
            >
              {formatTimeLabel(points[index].timestamp)}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}
