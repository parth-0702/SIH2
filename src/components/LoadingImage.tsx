import { useState, useEffect } from 'react';
import { LogoLoader } from './LogoLoader';
import { fetchAuthenticatedImageBlob } from '../api';

/**
 * Loads and displays an image securely using Bearer authorization.
 * Handles Render/Vercel cross-origin blob requests and cleans up Object URLs.
 */
export function LoadingImage({ src, alt, className }: { src: string; alt: string; className?: string }) {
  const [blobUrl, setBlobUrl] = useState<string>('');
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!src) {
      setStatus('error');
      return;
    }

    // Direct display for data URLs or already-created blob URLs
    if (src.startsWith('data:') || src.startsWith('blob:')) {
      setBlobUrl(src);
      setStatus('ready');
      return;
    }

    const controller = new AbortController();
    let currentObjectUrl = '';
    setStatus('loading');
    setBlobUrl('');

    (async () => {
      try {
        currentObjectUrl = await fetchAuthenticatedImageBlob(src, controller.signal);
        if (controller.signal.aborted) {
          URL.revokeObjectURL(currentObjectUrl);
          return;
        }
        setBlobUrl(currentObjectUrl);
        setStatus('ready');
      } catch (err: unknown) {
        if (!controller.signal.aborted) {
          setStatus('error');
        }
      }
    })();

    return () => {
      controller.abort();
      if (currentObjectUrl) {
        URL.revokeObjectURL(currentObjectUrl);
      }
    };
  }, [src, attempt]);

  return (
    <div className="loading-image" aria-busy={status === 'loading'}>
      {status === 'loading' && <LogoLoader label="Loading image…" />}
      {status === 'error' ? (
        <div className="loading-image-error">
          <p role="alert">Image could not be loaded.</p>
          <button
            type="button"
            className="button"
            onClick={() => {
              setAttempt(a => a + 1);
              setStatus('loading');
            }}
          >
            Retry image
          </button>
        </div>
      ) : (
        blobUrl && (
          <img
            src={blobUrl}
            alt={alt}
            className={className}
            style={status === 'loading' ? { position: 'absolute', opacity: 0, inset: 0 } : undefined}
            onLoad={() => setStatus('ready')}
            onError={() => setStatus('error')}
          />
        )
      )}
    </div>
  );
}
