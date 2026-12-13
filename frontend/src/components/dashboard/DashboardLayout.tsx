import type { ReactNode } from 'react';

import ThemeToggle from '../ThemeToggle';

interface DashboardLayoutProps {
  children: ReactNode;
  navigation?: ReactNode;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  locationLabel?: string | null;
}

export default function DashboardLayout({
  children,
  navigation,
  theme,
  onToggleTheme,
  locationLabel,
}: DashboardLayoutProps) {
  return (
    <div className="dashboard-shell">
      <header className="app-header">
        <div className="mobile-location-chip" aria-label={`Air near you${locationLabel ? `, ${locationLabel}` : ''}`}>
          <span className="mobile-location-chip-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24"><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></svg>
          </span>
          <span>
            <small>AIR NEAR YOU · LIVE</small>
            <strong>{locationLabel ?? 'Nearby monitoring area'}</strong>
          </span>
        </div>
        <a className="wordmark" href="/" aria-label="AirTint home">
          <img
            className={`wordmark-logo wordmark-logo-${theme}`}
            src={theme === 'dark' ? '/airtint-logo-light.svg' : '/airtint-logo-dark.svg'}
            alt=""
            aria-hidden="true"
          />
          <span><strong>AirTint</strong><small>Air near you</small></span>
        </a>
        <div className="app-header-actions">
          <span className="header-indicator"><span /> LIVE</span>
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
        </div>
      </header>
      {navigation}
      <main className="dashboard-content">{children}</main>
      <footer className="app-footer">
        <span>Air readings can vary by station and update time.</span>
        <span>When you request a location fix, its coordinates are stored in location history.</span>
      </footer>
    </div>
  );
}
