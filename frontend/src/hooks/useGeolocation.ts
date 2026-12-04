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
  const [location, setLocation] = useState<UserLocation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);

  useEffect(() => () => {
    requestId.current += 1;
  }, []);

  const requestLocation = useCallback(() => {
    const id = ++requestId.current;
    if (!navigator.geolocation) {
      setError('Location is unavailable. Open this app over HTTPS or localhost and check browser permission.');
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
      setLocation(currentLocation);
      onLocation?.(currentLocation);
      setLoading(false);
    };

    const onStandardError = (positionError: GeolocationPositionError) => {
      if (id !== requestId.current) return;
      setError(describeError(positionError));
      setLoading(false);
    };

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

        navigator.geolocation.getCurrentPosition(
          (position) => onSuccess(position, 'standard'),
          onStandardError,
          { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 },
        );
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 },
    );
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
    setLocation(currentLocation);
    onLocation?.(currentLocation);
    setLoading(false);
    setError(null);
  }, [onLocation]);

  return { location, loading, error, requestLocation, setManualLocation };
}
