import { LogoLoader } from '../components/LogoLoader';
import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api, type Case } from '../api';

export default function RetinaViewer() {
  const [params] = useSearchParams();
  const eye = params.get('eye');
  const { caseId } = useParams();
  const navigate = useNavigate();
  const [record, setRecord] = useState<Case | null>(null);
  const [source, setSource] = useState('');
  const [decoded, setDecoded] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState('');
  const [zoom, setZoom] = useState(1);
  const [natural, setNatural] = useState({ width: 1, height: 1 });
  const [size, setSize] = useState({ width: 1, height: 1 });
  const stage = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!stage.current) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(stage.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = '';
    setSource(''); setDecoded(false); setRecord(null); setError(''); setZoom(1);
    (async () => {
      try {
        const item = await api.doc.caseDetail(caseId!);
        if (controller.signal.aborted) return;
        if (eye && ((eye !== 'right' && eye !== 'left') || !item.eyes?.[eye])) {
          setError('This eye was not captured.'); return;
        }
        setRecord(eye === 'right' || eye === 'left' ? {...item, ...item.eyes?.[eye], urgent: item.urgent, primary_eye: eye} : item);
        if (item.simulated) { setError('This simulated case has no retinal photo.'); return; }
        const token = localStorage.getItem('netra_jwt');
        const response = await fetch(api.doc.imageUrl(caseId!, 'photo') + (eye ? '&eye=' + eye : ''), {
          signal: controller.signal, headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (!response.ok) throw new Error('The retinal image is unavailable or you no longer have access to this case.');
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob); setSource(objectUrl);
      } catch (err) { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Could not load the retinal image.'); }
    })();
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [caseId, attempt, eye]);
  const scale = Math.min(Math.max(1, size.width - 48) / natural.width, Math.max(1, size.height - 48) / natural.height, 1);
  const fit = () => { setZoom(1); stage.current?.scrollTo({ top: 0, left: 0 }); };
  const goBack = () => {
    if (window.history.length > 1) navigate(-1);
    else navigate(`/doctor?case=${caseId}`, { replace: true });
  };
  return <main className="retina-inspector">
    <header className="retina-toolbar">
      <div><button className="retina-back" type="button" onClick={goBack}>← Back to case details</button><h1>{record?.patient_name || 'Retinal image'} {record?.primary_eye && '· ' + record.primary_eye + ' eye'}</h1><p>{record?.image_enhanced ? `Enhanced derivative used for inference · ${record.enhancement_version ?? 'version unavailable'} · original retained` : 'Original retinal photograph · no colour adjustments'}</p></div>
      <div className="retina-controls" aria-label="Image zoom controls">
        <button disabled={!source || zoom <= 1} onClick={() => setZoom(z => Math.max(1, z - .5))} aria-label="Zoom out">−</button>
        <output aria-live="polite">{Math.round(zoom * 100)}% of fit</output>
        <button disabled={!source || zoom >= 5} onClick={() => setZoom(z => Math.min(5, z + .5))} aria-label="Zoom in">+</button>
        <button disabled={!source} onClick={fit}>Fit image</button>
      </div>
    </header>
    <div className="retina-stage" ref={stage} tabIndex={0} aria-label="Retinal photograph. Scroll to explore when zoomed in.">
      {error ? <div className="retina-message"><p role="alert">{error}</p>{!record?.simulated && <button onClick={() => setAttempt(a => a + 1)}>Retry image</button>}</div> : source ? <div className="retina-image-space">
        {!decoded && <LogoLoader dark label="Preparing retinal image…" />}
        <img src={source} alt={`Retinal photograph for ${record?.patient_name ?? 'selected case'}`} draggable={false}
          onLoad={e => { setNatural({ width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight }); setDecoded(true); }}
          onError={() => setError('The image could not be displayed. Return to the case queue and retry.')}
          style={{ position: decoded ? undefined : 'absolute', opacity: decoded ? 1 : 0, width: natural.width * scale * zoom, height: natural.height * scale * zoom }} />
      </div> : <LogoLoader dark label="Loading retinal image…" />}
    </div>
    <footer className="retina-viewer-note">Use + / − to zoom. Scroll horizontally or vertically to inspect the enlarged image.</footer>
  </main>;
}
