import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { CircleMarker, MapContainer, Polyline, TileLayer, useMap } from 'react-leaflet';

import { useGeolocation } from '../hooks/useGeolocation';
import type { UserLocation } from '../hooks/useGeolocation';
import {
  ApiError,
  getAqiForecast,
  getRouteExposure,
  searchPlaces,
} from '../services/api';
import type {
  AqiForecastPoint,
  PlaceSuggestion,
  RouteExposureResponse,
  RouteExposureRoute,
  RouteGeometryPoint,
} from '../services/api';

type SelectedPlace = PlaceSuggestion;

function coordinatesFromQuery(query: string): PlaceSuggestion | null {
  const match = query.trim().match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (!match) return null;
  const latitude = Number(match[1]);
  const longitude = Number(match[2]);
  if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) return null;
  return {
    label: `Coordinates ${latitude.toFixed(5)}, ${longitude.toFixed(5)}`,
    latitude,
    longitude,
  };
}

function usePlaceSuggestions(query: string) {
  const [response, setResponse] = useState<{
    query: string;
    suggestions: PlaceSuggestion[];
    loading: boolean;
    error: string | null;
  }>({ query: '', suggestions: [], loading: false, error: null });
  const trimmed = query.trim();
  const coordinates = coordinatesFromQuery(trimmed);

  useEffect(() => {
    const searchQuery = query.trim();
    if (searchQuery.length < 3 || coordinatesFromQuery(searchQuery)) return;

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => {
      setResponse({ query: searchQuery, suggestions: [], loading: true, error: null });
      searchPlaces(searchQuery, controller.signal)
        .then((suggestions) => setResponse({ query: searchQuery, suggestions, loading: false, error: null }))
        .catch((cause: unknown) => {
          if (cause instanceof Error && cause.name === 'AbortError') return;
          setResponse({
            query: searchQuery,
            suggestions: [],
            loading: false,
            error: cause instanceof Error ? cause.message : 'Place search is unavailable.',
          });
        });
    }, 350);

    return () => {
      window.clearTimeout(timeoutId);
      controller.abort();
    };
  }, [query]);

  const matchesQuery = response.query === trimmed;
  return {
    suggestions: coordinates ? [coordinates] : matchesQuery ? response.suggestions : [],
    loading: trimmed.length >= 3 && !coordinates && matchesQuery && response.loading,
    error: matchesQuery ? response.error : null,
  };
}

interface PlaceFieldProps {
  id: string;
  label: string;
  value: string;
  selected: SelectedPlace | null;
  onChange: (value: string) => void;
  onSelect: (place: SelectedPlace) => void;
  onUseCurrentLocation?: () => void;
  locating?: boolean;
}

function PlaceField({
  id,
  label,
  value,
  selected,
  onChange,
  onSelect,
  onUseCurrentLocation,
  locating = false,
}: PlaceFieldProps) {
  const [open, setOpen] = useState(false);
  const { suggestions, loading, error } = usePlaceSuggestions(value);

  return (
    <div className="trip-place-field">
      <label htmlFor={id}>{label}</label>
      <div className="trip-place-input">
        <span className="trip-place-icon" aria-hidden="true">{label === 'From' ? '○' : '⌖'}</span>
        <input
          id={id}
          value={value}
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={open && suggestions.length > 0}
          aria-controls={`${id}-suggestions`}
          placeholder="Search a place or enter coordinates"
          onFocus={() => setOpen(true)}
          onChange={(event) => {
            onChange(event.target.value);
            setOpen(true);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape') setOpen(false);
          }}
        />
        {selected && <span className="trip-place-confirmed" aria-label="Location selected">✓</span>}
        {onUseCurrentLocation && (
          <button type="button" className="trip-current-location" onClick={onUseCurrentLocation} disabled={locating}>
            {locating ? 'Locating…' : 'Use my location'}
          </button>
        )}
      </div>
      {open && (loading || error || suggestions.length > 0) && (
        <div className="trip-place-suggestions" id={`${id}-suggestions`}>
          {loading && <p role="status">Searching places…</p>}
          {error && <p role="alert">{error}</p>}
          {!loading && !error && suggestions.map((place) => (
            <button
              type="button"
              key={`${place.latitude}:${place.longitude}:${place.label}`}
              onClick={() => {
                onSelect(place);
                setOpen(false);
              }}
            >
              <span aria-hidden="true">⌖</span>
              <span>{place.label}</span>
            </button>
          ))}
        </div>
      )}
      {selected && <p className="trip-selected-place">{selected.label}</p>}
    </div>
  );
}

function localDateTimeValue() {
  const localNow = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000);
  return localNow.toISOString().slice(0, 16);
}

function formatDuration(seconds: number) {
  const totalMinutes = Math.max(1, Math.round(seconds / 60));
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? `${hours} hr ${minutes} min` : `${minutes} min`;
}

function formatDistance(meters: number) {
  return meters >= 1000 ? `${(meters / 1000).toFixed(1)} km` : `${Math.round(meters)} m`;
}

function formatAqi(value: number | null) {
  return value === null ? '—' : Math.round(value).toString();
}

function distanceBetweenPoints(first: RouteGeometryPoint, second: RouteGeometryPoint) {
  const radians = Math.PI / 180;
  const latitudeDelta = (second[0] - first[0]) * radians;
  const longitudeDelta = (second[1] - first[1]) * radians;
  const firstLatitude = first[0] * radians;
  const secondLatitude = second[0] * radians;
  const haversine = Math.sin(latitudeDelta / 2) ** 2
    + Math.cos(firstLatitude) * Math.cos(secondLatitude) * Math.sin(longitudeDelta / 2) ** 2;
  return 6_371_000 * 2 * Math.atan2(Math.sqrt(haversine), Math.sqrt(1 - haversine));
}

function describeJourneyError(error: GeolocationPositionError) {
  if (error.code === error.PERMISSION_DENIED) {
    return 'Location permission was denied. Allow location access in your browser settings, then try again.';
  }
  if (error.code === error.POSITION_UNAVAILABLE) {
    return 'Your device could not determine your location. Check that location services are enabled.';
  }
  if (error.code === error.TIMEOUT) {
    return 'Location lookup timed out. Check your connection and location services, then try again.';
  }
  return 'Could not track your location. Check browser permission and device location settings.';
}

type RouteTone = 'lowest' | 'highest' | 'other';

const ROUTE_TONE_COLORS: Record<RouteTone, string> = {
  lowest: '#16a34a',
  highest: '#dc2626',
  other: '#0789d8',
};

function routeTone(route: RouteExposureRoute, routes: RouteExposureRoute[]): RouteTone {
  const aqi = route.exposure.time_weighted_mean_aqi;
  if (aqi === null || !Number.isFinite(aqi)) return 'other';
  const values = routes
    .map((candidate) => candidate.exposure.time_weighted_mean_aqi)
    .filter((value): value is number => value !== null && Number.isFinite(value));
  if (values.length < 2) return 'other';
  const lowest = Math.min(...values);
  const highest = Math.max(...values);

  if (lowest === highest) return 'other';
  if (aqi === lowest) return 'lowest';
  if (aqi === highest) return 'highest';
  return 'other';
}

const ROUTE_AQI_LIMIT = 120;

interface RouteForecastPoint {
  hourAhead: number;
  timestamp: string;
  aqi: number;
  lower: number;
  upper: number;
}

interface RouteForecastSeries {
  points: RouteForecastPoint[];
  meanAqi: number;
}

function routeForecastCoordinates(route: RouteExposureRoute): RouteGeometryPoint[] {
  if (route.geometry.length === 0) return [];
  const lastIndex = route.geometry.length - 1;
  const indexes = [...new Set([0, Math.floor(lastIndex / 2), lastIndex])];
  return indexes.map((index) => route.geometry[index]);
}

async function loadRouteForecast(route: RouteExposureRoute, signal: AbortSignal): Promise<RouteForecastSeries> {
  const coordinates = routeForecastCoordinates(route);
  if (coordinates.length === 0) throw new Error('Route geometry is unavailable for forecasting.');

  const responses = await Promise.all(
    coordinates.map(([latitude, longitude]) => getAqiForecast(latitude, longitude, signal)),
  );
  const pointsByHour = new Map<number, AqiForecastPoint[]>();

  for (const response of responses) {
    for (const point of response.forecast) {
      if (![point.aqi, point.lower, point.upper].every(Number.isFinite)) continue;
      const points = pointsByHour.get(point.hour_ahead) ?? [];
      points.push(point);
      pointsByHour.set(point.hour_ahead, points);
    }
  }

  const points = [...pointsByHour.entries()]
    .sort(([left], [right]) => left - right)
    .map(([hourAhead, samples]): RouteForecastPoint => ({
      hourAhead,
      timestamp: samples[0].timestamp,
      aqi: samples.reduce((total, point) => total + point.aqi, 0) / samples.length,
      lower: Math.min(...samples.map((point) => point.lower)),
      upper: Math.max(...samples.map((point) => point.upper)),
    }));

  if (points.length === 0) throw new Error('No 24-hour AQI forecast is available for this route.');
  return {
    points,
    meanAqi: points.reduce((total, point) => total + point.aqi, 0) / points.length,
  };
}

function RouteForecastChart({
  series,
  comparisonSeries,
  comparisonUnavailable,
}: {
  series: RouteForecastSeries;
  comparisonSeries: RouteForecastSeries | null;
  comparisonUnavailable: boolean;
}) {
  const [width, setWidth] = useState(440);
  const chartFrameRef = useRef<HTMLDivElement>(null);
  const height = 132;
  const left = 42;
  const right = 12;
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

  const plotRight = width - right;
  const plotBottom = height - bottom;
  const plotWidth = plotRight - left;
  const pointSpacing = plotWidth / Math.max(1, series.points.length - 1);
  const labelInterval = Math.max(1, Math.ceil(12 / pointSpacing));
  const compactTimeLabels = pointSpacing < 24;
  const values = series.points.flatMap((point) => [point.lower, point.upper]);
  const minAqi = Math.max(0, Math.floor((Math.min(ROUTE_AQI_LIMIT, ...values) - 10) / 10) * 10);
  const maxAqi = Math.ceil((Math.max(ROUTE_AQI_LIMIT, ...values) + 10) / 10) * 10;
  const range = Math.max(10, maxAqi - minAqi);
  const yTicks = [...new Set([
    minAqi,
    ...[1, 2, 3].map((step) => Math.round((minAqi + (range * step) / 4) / 10) * 10),
    maxAqi,
  ])].sort((leftValue, rightValue) => leftValue - rightValue);
  const xFor = (point: RouteForecastPoint) => {
    const firstHour = series.points[0].hourAhead;
    const lastHour = series.points[series.points.length - 1].hourAhead;
    return left + ((point.hourAhead - firstHour) / Math.max(1, lastHour - firstHour)) * plotWidth;
  };
  const yFor = (value: number) => top + ((maxAqi - value) / range) * (plotBottom - top);
  const linePath = series.points
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${xFor(point)} ${yFor(point.aqi)}`)
    .join(' ');
  const areaPath = [
    ...series.points.map((point, index) => `${index === 0 ? 'M' : 'L'} ${xFor(point)} ${yFor(point.upper)}`),
    ...[...series.points].reverse().map((point) => `L ${xFor(point)} ${yFor(point.lower)}`),
    'Z',
  ].join(' ');
  const labelIndexes = series.points
    .map((_, index) => index)
    .filter((index) => index === 0 || index === series.points.length - 1 || index % labelInterval === 0);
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
  const hoursAboveLimit = series.points.filter((point) => point.aqi > ROUTE_AQI_LIMIT).length;
  const differencePct = comparisonSeries && series.meanAqi > 0
    ? Math.round(((series.meanAqi - comparisonSeries.meanAqi) / series.meanAqi) * 100)
    : null;

  return (
    <>
      <div className="trip-forecast-chart-frame" ref={chartFrameRef}>
        <svg
          className="trip-forecast-graph"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`Next 24 hours of estimated route AQI; vertical axis shows AQI and horizontal axis shows time; average ${Math.round(series.meanAqi)}, limit ${ROUTE_AQI_LIMIT}`}
        >
          <title>Next 24 hours AQI forecast for the selected route</title>
          <path d={areaPath} className="trip-forecast-range" />
          {yTicks.map((tick) => (
            <g key={tick}>
              <line x1={left} x2={plotRight} y1={yFor(tick)} y2={yFor(tick)} className="trip-forecast-gridline" />
              <text x={left - 7} y={yFor(tick) + 3} textAnchor="end" className="trip-forecast-axis-tick">{tick}</text>
            </g>
          ))}
          <line x1={left} x2={left} y1={top} y2={plotBottom} className="trip-forecast-axis-line" />
          <line x1={left} x2={plotRight} y1={plotBottom} y2={plotBottom} className="trip-forecast-axis-line" />
          <line
            x1={left}
            x2={plotRight}
            y1={yFor(ROUTE_AQI_LIMIT)}
            y2={yFor(ROUTE_AQI_LIMIT)}
            className="trip-forecast-limit"
          />
          <path d={linePath} className="trip-forecast-line" />
          {series.points.map((point, index) => (
            index === 0 || index === series.points.length - 1 ? (
              <circle key={point.hourAhead} cx={xFor(point)} cy={yFor(point.aqi)} r="3" className="trip-forecast-point" />
            ) : null
          ))}
          <text x={width - 2} y={yFor(ROUTE_AQI_LIMIT) - 4} textAnchor="end" className="trip-forecast-limit-label">
            Limit {ROUTE_AQI_LIMIT}
          </text>
          {labelIndexes.map((index) => (
            <g key={series.points[index].hourAhead}>
              <line
                x1={xFor(series.points[index])}
                x2={xFor(series.points[index])}
                y1={plotBottom}
                y2={plotBottom + 3}
                className="trip-forecast-axis-tick-line"
              />
              <text
                x={xFor(series.points[index])}
                y={plotBottom + 13}
                textAnchor={index === 0 ? 'start' : index === series.points.length - 1 ? 'end' : 'middle'}
                className="trip-forecast-time-label"
              >
                {formatTimeLabel(series.points[index].timestamp)}
              </text>
            </g>
          ))}
          <text
            x={12}
            y={(top + plotBottom) / 2}
            textAnchor="middle"
            className="trip-forecast-axis-label"
            transform={`rotate(-90 12 ${(top + plotBottom) / 2})`}
          >
            AQI
          </text>
          <text x={(left + plotRight) / 2} y={height - 2} textAnchor="middle" className="trip-forecast-axis-label">
            Time
          </text>
        </svg>
      </div>
      <p className="trip-forecast-insight">
        {hoursAboveLimit > series.points.length / 2
          ? `Route AQI is forecast above ${ROUTE_AQI_LIMIT} for most of the next 24 hours.`
          : `Route AQI is forecast above ${ROUTE_AQI_LIMIT} for ${hoursAboveLimit} of ${series.points.length} forecast hours.`}
        {differencePct !== null && differencePct > 0 && ` The alternative route is ${differencePct}% cleaner on average.`}
        {differencePct !== null && differencePct < 0 && ` This route is ${Math.abs(differencePct)}% cleaner on average than the alternative.`}
        {differencePct === 0 && ' The two routes have a similar 24-hour average AQI.'}
      </p>
      {comparisonUnavailable && <p className="trip-forecast-note" role="status">Alternative route forecast is unavailable for comparison.</p>}
      <p className="trip-forecast-note">Each hour averages available forecasts at the route start, midpoint, and end; the shaded range spans their forecast bounds.</p>
    </>
  );
}

function mapRoutes(
  routes: RouteExposureRoute[],
  selectedId: string,
  routePoints: RouteGeometryPoint[],
  journeyPath: RouteGeometryPoint[],
  currentLocation: RouteGeometryPoint | null,
) {
  const orderedRoutes = [...routes].sort(
    (left, right) => Number(left.id === selectedId) - Number(right.id === selectedId),
  );
  return (
    <div className="trip-route-map-frame">
      <MapContainer
        className="trip-route-map"
        center={routePoints[0] ?? [19.076, 72.8777]}
        zoom={12}
        scrollWheelZoom
        aria-label="Map of route alternatives"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitRouteBounds points={routePoints} />
        <FollowJourneyLocation location={currentLocation} />
        {orderedRoutes.map((route) => {
          const tone = routeTone(route, routes);
          const selected = route.id === selectedId;
          return (
            <Polyline
              key={route.id}
              positions={route.geometry}
              pathOptions={{
                color: ROUTE_TONE_COLORS[tone],
                opacity: selected ? 1 : 0.9,
                weight: selected ? 6 : 4,
              }}
            />
          );
        })}
        {routePoints.length > 0 && (
          <>
            <CircleMarker center={routePoints[0]} radius={5} pathOptions={{ color: '#075852', fillColor: '#fff', fillOpacity: 1 }} />
            <CircleMarker center={routePoints[routePoints.length - 1]} radius={5} pathOptions={{ color: '#075852', fillColor: '#fff', fillOpacity: 1 }} />
          </>
        )}
        {journeyPath.length > 1 && (
          <Polyline
            positions={journeyPath}
            pathOptions={{ color: '#4f46e5', opacity: 0.95, weight: 5, dashArray: '8 6' }}
          />
        )}
        {currentLocation && (
          <CircleMarker
            center={currentLocation}
            radius={8}
            pathOptions={{ color: '#3730a3', fillColor: '#fff', fillOpacity: 1, weight: 3 }}
          />
        )}
      </MapContainer>
      <div className="trip-route-legend" aria-label="Route AQI color legend">
        <span data-route-tone="lowest"><i aria-hidden="true" />Lowest AQI</span>
        <span data-route-tone="highest"><i aria-hidden="true" />Highest AQI</span>
        <span data-route-tone="other"><i aria-hidden="true" />Other routes / no AQI data</span>
        {journeyPath.length > 0 && <span className="trip-live-track-legend"><i aria-hidden="true" />Your live track</span>}
      </div>
    </div>
  );
}

function FitRouteBounds({ points }: { points: RouteGeometryPoint[] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length > 1) map.fitBounds(points, { padding: [18, 18], maxZoom: 13 });
  }, [map, points]);
  return null;
}

function FollowJourneyLocation({ location }: { location: RouteGeometryPoint | null }) {
  const map = useMap();
  const hasCentered = useRef(false);

  useEffect(() => {
    if (!location) {
      hasCentered.current = false;
      return;
    }
    if (!hasCentered.current) {
      map.setView(location, Math.max(map.getZoom(), 15), { animate: false });
      hasCentered.current = true;
      return;
    }
    map.panTo(location, { animate: false });
  }, [location, map]);

  return null;
}

function RouteResult({ result, selectedId, onSelect }: {
  result: RouteExposureResponse;
  selectedId: string;
  onSelect: (routeId: string) => void;
}) {
  const selected = result.routes.find((route) => route.id === selectedId) ?? result.routes[0];
  const fastest = Math.min(...result.routes.map((route) => route.duration_s));
  const comparison = useMemo(() => {
    if (!selected) return null;
    return result.routes
      .filter((route) => route.id !== selected.id)
      .sort((left, right) => (
        (left.exposure.time_weighted_mean_aqi ?? Number.POSITIVE_INFINITY)
        - (right.exposure.time_weighted_mean_aqi ?? Number.POSITIVE_INFINITY)
      ))[0] ?? null;
  }, [result.routes, selected]);
  const [forecast, setForecast] = useState<{
    routeId: string;
    series: RouteForecastSeries;
    comparisonRouteId: string | null;
    comparisonSeries: RouteForecastSeries | null;
    comparisonUnavailable: boolean;
  } | null>(null);
  const [forecastError, setForecastError] = useState<{
    routeId: string;
    comparisonRouteId: string | null;
    message: string;
  } | null>(null);
  const [journeyStatus, setJourneyStatus] = useState<'idle' | 'starting' | 'tracking' | 'stopped' | 'error'>('idle');
  const [journeyError, setJourneyError] = useState<string | null>(null);
  const [journeyPath, setJourneyPath] = useState<RouteGeometryPoint[]>([]);
  const [currentLocation, setCurrentLocation] = useState<RouteGeometryPoint | null>(null);
  const [locationAccuracy, setLocationAccuracy] = useState<number | null>(null);
  const journeyWatchId = useRef<number | null>(null);
  const routePoints = useMemo(() => result.routes.flatMap((route) => route.geometry), [result.routes]);
  const comparisonRouteId = comparison?.id ?? null;
  const currentForecast = selected && forecast?.routeId === selected.id
    && forecast.comparisonRouteId === comparisonRouteId
    ? forecast
    : null;
  const currentForecastError = selected && forecastError?.routeId === selected.id
    && forecastError.comparisonRouteId === comparisonRouteId
    ? forecastError.message
    : null;
  const forecastLoading = Boolean(selected && !currentForecast && !currentForecastError);
  const journeyTracking = journeyStatus === 'tracking';

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    const routeId = selected.id;
    const comparisonId = comparison?.id ?? null;

    const comparisonPromise = comparison
      ? loadRouteForecast(comparison, controller.signal)
        .then((series) => ({ series, error: false }))
        .catch(() => ({ series: null, error: true }))
      : Promise.resolve({ series: null, error: false });

    loadRouteForecast(selected, controller.signal)
      .then(async (series) => {
        const comparisonResult = await comparisonPromise;
        if (controller.signal.aborted) return;
        setForecast({
          routeId,
          series,
          comparisonRouteId: comparisonId,
          comparisonSeries: comparisonResult.series,
          comparisonUnavailable: comparisonResult.error,
        });
        setForecastError((current) => (
          current?.routeId === routeId && current.comparisonRouteId === comparisonId ? null : current
        ));
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        const message = cause instanceof ApiError
          ? `24-hour route forecast is unavailable: ${cause.message}`
          : cause instanceof Error
            ? cause.message
            : '24-hour route forecast is unavailable.';
        setForecastError({ routeId, comparisonRouteId: comparisonId, message });
      });

    return () => controller.abort();
  }, [comparison, selected]);

  useEffect(() => () => {
    if (journeyWatchId.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(journeyWatchId.current);
      journeyWatchId.current = null;
    }
  }, []);

  function startJourney() {
    if (!navigator.geolocation) {
      setJourneyStatus('error');
      setJourneyError('Live location is unavailable. Open this app over HTTPS or localhost and check browser permission.');
      return;
    }

    if (journeyWatchId.current !== null) navigator.geolocation.clearWatch(journeyWatchId.current);
    setJourneyPath([]);
    setCurrentLocation(null);
    setLocationAccuracy(null);
    setJourneyError(null);
    setJourneyStatus('starting');

    try {
      journeyWatchId.current = navigator.geolocation.watchPosition(
        (position) => {
          if (journeyWatchId.current === null) return;
          const point: RouteGeometryPoint = [position.coords.latitude, position.coords.longitude];
          setCurrentLocation(point);
          setLocationAccuracy(position.coords.accuracy);
          setJourneyStatus('tracking');
          setJourneyError(null);
          setJourneyPath((path) => {
            const lastPoint = path[path.length - 1];
            if (lastPoint && distanceBetweenPoints(lastPoint, point) < 8) return path;
            return [...path, point].slice(-1000);
          });
        },
        (error) => {
          if (journeyWatchId.current === null) return;
          if (journeyWatchId.current !== null && navigator.geolocation) {
            navigator.geolocation.clearWatch(journeyWatchId.current);
            journeyWatchId.current = null;
          }
          setJourneyStatus('error');
          setJourneyError(describeJourneyError(error));
        },
        { enableHighAccuracy: true, maximumAge: 2000, timeout: 15000 },
      );
    } catch (cause) {
      journeyWatchId.current = null;
      setJourneyStatus('error');
      setJourneyError(cause instanceof Error
        ? `Could not start journey tracking: ${cause.message}`
        : 'Could not start journey tracking.');
    }
  }

  function stopJourney() {
    if (journeyWatchId.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(journeyWatchId.current);
      journeyWatchId.current = null;
    }
    setJourneyStatus('stopped');
    setJourneyError(null);
  }

  return (
    <section className="trip-results" aria-labelledby="trip-results-title">
      <div className="trip-section-heading">
        <div>
          <p className="eyebrow">ROUTE COMPARISON</p>
          <h2 id="trip-results-title">Compare routes</h2>
        </div>
        <span className="trip-departure-label">
          Leaving {new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' }).format(new Date(result.depart_at))}
        </span>
      </div>

      {selected?.geometry.length ? mapRoutes(result.routes, selected.id, routePoints, journeyPath, currentLocation) : (
        <p className="trip-map-unavailable" role="status">Route map geometry was not returned by the routing provider.</p>
      )}

      {selected && selected.geometry.length > 0 && (
        <div className="trip-journey-control">
          <div className="trip-journey-copy">
            <strong>Live journey tracking</strong>
            <span>Follow your position and traveled path on the map.</span>
          </div>
          <div className="trip-journey-actions">
            {journeyTracking ? (
              <button type="button" className="trip-journey-stop" onClick={stopJourney}>Stop journey</button>
            ) : (
              <button
                type="button"
                className="trip-journey-start"
                onClick={startJourney}
                disabled={journeyStatus === 'starting'}
              >
                {journeyStatus === 'starting' ? 'Finding location…' : 'Start journey'}
              </button>
            )}
          </div>
          <p className="trip-journey-privacy">Location is shown on this map only; the app does not save your live track.</p>
          {journeyStatus === 'starting' && <p className="trip-journey-status" role="status">Waiting for location permission and GPS…</p>}
          {journeyTracking && (
            <p className="trip-journey-status" role="status">
              Tracking movement{locationAccuracy !== null ? ` · accuracy ±${Math.round(locationAccuracy)} m` : ''}.
            </p>
          )}
          {journeyStatus === 'stopped' && journeyPath.length > 0 && <p className="trip-journey-status" role="status">Journey stopped. Your track remains visible until you start a new one.</p>}
          {journeyError && <p className="trip-journey-error" role="alert">{journeyError}</p>}
        </div>
      )}

      <div className="trip-route-list">
        {result.routes.map((route, index) => {
          const recommended = route.recommendation.recommended;
          const mean = route.exposure.time_weighted_mean_aqi;
          const tone = routeTone(route, result.routes);
          return (
            <button
              type="button"
              key={route.id}
              className={`trip-route-option${selected?.id === route.id ? ' selected' : ''}`}
              data-route-tone={tone}
              aria-pressed={selected?.id === route.id}
              onClick={() => onSelect(route.id)}
            >
              <span className="trip-route-radio" aria-hidden="true">{selected?.id === route.id ? '●' : '○'}</span>
              <span className="trip-route-copy">
                <span className="trip-route-title">
                  {recommended ? 'Recommended route' : `Alternative ${index + 1}`}
                  {route.duration_s === fastest && <span className="trip-route-tag">Fastest</span>}
                </span>
                <span className="trip-route-meta">
                  {formatDistance(route.distance_m)} · {route.traffic_aware ? 'Traffic-aware estimate' : 'Typical traffic estimate'}
                </span>
                <span className="trip-route-meta">
                  {route.exposure.coverage_pct.toFixed(0)}% AQI coverage · {route.routing_provider.toUpperCase()}
                </span>
              </span>
              <span className="trip-route-summary">
                <strong>{formatDuration(route.duration_s)}</strong>
                <span className="trip-route-aqi">{formatAqi(mean)} <small>avg AQI</small></span>
              </span>
            </button>
          );
        })}
      </div>

      {selected && (
        <>
          <div className="trip-route-detail" data-route-tone={routeTone(selected, result.routes)} aria-live="polite">
            <div className="trip-exposure-stats">
              <div><span>Average AQI</span><strong>{formatAqi(selected.exposure.time_weighted_mean_aqi)}</strong></div>
              <div><span>Peak AQI</span><strong>{formatAqi(selected.exposure.peak_aqi)}</strong></div>
              <div><span>Above AQI 100</span><strong>{Math.round(selected.exposure.minutes_above_100 ?? 0)} min</strong></div>
            </div>
            <p>{result.recommendation.reason}</p>
            {!selected.traffic_aware && (
              <p className="trip-data-warning">
                This route uses a typical-speed estimate, not live traffic. Routing provider: {selected.routing_provider.toUpperCase()}.
              </p>
            )}
            {selected.warnings.map((warning) => <p className="trip-data-warning" key={warning}>{warning}</p>)}
            <p className="trip-method-note">AQI coverage: {selected.exposure.coverage_pct.toFixed(0)}%. Uncovered road sections are excluded from the exposure average; AQI-minutes are a comparison metric, not a medical dose.</p>
          </div>
          <div className="trip-forecast-card" aria-busy={forecastLoading}>
            <div className="trip-forecast-heading">
              <div><h3>Next 24 hours</h3><span>Shaded area: forecast range</span></div>
              <span className="trip-forecast-route-label">
                {selected.duration_s === fastest ? 'Fastest route · AQI' : selected.recommendation.recommended ? 'Recommended route · AQI' : 'Selected route · AQI'}
              </span>
            </div>
            {forecastLoading && <p className="trip-forecast-status" role="status">Loading route forecast…</p>}
            {!forecastLoading && currentForecastError && <p className="trip-forecast-status" role="status">{currentForecastError}</p>}
            {!forecastLoading && currentForecast && (
              <RouteForecastChart
                series={currentForecast.series}
                comparisonSeries={currentForecast.comparisonSeries}
                comparisonUnavailable={currentForecast.comparisonUnavailable}
              />
            )}
          </div>
        </>
      )}
    </section>
  );
}

function ExposureView({ result }: { result: RouteExposureResponse | null }) {
  if (!result) {
    return (
      <section className="trip-empty-exposure">
        <p className="eyebrow">MY EXPOSURE</p>
        <h2>Start with a route comparison</h2>
        <p>Your route AQI estimates and coverage will appear here after you plan a trip. Past trips are not saved.</p>
      </section>
    );
  }

  const maxAqi = Math.max(1, ...result.routes.map((route) => route.exposure.time_weighted_mean_aqi ?? 0));
  return (
    <section className="trip-exposure-view" aria-labelledby="my-exposure-title">
      <div className="trip-section-heading">
        <div><p className="eyebrow">MY EXPOSURE</p><h2 id="my-exposure-title">Trip comparison</h2></div>
        <span className="trip-departure-label">Latest plan</span>
      </div>
      <p className="trip-exposure-caption">Estimated route exposure for {result.origin.lat.toFixed(3)}, {result.origin.lon.toFixed(3)} to {result.destination.lat.toFixed(3)}, {result.destination.lon.toFixed(3)}.</p>
      <div className="trip-exposure-chart">
        {result.routes.map((route, index) => {
          const aqi = route.exposure.time_weighted_mean_aqi;
          const width = aqi === null ? 0 : Math.max(5, (aqi / maxAqi) * 100);
          const tone = routeTone(route, result.routes);
          return (
            <div className="trip-exposure-row" key={route.id}>
              <div><span>Route {index + 1}</span><strong>{formatAqi(aqi)} AQI</strong></div>
              <div className="trip-exposure-track" aria-label={aqi === null ? 'AQI unavailable' : `Average AQI ${Math.round(aqi)}`}>
                <span data-route-tone={tone} style={{ width: `${width}%` }} />
              </div>
              <small>{route.exposure.coverage_pct.toFixed(0)}% covered · {formatDuration(route.duration_s)}</small>
            </div>
          );
        })}
      </div>
      <p className="trip-method-note">These are estimates based on available station data and are not measurements of personal inhaled dose. Past trips are not stored.</p>
    </section>
  );
}

export default function TripsPage({ active = true }: { active?: boolean }) {
  const [originText, setOriginText] = useState('');
  const [destinationText, setDestinationText] = useState('');
  const [origin, setOrigin] = useState<SelectedPlace | null>(null);
  const [destination, setDestination] = useState<SelectedPlace | null>(null);
  const [departure, setDeparture] = useState(localDateTimeValue);
  const [travelMode, setTravelMode] = useState<RouteExposureResponse['travel_mode']>('car');
  const [result, setResult] = useState<RouteExposureResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState('');
  const [activeTab, setActiveTab] = useState<'plan' | 'exposure'>('plan');
  const [loading, setLoading] = useState(false);
  const [routeError, setRouteError] = useState<string | null>(null);
  const request = useRef<AbortController | null>(null);
  const onCurrentLocation = useCallback((location: UserLocation) => {
    const label = location.label ?? 'Current location';
    const place = { label, latitude: location.latitude, longitude: location.longitude };
    setOrigin(place);
    setOriginText(label);
  }, []);
  const { loading: locating, error: locationError, requestLocation } = useGeolocation(onCurrentLocation);

  useEffect(() => () => request.current?.abort(), []);

  const selectedResult = useMemo(
    () => result?.routes.find((route) => route.id === selectedRouteId) ?? result?.routes[0] ?? null,
    [result, selectedRouteId],
  );

  async function submitTrip(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!origin || !destination) {
      setRouteError('Choose a suggested place or enter valid latitude, longitude coordinates for both locations.');
      return;
    }
    const departureDate = new Date(departure);
    if (!Number.isFinite(departureDate.getTime())) {
      setRouteError('Choose a valid departure date and time.');
      return;
    }

    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setRouteError(null);
    setResult(null);

    try {
      const response = await getRouteExposure({
        origin: { lat: origin.latitude, lon: origin.longitude },
        destination: { lat: destination.latitude, lon: destination.longitude },
        depart_at: departureDate.toISOString(),
        travel_mode: travelMode,
      }, controller.signal);
      setResult(response);
      setSelectedRouteId(response.recommendation.route_id);
      setActiveTab('plan');
    } catch (cause) {
      if (cause instanceof Error && cause.name === 'AbortError') return;
      setRouteError(cause instanceof ApiError
        ? cause.message
        : cause instanceof Error
          ? cause.message
          : 'Route comparison failed. Please try again.');
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <section className="trips-page" aria-labelledby="trips-title">
      <header className="trips-page-heading">
        <p className="eyebrow">TRIPS</p>
        <h1 id="trips-title">Plan a trip</h1>
        <p>Compare the time and estimated air quality along your route.</p>
      </header>

      <div className="trip-tabs" role="tablist" aria-label="Trip views">
        <button type="button" role="tab" aria-selected={activeTab === 'plan'} onClick={() => setActiveTab('plan')}>Plan a trip</button>
        <button type="button" role="tab" aria-selected={activeTab === 'exposure'} onClick={() => setActiveTab('exposure')}>My exposure</button>
      </div>

      {activeTab === 'plan' ? (
        <>
          <form className="trip-planner" onSubmit={submitTrip}>
            <PlaceField
              id="trip-origin"
              label="From"
              value={originText}
              selected={origin}
              onChange={(value) => {
                setOriginText(value);
                setOrigin(null);
              }}
              onSelect={(place) => {
                setOrigin(place);
                setOriginText(place.label);
              }}
              onUseCurrentLocation={requestLocation}
              locating={locating}
            />
            <PlaceField
              id="trip-destination"
              label="To"
              value={destinationText}
              selected={destination}
              onChange={(value) => {
                setDestinationText(value);
                setDestination(null);
              }}
              onSelect={(place) => {
                setDestination(place);
                setDestinationText(place.label);
              }}
            />
            {locationError && <p className="trip-form-error" role="alert">{locationError}</p>}

            <label className="trip-departure">
              <span aria-hidden="true">◷</span>
              <span>Leave at</span>
              <input type="datetime-local" value={departure} onChange={(event) => setDeparture(event.target.value)} />
            </label>

            <div className="trip-form-options">
              <label>
                <span>Travel mode</span>
                <select value={travelMode} onChange={(event) => setTravelMode(event.target.value as RouteExposureResponse['travel_mode'])}>
                  <option value="car">Driving</option>
                  <option value="walking">Walking</option>
                  <option value="bicycle">Cycling</option>
                </select>
              </label>
            </div>

            {routeError && <p className="trip-form-error" role="alert">{routeError}</p>}
            <button className="primary-action trip-submit" type="submit" disabled={loading || !origin || !destination}>
              {loading ? 'Checking route air…' : 'Check air on my route'}
            </button>
            <p className="trip-privacy-note">Place search is provided by OpenStreetMap-based Photon. Route estimates use available air-quality data and may have gaps.</p>
          </form>

          {result && active && (
            <RouteResult
              result={result}
              selectedId={selectedResult?.id ?? ''}
              onSelect={setSelectedRouteId}
            />
          )}
        </>
      ) : (
        <ExposureView result={result} />
      )}
    </section>
  );
}
