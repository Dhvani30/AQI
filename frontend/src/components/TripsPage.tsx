import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet';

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
import AqiForecastChart from './AqiForecastChart';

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
    let requestTimeoutId: number | undefined;
    let timedOut = false;
    const timeoutId = window.setTimeout(() => {
      setResponse({ query: searchQuery, suggestions: [], loading: true, error: null });
      requestTimeoutId = window.setTimeout(() => {
        timedOut = true;
        setResponse({
          query: searchQuery,
          suggestions: [],
          loading: false,
          error: 'Place search timed out. Please try again.',
        });
        controller.abort();
      }, 10_000);
      searchPlaces(searchQuery, controller.signal)
        .then((suggestions) => {
          if (!timedOut) setResponse({ query: searchQuery, suggestions, loading: false, error: null });
        })
        .catch((cause: unknown) => {
          if (timedOut || (cause instanceof Error && cause.name === 'AbortError')) return;
          setResponse({
            query: searchQuery,
            suggestions: [],
            loading: false,
            error: cause instanceof Error ? cause.message : 'Place search is unavailable.',
          });
        })
        .finally(() => {
          if (requestTimeoutId !== undefined) window.clearTimeout(requestTimeoutId);
        });
    }, 350);

    return () => {
      window.clearTimeout(timeoutId);
      if (requestTimeoutId !== undefined) window.clearTimeout(requestTimeoutId);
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
  className: string;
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
  className,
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
    <div className={`trip-place-field ${className}`}>
      <label htmlFor={id}>{label}</label>
      <div className="trip-place-input">
        <span className="trip-place-icon" aria-hidden="true">●</span>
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

function pointAlongRoute(geometry: RouteGeometryPoint[], fraction: number): RouteGeometryPoint | null {
  if (geometry.length === 0) return null;
  if (geometry.length === 1) return geometry[0];

  const segmentLengths = geometry.slice(1).map((point, index) => (
    distanceBetweenPoints(geometry[index], point)
  ));
  const totalLength = segmentLengths.reduce((total, length) => total + length, 0);
  if (totalLength === 0) return geometry[0];

  let distance = totalLength * Math.max(0, Math.min(1, fraction));
  for (let index = 0; index < segmentLengths.length; index += 1) {
    const segmentLength = segmentLengths[index];
    if (distance <= segmentLength || index === segmentLengths.length - 1) {
      const ratio = segmentLength === 0 ? 0 : distance / segmentLength;
      const start = geometry[index];
      const end = geometry[index + 1];
      return [
        start[0] + (end[0] - start[0]) * ratio,
        start[1] + (end[1] - start[1]) * ratio,
      ];
    }
    distance -= segmentLength;
  }
  return geometry[geometry.length - 1];
}

function sampleRoute(geometry: RouteGeometryPoint[]) {
  return Array.from({ length: 9 }, (_, index) => (
    pointAlongRoute(geometry, index / 8)
  )).filter((point): point is RouteGeometryPoint => point !== null);
}

function averageNearestRouteDistance(first: RouteGeometryPoint[], second: RouteGeometryPoint[]) {
  const firstSamples = sampleRoute(first);
  const secondSamples = sampleRoute(second);
  if (firstSamples.length === 0 || secondSamples.length === 0) return Number.POSITIVE_INFINITY;

  const averageNearestDistance = (source: RouteGeometryPoint[], target: RouteGeometryPoint[]) => (
    source.reduce((total, point) => {
      const nearest = target.reduce(
        (minimum, candidate) => Math.min(minimum, distanceBetweenPoints(point, candidate)),
        Number.POSITIVE_INFINITY,
      );
      return total + nearest;
    }, 0) / source.length
  );
  return (
    averageNearestDistance(firstSamples, secondSamples)
    + averageNearestDistance(secondSamples, firstSamples)
  ) / 2;
}

function routesNearlyCoincide(routes: RouteExposureRoute[]) {
  const routesWithGeometry = routes.filter((route) => route.geometry.length > 1);
  return routesWithGeometry.some((route, index) => (
    routesWithGeometry.slice(index + 1).some((candidate) => (
      averageNearestRouteDistance(route.geometry, candidate.geometry) <= 240
    ))
  ));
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

type RouteTone = 'lowest' | 'middle' | 'highest' | 'other';

const ROUTE_TONE_COLORS: Record<RouteTone, string> = {
  lowest: 'var(--route-lowest)',
  middle: 'var(--route-middle)',
  highest: 'var(--route-highest)',
  other: 'var(--route-unknown)',
};

function routeTone(route: RouteExposureRoute, routes: RouteExposureRoute[]): RouteTone {
  const aqi = route.exposure.time_weighted_mean_aqi;
  if (aqi === null || !Number.isFinite(aqi)) return 'other';
  const values = routes
    .map((candidate) => candidate.exposure.time_weighted_mean_aqi)
    .filter((value): value is number => value !== null && Number.isFinite(value));
  if (values.length === 1 || values.every((value) => value === values[0])) return 'middle';
  const ranked = [...new Set(values)].sort((left, right) => left - right);
  if (aqi === ranked[0]) return 'lowest';
  if (aqi === ranked[ranked.length - 1]) return 'highest';
  return 'middle';
}

const ROUTE_AQI_LIMIT = 120;

interface RouteForecastPoint {
  hourAhead: number;
  timestamp: string;
  aqi: number;
  lower: number | null;
  upper: number | null;
}

interface RouteForecastSeries {
  points: RouteForecastPoint[];
  meanAqi: number;
  isEstimate: boolean;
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
    coordinates.map(([latitude, longitude]) => getAqiForecast(
      latitude,
      longitude,
      signal,
      undefined,
      route.exposure.time_weighted_mean_aqi ?? route.exposure.peak_aqi,
    )),
  );
  const pointsByHour = new Map<number, AqiForecastPoint[]>();

  for (const response of responses) {
    for (const point of response.forecast) {
      if (point.hour_ahead < 1 || point.hour_ahead > 24) continue;
      if (!Number.isFinite(point.aqi)) continue;
      const points = pointsByHour.get(point.hour_ahead) ?? [];
      points.push(point);
      pointsByHour.set(point.hour_ahead, points);
    }
  }

  const points = [...pointsByHour.entries()]
    .sort(([left], [right]) => left - right)
    .map(([hourAhead, samples]): RouteForecastPoint => {
      const lower = samples.map((point) => point.lower)
        .filter((value): value is number => value !== null && Number.isFinite(value));
      const upper = samples.map((point) => point.upper)
        .filter((value): value is number => value !== null && Number.isFinite(value));
      return {
        hourAhead,
        timestamp: samples[0].timestamp,
        aqi: samples.reduce((total, point) => total + point.aqi, 0) / samples.length,
        lower: lower.length === samples.length ? Math.min(...lower) : null,
        upper: upper.length === samples.length ? Math.max(...upper) : null,
      };
    });

  if (points.length === 0) throw new Error('No 24-hour AQI forecast is available for this route.');
  return {
    points,
    meanAqi: points.reduce((total, point) => total + point.aqi, 0) / points.length,
    isEstimate: responses.some((response) => response.is_estimate || response.forecast.some((point) => point.is_estimate)),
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
  const hoursAboveLimit = series.points.filter((point) => point.aqi > ROUTE_AQI_LIMIT).length;
  const differencePct = comparisonSeries && series.meanAqi > 0
    ? Math.round(((series.meanAqi - comparisonSeries.meanAqi) / series.meanAqi) * 100)
    : null;

  return (
    <>
      <AqiForecastChart
        points={series.points}
        threshold={ROUTE_AQI_LIMIT}
        title="Next 24 hours AQI forecast for the selected route"
        ariaLabel={`Next 24 hours of estimated route AQI; vertical axis shows AQI and horizontal axis shows time; average ${Math.round(series.meanAqi)}, limit ${ROUTE_AQI_LIMIT}`}
      />
      <p className="trip-forecast-insight">
        {series.isEstimate && 'Some hours are estimates. '}
        {hoursAboveLimit > series.points.length / 2
          ? `Route AQI is forecast above ${ROUTE_AQI_LIMIT} for most of the next 24 hours.`
          : `Route AQI is forecast above ${ROUTE_AQI_LIMIT} for ${hoursAboveLimit} of ${series.points.length} forecast hours.`}
        {differencePct !== null && differencePct > 0 && ` The alternative route is ${differencePct}% cleaner on average.`}
        {differencePct !== null && differencePct < 0 && ` This route is ${Math.abs(differencePct)}% cleaner on average than the alternative.`}
        {differencePct === 0 && ' The two routes have a similar 24-hour average AQI.'}
      </p>
      {comparisonUnavailable && <p className="trip-forecast-note" role="status">Alternative route forecast is unavailable for comparison.</p>}
      {series.points.length < 24 && (
        <p className="trip-forecast-note" role="status">
          {series.points.length} of 24 hourly forecasts are available for this route; missing hours are not estimated.
        </p>
      )}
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
  const nearlyCoincident = routesNearlyCoincide(routes);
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
        {orderedRoutes.map((route, index) => {
          const tone = routeTone(route, routes);
          const selected = route.id === selectedId;
          const labelFraction = 0.32 + ((index + 1) / (orderedRoutes.length + 1)) * 0.36;
          const labelPosition = pointAlongRoute(route.geometry, labelFraction);
          return (
            <Fragment key={route.id}>
              <Polyline
                positions={route.geometry}
                pathOptions={{
                  color: ROUTE_TONE_COLORS[tone],
                  opacity: selected ? 1 : 0.8,
                  weight: selected ? 7 : 4.5,
                  className: `${selected ? 'trip-route-line-selected' : 'trip-route-line'} trip-route-${tone}`,
                }}
              />
              {labelPosition && (
                <CircleMarker
                  center={labelPosition}
                  radius={4}
                  pathOptions={{
                    color: ROUTE_TONE_COLORS[tone],
                    fillColor: ROUTE_TONE_COLORS[tone],
                    fillOpacity: 1,
                    weight: 1,
                    className: 'trip-route-label-anchor',
                  }}
                >
                  {(!nearlyCoincident || selected) && (
                    <Tooltip
                      permanent
                      direction="top"
                      offset={[0, -8]}
                      className={`route-aqi-tooltip route-aqi-tooltip-${tone}`}
                    >
                      {route.exposure.time_weighted_mean_aqi === null
                        ? 'AQI unavailable'
                        : `AQI ${Math.round(route.exposure.time_weighted_mean_aqi)}`}
                    </Tooltip>
                  )}
                </CircleMarker>
              )}
            </Fragment>
          );
        })}
        {routePoints.length > 0 && (
          <>
            <CircleMarker
              center={routePoints[0]}
              radius={5}
              pathOptions={{ color: 'var(--route-lowest)', fillColor: 'var(--route-lowest)', fillOpacity: 1, weight: 2 }}
            />
            <CircleMarker
              center={routePoints[routePoints.length - 1]}
              radius={5}
              pathOptions={{ color: 'var(--ink)', fillColor: 'var(--glass-fill-strong)', fillOpacity: 1, weight: 2 }}
            />
          </>
        )}
        {journeyPath.length > 1 && (
          <Polyline
            positions={journeyPath}
            pathOptions={{ color: 'var(--accent)', opacity: 0.95, weight: 5, dashArray: '8 6' }}
          />
        )}
        {currentLocation && (
          <CircleMarker
            center={currentLocation}
            radius={8}
            pathOptions={{ color: 'var(--accent)', fillColor: 'var(--ink)', fillOpacity: 1, weight: 3 }}
          />
        )}
      </MapContainer>
      <div className="trip-route-legend" aria-label="Route AQI color legend">
        <span data-route-tone="lowest"><i aria-hidden="true" />Cleanest</span>
        <span data-route-tone="middle"><i aria-hidden="true" />Moderate</span>
        <span data-route-tone="highest"><i aria-hidden="true" />Highest AQI</span>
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

  function formatTraffic(route: RouteExposureRoute) {
    if (!route.traffic_aware) return 'Typical traffic estimate';
    if (route.traffic_delay_s === null || route.traffic_delay_s === undefined) return 'TomTom traffic-aware';
    if (route.traffic_delay_s < 30) return 'TomTom traffic: near free flow';
    return `TomTom traffic: +${formatDuration(route.traffic_delay_s)} delay`;
  }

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

    let timedOut = false;
    const timeoutId = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 20_000);

    loadRouteForecast(selected, controller.signal)
      .then(async (series) => {
        const comparisonResult = await comparisonPromise;
        if (controller.signal.aborted && !timedOut) return;
        if (timedOut) {
          setForecastError({
            routeId,
            comparisonRouteId: comparisonId,
            message: 'Route forecast took too long to load. Your route options are still available.',
          });
          return;
        }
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
        if (controller.signal.aborted && !timedOut) return;
        const message = timedOut
          ? 'Route forecast took too long to load. Your route options are still available.'
          : cause instanceof ApiError
            ? 'The route forecast is temporarily unavailable. Your route options are still available.'
            : cause instanceof Error
              ? cause.message
              : '24-hour route forecast is unavailable.';
        setForecastError({ routeId, comparisonRouteId: comparisonId, message });
      })
      .finally(() => window.clearTimeout(timeoutId));

    return () => {
      window.clearTimeout(timeoutId);
      controller.abort();
    };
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
                  {`Route ${index + 1}`}
                  {recommended && <span className="trip-route-tag trip-route-tag-recommended">Recommended</span>}
                  {route.duration_s === fastest && <span className="trip-route-tag trip-route-tag-fastest">Fastest</span>}
                </span>
                <span className="trip-route-meta">
                  {formatDistance(route.distance_m)} · {formatTraffic(route)}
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
              <div className="trip-summary-tile"><span>Average AQI</span><strong>{formatAqi(selected.exposure.time_weighted_mean_aqi)}</strong></div>
              <div className="trip-summary-tile"><span>Peak AQI</span><strong>{formatAqi(selected.exposure.peak_aqi)}</strong></div>
              <div className="trip-summary-tile"><span>Duration</span><strong>{formatDuration(selected.duration_s)}</strong></div>
            </div>
            <p className="trip-info-note">
              <span className="trip-info-icon" aria-hidden="true">i</span>
              <span>{result.recommendation.reason}</span>
            </p>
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
              <div><h3>Next 24 hours</h3><span>Hourly AQI for this route (start, midpoint &amp; end)</span></div>
              <span className="trip-forecast-route-label">
                {selected.duration_s === fastest ? 'Fastest route · AQI' : selected.recommendation.recommended ? 'Recommended route · AQI' : 'Selected route · AQI'}
              </span>
            </div>
            {forecastLoading && <p className="trip-forecast-status" role="status">Loading route forecast…</p>}
            {!forecastLoading && currentForecastError && <p className="trip-forecast-status" role="status">{currentForecastError}</p>}
            {!forecastLoading && currentForecast && (
              <>
                <RouteForecastChart
                  series={currentForecast.series}
                  comparisonSeries={currentForecast.comparisonSeries}
                  comparisonUnavailable={currentForecast.comparisonUnavailable}
                />
              </>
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
      <section
        className="trip-empty-exposure trip-tab-panel"
        id="trip-panel-exposure"
        role="tabpanel"
        aria-labelledby="trip-tab-exposure"
        tabIndex={0}
      >
        <p className="eyebrow">MY EXPOSURE</p>
        <h2>Start with a route comparison</h2>
        <p>Your route AQI estimates and coverage will appear here after you plan a trip. Past trips are not saved.</p>
      </section>
    );
  }

  const maxAqi = Math.max(1, ...result.routes.map((route) => route.exposure.time_weighted_mean_aqi ?? 0));
  return (
    <section className="trip-exposure-view trip-tab-panel" id="trip-panel-exposure" role="tabpanel" aria-labelledby="trip-tab-exposure" tabIndex={0}>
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
  const currentLocationTarget = useRef<'origin' | 'destination'>('origin');
  const clearRouteResult = useCallback(() => {
    request.current?.abort();
    request.current = null;
    setLoading(false);
    setRouteError(null);
    setResult(null);
    setSelectedRouteId('');
  }, []);

  const onCurrentLocation = useCallback((location: UserLocation) => {
    const label = location.label ?? 'Current location';
    const place = { label, latitude: location.latitude, longitude: location.longitude };
    clearRouteResult();
    if (currentLocationTarget.current === 'destination') {
      setDestination(place);
      setDestinationText(label);
    } else {
      setOrigin(place);
      setOriginText(label);
    }
  }, [clearRouteResult]);
  const { loading: locating, error: locationError, requestLocation } = useGeolocation(onCurrentLocation);

  useEffect(() => () => request.current?.abort(), []);

  function requestCurrentLocation(target: 'origin' | 'destination') {
    currentLocationTarget.current = target;
    requestLocation();
  }

  function swapLocations() {
    clearRouteResult();
    setOrigin(destination);
    setDestination(origin);
    setOriginText(destinationText);
    setDestinationText(originText);
  }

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
      <div className={`trip-workspace${activeTab === 'exposure' ? ' is-exposure' : ''}${activeTab === 'plan' && result && active ? ' has-route-results' : ''}`}>
        <div className="trip-sidebar">
          <header className="trips-page-heading">
            <p className="eyebrow">TRIPS</p>
            <h1 id="trips-title">Plan a trip</h1>
            <p>Compare the time and estimated air quality along your route.</p>
          </header>

          <div className="trip-tabs" role="tablist" aria-label="Trip views">
            <button id="trip-tab-plan" type="button" role="tab" aria-controls="trip-panel-plan" aria-selected={activeTab === 'plan'} onClick={() => setActiveTab('plan')}>Plan a trip</button>
            <button id="trip-tab-exposure" type="button" role="tab" aria-controls="trip-panel-exposure" aria-selected={activeTab === 'exposure'} onClick={() => setActiveTab('exposure')}>My exposure</button>
          </div>

          {activeTab === 'plan' ? (
            <div className="trip-tab-panel" id="trip-panel-plan" role="tabpanel" aria-labelledby="trip-tab-plan" tabIndex={0}>
              <form className="trip-planner" onSubmit={submitTrip}>
                <div className="trip-route-fields">
                  <PlaceField
                    id="trip-origin"
                    label="From"
                    className="trip-place-field-origin"
                    value={originText}
                    selected={origin}
                    onChange={(value) => {
                      clearRouteResult();
                      setOriginText(value);
                      setOrigin(null);
                    }}
                    onSelect={(place) => {
                      clearRouteResult();
                      setOrigin(place);
                      setOriginText(place.label);
                    }}
                    onUseCurrentLocation={() => requestCurrentLocation('origin')}
                    locating={locating}
                  />
                  <button
                    type="button"
                    className="trip-swap-button"
                    aria-label="Swap origin and destination"
                    title="Swap origin and destination"
                    onClick={swapLocations}
                    disabled={loading}
                  >
                    <span aria-hidden="true">⇄</span>
                    <span>Swap</span>
                  </button>
                  <PlaceField
                    id="trip-destination"
                    label="To"
                    className="trip-place-field-destination"
                    value={destinationText}
                    selected={destination}
                    onChange={(value) => {
                      clearRouteResult();
                      setDestinationText(value);
                      setDestination(null);
                    }}
                    onSelect={(place) => {
                      clearRouteResult();
                      setDestination(place);
                      setDestinationText(place.label);
                    }}
                    onUseCurrentLocation={() => requestCurrentLocation('destination')}
                    locating={locating}
                  />
                </div>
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
            </div>
          ) : (
            <ExposureView result={result} />
          )}
        </div>
        {activeTab === 'plan' && result && active && (
          <RouteResult
            result={result}
            selectedId={selectedResult?.id ?? ''}
            onSelect={setSelectedRouteId}
          />
        )}
      </div>
    </section>
  );
}
