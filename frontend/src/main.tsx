import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import { RootApp as App } from './App.tsx';

if ('serviceWorker' in navigator) {
  void navigator.serviceWorker.getRegistrations().then(async (registrations) => {
    await Promise.all(registrations.filter((registration) =>
      registration.active?.scriptURL.endsWith('/sw.js'),
    ).map(async (registration) => {
      const subscription = await registration.pushManager.getSubscription();
      await subscription?.unsubscribe();
      await registration.unregister();
    }));
  }).catch((error: unknown) => {
    console.warn('Could not remove the previous AirTint service worker', error);
  });
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
