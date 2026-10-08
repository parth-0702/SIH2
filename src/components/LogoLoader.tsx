import { useEffect, useState } from 'react';

export function LogoLoader({ label = 'Loading your workspace…', labels, fullscreen = false, dark = false }: {
  label?: string; labels?: readonly string[]; fullscreen?: boolean; dark?: boolean;
}) {
  const messages = labels?.length ? labels : [label];
  const [messageIndex, setMessageIndex] = useState(0);

  useEffect(() => {
    setMessageIndex(0);
    if (messages.length < 2) return;
    const timer = window.setInterval(() => {
      setMessageIndex(current => {
        if (current >= messages.length - 1) {
          window.clearInterval(timer);
          return current;
        }
        return current + 1;
      });
    }, 1250);
    return () => window.clearInterval(timer);
  }, [label, labels]);

  return <div className={`logo-loader${fullscreen ? ' logo-loader-fullscreen' : ''}${dark ? ' logo-loader-dark' : ''}`} role="status" aria-live="polite" aria-busy="true">
    <div className="logo-loader-emblem" aria-hidden="true">
      <svg viewBox="0 0 80 80" fill="none">
        <circle className="logo-loader-halo" cx="40" cy="40" r="36" />
        <g transform="translate(8 8)">
          <path className="logo-loader-lid lid-top" pathLength="100" d="M6 32C13 21 22 15 32 15c8 0 15 3 21 10" />
          <path className="logo-loader-lid lid-bottom" pathLength="100" d="M58 32C51 43 42 49 32 49c-8 0-15-3-21-10" />
          <g className="logo-loader-iris"><circle cx="32" cy="32" r="10.5" stroke="#62B7A4" strokeWidth="4" /><circle cx="32" cy="32" r="6" fill="#358D82" /><circle cx="35" cy="29" r="2.5" fill="#EAF9F2" /></g>
          <circle className="logo-loader-point" cx="57" cy="20" r="3" fill="#62B7A4" />
        </g>
      </svg>
    </div>
    <b className="logo-loader-wordmark">netra<span>screen</span></b>
    <p key={messageIndex} className="logo-loader-message">{messages[messageIndex]}</p>
    <div className="logo-loader-track" aria-hidden="true"><i /></div>
  </div>;
}
