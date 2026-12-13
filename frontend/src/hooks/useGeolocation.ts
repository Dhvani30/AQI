import { useCallback, useEffect, useRef, useState } from 'react';

export type LocationSource = 'device' | 'manual';

export interface UserLocation {
  latitude: number;
  longitude: number;
  accuracy: number | null;
  timestamp: number;
  source: LocationSource;
  label?: string;
  accuracyMode?: 'high' | 'standard' | null;
}

type LocationHandler = (location: UserLocation) => void;
const LAST_LOCATION_KEY = 'aqi_last_location';

function readLastLocation(): UserLocation | null {
  try {
    const stored = window.localStorage.getItem(LAST_LOCATION_KEY);
    if (!stored) return null;
    const value = JSON.parse(stored) as Partial<UserLocation>;
    if (
      typeof value.latitude !== 'number'
      || !Number.isFinite(value.latitude)
      || value.latitude < -90
      || value.latitude > 90
      || typeof value.longitude !== 'number'
      || !Number.isFinite(value.longitude)
      || value.longitude < -180
      || value.longitude > 180
    ) return null;
    return {
      latitude: value.latitude,
      longitude: value.longitude,
      accuracy: null,
      timestamp: typeof value.timestamp === 'number' && Number.isFinite(value.timestamp)
        ? value.timestamp
        : Date.now(),
      source: value.source === 'manual' ? 'manual' : 'device',
      label: typeof value.label === 'string' ? value.label : undefined,
      accuracyMode: null,
    };
  } catch {
    return null;
  }
}

function saveLastLocation(location: UserLocation): void {
  try {
    window.localStorage.setItem(LAST_LOCATION_KEY, JSON.stringify(location));
  } catch (error) {
    console.warn('Could not save the last location on this device', error);
  }
}

export function clearLastKnownLocation(): void {
  try {
    window.localStorage.removeItem(LAST_LOCATION_KEY);
  } catch (error) {
    console.warn('Could not clear the last location from this device', error);
  }
}

function describeError(error: GeolocationPositionError): string {
  if (error.code === error.PERMISSION_DENIED) {
    return 'Location permission is blocked. Allow it in your browser or device settings, then try again.';
  }
  if (error.code === error.POSITION_UNAVAILABLE) {
    return 'Your device could not determine a location. Turn on location services and try again.';
  }
  if (error.code === error.TIMEOUT) {
    return 'Location lookup timed out. Check that location services are on and try again.';
  }
  return 'Could not get your location. Check browser permission and device location settings, then try again.';
}

export function useGeolocation(onLocation?: LocationHandler) {
  const [location, setLocation] = useState<UserLocation | null>(() => readLastLocation());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const restoredAtStartup = useRef(location !== null);
  const checkedStartupPermission = useRef(false);

  useEffect(() => () => {
    requestId.current += 1;
  }, []);

  const requestLocation = useCallback(() => {
    const id = ++requestId.current;
    if (!navigator.geolocation) {
      setError('Location is unavailable. Open this app over HTTPS or localhost and check browser permission.');
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    const onSuccess = (position: GeolocationPosition, accuracyMode: 'high' | 'standard') => {
      if (id !== requestId.current) return;
      const currentLocation = {
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy,
        timestamp: position.timestamp,
        source: 'device',
        accuracyMode,
      } satisfies UserLocation;
      saveLastLocation(currentLocation);
      setLocation(currentLocation);
      onLocation?.(currentLocation);
      setLoading(false);
    };

    const onStandardError = (positionError: GeolocationPositionError) => {
      if (id !== requestId.current) return;
      setError(describeError(positionError));
      setLoading(false);
    };

    try {
      navigator.geolocation.getCurrentPosition(
        (position) => onSuccess(position, 'high'),
        (highAccuracyError) => {
          if (id !== requestId.current) return;
          // Permission denial cannot be fixed by retrying with lower accuracy.
          if (highAccuracyError.code === highAccuracyError.PERMISSION_DENIED) {
            setError(describeError(highAccuracyError));
            setLoading(false);
            return;
          }

          try {
            navigator.geolocation.getCurrentPosition(
              (position) => onSuccess(position, 'standard'),
              onStandardError,
              { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 },
            );
          } catch {
            setError('Could not get your location. Check browser permission and device location settings, then try again.');
            setLoading(false);
          }
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 },
      );
    } catch {
      setError('Could not start a location request. Check browser permission and device location settings, then try again.');
      setLoading(false);
    }
  }, [onLocation]);

  const setManualLocation = useCallback((place: { latitude: number; longitude: number; label: string }) => {
    requestId.current += 1;
    const currentLocation = {
      latitude: place.latitude,
      longitude: place.longitude,
      accuracy: null,
      timestamp: Date.now(),
      source: 'manual',
      label: place.label,
      accuracyMode: null,
    } satisfies UserLocation;
    saveLastLocation(currentLocation);
    setLocation(currentLocation);
    onLocation?.(currentLocation);
    setLoading(false);
    setError(null);
  }, [onLocation]);

  useEffect(() => {
    if (!restoredAtStartup.current || checkedStartupPermission.current || !navigator.permissions) return;
    checkedStartupPermission.current = true;
    let active = true;
    navigator.permissions.query({ name: 'geolocation' })
      .then((permission) => {
        if (active && permission.state === 'granted') requestLocation();
      })
      .catch((cause: unknown) => {
        console.warn('Could not check geolocation permission on startup', cause);
      });
    return () => { active = false; };
  }, [requestLocation]);

  return { location, loading, error, requestLocation, setManualLocation };
}
