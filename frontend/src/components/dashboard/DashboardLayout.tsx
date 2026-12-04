import type { ReactNode } from 'react';

import ThemeToggle from '../ThemeToggle';

interface DashboardLayoutProps {
  children: ReactNode;
  navigation?: ReactNode;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
}

export default function DashboardLayout({
  children,
  navigation,
  theme,
  onToggleTheme,
}: DashboardLayoutProps) {
  return (
    <div className="dashboard-shell">
      <header className="app-header">
        <a className="wordmark" href="/" aria-label="AI-AQI home">
          <span className="wordmark-mark" aria-hidden="true">A</span>
          <span><strong>AI-AQI</strong><small>Air near you</small></span>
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
