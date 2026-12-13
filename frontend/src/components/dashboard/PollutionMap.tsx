import { useEffect } from 'react';
import L from 'leaflet';
import {
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet';

import type { UserLocation } from '../../hooks/useGeolocation';
import type { PollutantKey, StationInfo } from '../../services/api';

import 'leaflet/dist/leaflet.css';

function numericAqi(value: number | string | null): number | null {
  if (value === null || value === '-') return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function aqiTone(value: number | string | null): string {
  const numericValue = numericAqi(value);
  if (numericValue === null) return 'unknown';
  if (numericValue <= 50) return 'good';
  if (numericValue <= 100) return 'moderate';
  if (numericValue <= 150) return 'sensitive';
  if (numericValue <= 200) return 'unhealthy';
  if (numericValue <= 300) return 'very-unhealthy';
  return 'hazardous';
}

function stationIcon(value: number | string | null) {
  const numericValue = numericAqi(value);
  const label = numericValue === null ? '–' : Math.round(numericValue).toString();
  return L.divIcon({
    className: `aqi-marker aqi-marker-${aqiTone(value)}`,
    html: `<span>${label}</span>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    popupAnchor: [0, -18],
  });
}

interface PollutionMapProps {
  location: UserLocation | null;
  stations: StationInfo[];
  selectedStation: StationInfo | null;
  onSelectStation: (station: StationInfo) => void;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  searchRadiusKm: number;
}

const pollutantKeys: PollutantKey[] = ['pm25', 'pm10', 'no2', 'o3', 'co'];

function MapViewport({ location }: { location: UserLocation }) {
  const map = useMap();

  useEffect(() => {
    map.setView([location.latitude, location.longitude], 12);
  }, [location.latitude, location.longitude, map]);

  useEffect(() => {
    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [map]);

  return null;
}

function StationReadings({ station }: { station: StationInfo }) {
  const readings = pollutantKeys
    .map((key) => ({ key, ...station.pollutants[key] }))
    .filter((reading) => reading.value !== null);

  if (readings.length === 0) return <p>No pollutant values reported.</p>;

  return (
    <ul className="station-popup-readings">
      {readings.map((reading) => (
        <li key={reading.key}>{reading.key.toUpperCase()}: {reading.value} {reading.unit}</li>
      ))}
    </ul>
  );
}

export default function PollutionMap({
  location,
  stations,
  selectedStation,
  onSelectStation,
  loading,
  error,
  onRetry,
  searchRadiusKm,
}: PollutionMapProps) {
  if (!location) {
    return (
      <section className="panel map-panel" aria-labelledby="map-title">
        <div className="panel-heading map-panel-heading"><div><p className="eyebrow">AIR QUALITY · LIVE</p><h2 id="map-title">Regional air layer</h2></div><span className="map-live-pill"><i /> LIVE</span></div>
        <div className="map-empty">Share your location to see nearby monitoring stations.</div>
      </section>
    );
  }

  return (
    <section className="panel map-panel" aria-labelledby="map-title">
      <div className="panel-heading">
        <div><p className="eyebrow">AIR QUALITY · LIVE</p><h2 id="map-title">Regional air layer</h2></div>
        <div className="map-heading-meta"><span className="map-live-pill"><i /> LIVE</span><span className="muted-label">{searchRadiusKm} km radius</span></div>
      </div>
      <div className={`map-content${selectedStation ? ' map-content-selected' : ''}`}>
        <div className="map-frame">
          <MapContainer
            center={[location.latitude, location.longitude]}
            zoom={12}
            zoomControl={false}
            scrollWheelZoom
            className="leaflet-map"
          >
            <MapViewport location={location} />
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <Marker
              position={[location.latitude, location.longitude]}
              icon={L.divIcon({ className: 'aqi-marker aqi-marker-user', html: '<span aria-hidden="true">⌖</span>', iconSize: [36, 36], iconAnchor: [18, 18] })}
              title="Your device location"
              alt="Your device location"
            >
              <Popup>Your device location</Popup>
            </Marker>
            {stations.map((station) => (
              <Marker
                key={station.uid}
                position={[station.latitude, station.longitude]}
                icon={stationIcon(station.aqi)}
                title={`${station.name}, AQI ${station.aqi ?? 'unavailable'}`}
                eventHandlers={{ click: () => onSelectStation(station) }}
              >
                <Tooltip permanent direction="bottom" offset={[0, 13]} className="aqi-marker-name">{station.name}</Tooltip>
                <Popup>
                  <strong>{station.name}</strong>
                  <p>AQI: {station.aqi ?? '—'}</p>
                  <p>{station.distance_km.toFixed(1)} km away</p>
                  <StationReadings station={station} />
                </Popup>
              </Marker>
            ))}
          </MapContainer>
          {loading && <div className="map-status">Loading nearby stations…</div>}
          {error && (
            <div className="map-status map-error" role="alert">
              <span>{error}</span><button type="button" onClick={onRetry}>Retry</button>
            </div>
          )}
        </div>
        <aside className="station-detail" aria-live="polite">
          {selectedStation ? (
            <>
              <p className="eyebrow">SELECTED STATION</p>
              <h3>{selectedStation.name}</h3>
              <strong className="station-aqi">AQI {selectedStation.aqi ?? '—'}</strong>
              <p className="station-distance">{selectedStation.distance_km.toFixed(1)} km from your location</p>
              <p className="station-coordinates">{selectedStation.latitude.toFixed(3)}, {selectedStation.longitude.toFixed(3)}</p>
              <StationReadings station={selectedStation} />
              <p className="muted-label">Observed {selectedStation.source_timestamp ? new Date(selectedStation.source_timestamp).toLocaleString() : 'time unavailable'}</p>
            </>
          ) : (
            <>
              <p className="eyebrow">STATION DETAILS</p>
              <h3>Select a marker</h3>
              <p>Choose a nearby station to view its available readings.</p>
              {!loading && !error && stations.length === 0 && <p>No stations were returned in this area.</p>}
            </>
          )}
        </aside>
      </div>
    </section>
  );
}
