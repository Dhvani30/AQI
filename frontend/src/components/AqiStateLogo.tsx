import { useId } from 'react';

interface AqiStateLogoProps {
  theme: 'light' | 'dark';
}

export default function AqiStateLogo({ theme }: AqiStateLogoProps) {
  const gradientId = `airtint-logo-${useId().replaceAll(':', '')}`;

  return (
    <span className={`wordmark-logo wordmark-logo-${theme}`} aria-hidden="true">
      <svg viewBox="0 0 64 64" focusable="false">
        <defs>
          <radialGradient id={gradientId} cx="37%" cy="32%" r="75%">
            <stop offset="0%" stopColor="var(--logo-core)" />
            <stop offset="57%" stopColor="var(--logo-mid)" />
            <stop offset="100%" stopColor="var(--logo-edge)" />
          </radialGradient>
          <filter id={`${gradientId}-glow`} x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="3" />
          </filter>
        </defs>
        <circle className="wordmark-logo-glow" cx="32" cy="32" r="26" fill="var(--logo-glow)" filter={`url(#${gradientId}-glow)`} />
        <circle cx="32" cy="31" r="24" fill={`url(#${gradientId})`} />
        <circle className="wordmark-logo-rim" cx="32" cy="31" r="23.5" />
        <ellipse className="wordmark-logo-highlight" cx="25" cy="24" rx="11" ry="8" />
        <path d="M13 29c7-5 15-5 23-1s12 6 17 3" />
        <path d="M14 34c7-5 14-5 22-1s12 5 17 4" />
        <path d="M16 39c7-5 13-5 20-2s11 4 15 3" />
      </svg>
    </span>
  );
}
