import { useState } from 'react';
import { LogoLoader } from './LogoLoader';

/** Mount with key={src}, so another case starts with its own loading state. */
export function LoadingImage({ src, alt, className }: { src: string; alt: string; className?: string }) {
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  return <div className="loading-image" aria-busy={status === 'loading'}>
    {status === 'loading' && <LogoLoader label="Loading image…" />}
    {status === 'error' ? <div className="loading-image-error"><p role="alert">Image could not be loaded.</p><button className="button" onClick={() => { setAttempt(a => a + 1); setStatus('loading'); }}>Retry image</button></div> :
      <img key={attempt} src={src} alt={alt} className={className} style={status === 'loading' ? { position: 'absolute', opacity: 0, inset: 0 } : undefined}
        onLoad={() => setStatus('ready')} onError={() => setStatus('error')} />}
  </div>;
}
