import { useEffect, useState } from 'react';

export const chapters = ['The eye', 'How it works', 'Rural scale', 'Prototype status', 'About'];
export const ids = ['eye', 'screening', 'rural', 'simulation', 'future'];

export function Navigation() {
  return <header className="navigation"><span className="brand">NETRA<span>SCREEN</span></span><div className="nav-right"><a href="/login" className="nav-login-link">Login</a></div></header>;
}

export function ScrollProgress({ active }: { active: number }) {
  return (
    <aside className="chapter-nav" aria-label="Story chapters">
      <span className="vertical-label">A JOURNEY INTO VISION</span>
      {ids.map((id, i) => (
        <span
          key={id}
          aria-label={`Scene ${i + 1}: ${chapters[i]}`}
          aria-current={active === i ? 'step' : undefined}
          className={active === i ? 'active' : ''}
        >
          <span>{String(i + 1).padStart(2, '0')}</span>
          <i />
        </span>
      ))}
      <span className="chapter-end">05</span>
    </aside>
  );
}

export function FloatingAnnotation({
  title,
  text,
  className = '',
}: {
  title: string;
  text: string;
  className?: string;
}) {
  return (
    <div className={`annotation ${className}`}>
      <span className="annotation-dot" />
      <div>
        <span>{title}</span>
        <small>{text}</small>
      </div>
    </div>
  );
}

export function Loader() {
  const [step, setStep] = useState(0);

  useEffect(() => {
    const a = setTimeout(() => setStep(1), 450);
    const b = setTimeout(() => setStep(2), 1000);
    const c = setTimeout(() => setStep(3), 1450);
    return () => {
      clearTimeout(a);
      clearTimeout(b);
      clearTimeout(c);
    };
  }, []);

  return (
    <div className={`loader ${step === 3 ? 'loaded' : ''}`} aria-hidden={step === 3}>
      <div className="loader-orbit">
        <span />
      </div>
      <p role="status">
        {['INITIALIZING RETINAL VISION…', 'LOADING VISUAL SYSTEM…', 'READY', 'READY'][step]}
      </p>
      <small>NETRA-SCREEN / PROTOTYPE</small>
    </div>
  );
}
