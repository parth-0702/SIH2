import { Brand } from './Brand';

export const chapters = ['The eye', 'How it works', 'Doctor assignment', 'Workspace features', 'About'];
export const ids = ['eye', 'screening', 'rural', 'simulation', 'future'];

export function Navigation() {
  return (
    <header className="navigation liquid-navigation">
      <div className="navigation-glass" aria-hidden="true"><span className="glass-current glass-current-one"/><span className="glass-current glass-current-two"/></div>
      <a href="/" className="brand" aria-label="NetraScreen home"><Brand /></a>
      <div className="nav-right"><a href="/login" className="nav-login-link">Login <span aria-hidden="true">↗</span></a></div>
    </header>
  );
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

