import { useEffect, useMemo, useRef, useState } from 'react';
import { fetchAuthenticatedImageBlob, type WalkthroughEvent, type WalkthroughRecord } from '../api';
import './walkthrough.css';

interface WalkthroughPlayerProps {
  walkthrough: WalkthroughRecord;
  retinaPhotoUrl: string;
  authenticated?: boolean;
  language?: 'en' | 'hi';
  title?: string;
  /** Optional local preview URLs before upload */
  localAudioUrl?: string;
  localDoctorPhotoUrl?: string;
}

function formatMs(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function interpolatePointer(events: WalkthroughEvent[], tMs: number): { x: number; y: number; active: boolean } {
  if (!events.length) return { x: 0.5, y: 0.5, active: false };
  const sorted = events;
  if (tMs <= sorted[0].t) return { x: sorted[0].x, y: sorted[0].y, active: tMs >= sorted[0].t - 250 };
  for (let i = 1; i < sorted.length; i++) {
    if (sorted[i].t >= tMs) {
      const prev = sorted[i - 1];
      const next = sorted[i];
      const gap = next.t - prev.t;
      if (gap <= 0 || gap > 3500) return { x: prev.x, y: prev.y, active: true };
      const ratio = (tMs - prev.t) / gap;
      return {
        x: prev.x + (next.x - prev.x) * ratio,
        y: prev.y + (next.y - prev.y) * ratio,
        active: true,
      };
    }
  }
  const last = sorted[sorted.length - 1];
  return { x: last.x, y: last.y, active: true };
}

function useMaybeAuthMedia(url: string | null | undefined, authenticated: boolean): string {
  const [resolved, setResolved] = useState('');
  useEffect(() => {
    if (!url) { setResolved(''); return; }
    if (!authenticated || url.startsWith('blob:') || url.startsWith('data:')) {
      setResolved(url);
      return;
    }
    const ctrl = new AbortController();
    let blobUrl = '';
    fetchAuthenticatedImageBlob(url, ctrl.signal)
      .then(next => { blobUrl = next; setResolved(next); })
      .catch(() => { if (!ctrl.signal.aborted) setResolved(''); });
    return () => {
      ctrl.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [url, authenticated]);
  return resolved;
}

export function WalkthroughPlayer({
  walkthrough,
  retinaPhotoUrl,
  authenticated = false,
  language = 'en',
  title,
  localAudioUrl,
  localDoctorPhotoUrl,
}: WalkthroughPlayerProps) {
  const hi = language === 'hi';
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentMs, setCurrentMs] = useState(0);
  const [durationMs, setDurationMs] = useState(walkthrough.duration_ms || 0);
  const [speed, setSpeed] = useState(1);
  const [muted, setMuted] = useState(false);
  const [cornerLeft, setCornerLeft] = useState(false);
  const [showTooltipId, setShowTooltipId] = useState<number | null>(null);

  const imgSrc = useMaybeAuthMedia(retinaPhotoUrl, authenticated);
  const audioSrc = useMaybeAuthMedia(localAudioUrl ?? walkthrough.audio_url, authenticated && !localAudioUrl);
  const videoSrc = useMaybeAuthMedia(walkthrough.has_video ? walkthrough.video_url : null, authenticated);
  const photoSrc = useMaybeAuthMedia(localDoctorPhotoUrl ?? walkthrough.doctor_photo_url, authenticated && !localDoctorPhotoUrl);

  const pins = useMemo(
    () => walkthrough.events.filter(ev => ev.kind === 'pin'),
    [walkthrough.events],
  );
  const pointer = useMemo(
    () => interpolatePointer(walkthrough.events, currentMs),
    [walkthrough.events, currentMs],
  );

  useEffect(() => {
    setPlaying(false);
    setCurrentMs(0);
    setDurationMs(walkthrough.duration_ms || 0);
  }, [walkthrough.id, walkthrough.duration_ms]);

  // Smooth RAF timer synced directly to <audio>.currentTime so finger animation never drifts
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const tick = () => {
      const el = audioRef.current;
      if (el) {
        const ms = el.currentTime * 1000;
        setCurrentMs(ms);
        const vid = videoRef.current;
        if (vid && Math.abs(vid.currentTime - el.currentTime) > 0.25) {
          vid.currentTime = el.currentTime;
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing]);

  const activePinIdx = useMemo(() => {
    let idx = -1;
    pins.forEach((p, i) => { if (currentMs >= p.t - 300) idx = i; });
    return idx;
  }, [pins, currentMs]);

  const togglePlay = async () => {
    const el = audioRef.current;
    if (!el || !audioSrc) return;
    if (playing) {
      el.pause();
      videoRef.current?.pause();
      setPlaying(false);
      return;
    }
    try {
      el.playbackRate = speed;
      await el.play();
      if (videoRef.current && videoSrc) {
        videoRef.current.currentTime = el.currentTime;
        videoRef.current.playbackRate = speed;
        void videoRef.current.play().catch(() => {});
      }
      setPlaying(true);
    } catch {
      setPlaying(false);
    }
  };

  const seekTo = (ms: number) => {
    const clamped = Math.max(0, Math.min(durationMs || ms, ms));
    setCurrentMs(clamped);
    if (audioRef.current) audioRef.current.currentTime = clamped / 1000;
    if (videoRef.current && videoSrc) videoRef.current.currentTime = clamped / 1000;
  };

  const cycleSpeed = () => {
    const next = speed === 1 ? 1.25 : speed === 1.25 ? 0.8 : 1;
    setSpeed(next);
    if (audioRef.current) audioRef.current.playbackRate = next;
    if (videoRef.current) videoRef.current.playbackRate = next;
  };

  const initials = (walkthrough.doctor_name || 'Dr')
    .replace(/^Dr\.?\s*/i, '')
    .split(/\s+/)
    .slice(0, 2)
    .map(p => p[0]?.toUpperCase() || '')
    .join('') || 'DR';

  const heading = title || (hi ? 'डॉक्टर का निर्देशित रेटिना विवरण' : 'Doctor-guided retinal walkthrough');

  return (
    <section className="wt-player" aria-label={heading}>
      <div className="wt-header" style={{ paddingBottom: 10 }}>
        <div>
          <span className="wt-eyebrow">{hi ? 'डॉक्टर द्वारा रिकॉर्ड किया गया' : 'RECORDED BY SPECIALIST'}</span>
          <h3 style={{ margin: 0, fontSize: 17, color: '#243c48' }}>{heading}</h3>
          <p style={{ margin: '3px 0 0', fontSize: 12, color: '#607582' }}>
            {walkthrough.doctor_name}{walkthrough.doctor_place ? ` · ${walkthrough.doctor_place}` : ''}
          </p>
        </div>
        {walkthrough.video_status === 'ready' && walkthrough.has_video ? (
          <span className="wt-status-pill is-ready">{hi ? 'लिप-सिंक वीडियो' : 'Lip-sync video ready'}</span>
        ) : walkthrough.video_status === 'processing' ? (
          <span className="wt-status-pill is-processing">{hi ? 'वीडियो तैयार हो रहा है' : 'Video rendering'}</span>
        ) : (
          <span className="wt-status-pill">{hi ? 'ऑडियो + प्रोफ़ाइल फोटो' : 'Audio + photo'}</span>
        )}
      </div>

      {/* Main retinal stage with synced pointer, pins, and Zoom-style corner doctor bubble */}
      <div className="wt-stage-wrap">
        {imgSrc ? (
          <img src={imgSrc} alt={hi ? 'रेटिना छवि' : 'Retinal photograph'} className="wt-stage-img" />
        ) : (
          <div className="wt-stage-placeholder">{hi ? 'रेटिना छवि लोड हो रही है…' : 'Loading retinal photograph…'}</div>
        )}

        {pins.map((pin, idx) => (
          <button
            key={`${pin.t}-${idx}`}
            type="button"
            className={`wt-pin${activePinIdx === idx ? ' is-active' : ''}`}
            style={{ left: `${pin.x * 100}%`, top: `${pin.y * 100}%` }}
            aria-label={`Jump to marker ${idx + 1}${pin.label ? `: ${pin.label}` : ''}`}
            onClick={() => seekTo(pin.t)}
            onMouseEnter={() => setShowTooltipId(idx)}
            onMouseLeave={() => setShowTooltipId(null)}
            onFocus={() => setShowTooltipId(idx)}
            onBlur={() => setShowTooltipId(null)}
          >
            {idx + 1}
            {(showTooltipId === idx || activePinIdx === idx) && pin.label && (
              <span className="wt-pin-tooltip">{pin.label}</span>
            )}
          </button>
        ))}

        {pointer.active && (
          <div
            className="wt-pointer"
            style={{ left: `${pointer.x * 100}%`, top: `${pointer.y * 100}%` }}
            aria-hidden="true"
          >
            <div className={`wt-pointer-ring${playing ? ' is-pulsing' : ''}`} />
            <svg className="wt-pointer-hand" viewBox="0 0 28 28" fill="none">
              <path
                d="M11 3.5a2 2 0 0 1 4 0v8.2l1.2-.5a2 2 0 0 1 2.7 1.1l.2.5a2 2 0 0 1 2.5 1l.4.8a2 2 0 0 1 1.7 2.2l-.7 5.2A4.5 4.5 0 0 1 18.5 26H13a5.5 5.5 0 0 1-4.8-2.8l-3.4-6.1a1.9 1.9 0 0 1 3.1-2.1L11 18V3.5Z"
                fill="#ffffff"
                stroke="#183640"
                strokeWidth="1.6"
                strokeLinejoin="round"
              />
            </svg>
          </div>
        )}

        {/* Corner Zoom-style Doctor Bubble */}
        <div className={`wt-corner-pip${cornerLeft ? ' is-left' : ''}${playing ? ' is-speaking' : ''}`}>
          <div className="wt-pip-media">
            {videoSrc ? (
              <video ref={videoRef} src={videoSrc} muted playsInline preload="metadata" />
            ) : photoSrc ? (
              <img src={photoSrc} alt={walkthrough.doctor_name || 'Doctor'} />
            ) : (
              <span>{initials}</span>
            )}
            <button
              type="button"
              className="wt-pip-swap"
              title={hi ? 'कोना बदलें' : 'Move corner'}
              aria-label={hi ? 'कोना बदलें' : 'Move doctor view corner'}
              onClick={() => setCornerLeft(v => !v)}
            >
              ↔
            </button>
            {videoSrc && <span className="wt-pip-badge">{hi ? 'AI सिंक' : 'Synced'}</span>}
          </div>
          <div className="wt-pip-caption">{walkthrough.doctor_name || (hi ? 'डॉक्टर' : 'Specialist')}</div>
        </div>
      </div>

      {/* Hidden audio driver */}
      {audioSrc && (
        <audio
          ref={audioRef}
          src={audioSrc}
          muted={muted}
          preload="metadata"
          onLoadedMetadata={e => {
            const d = e.currentTarget.duration;
            if (Number.isFinite(d) && d > 0) setDurationMs(Math.round(d * 1000));
          }}
          onEnded={() => {
            setPlaying(false);
            videoRef.current?.pause();
          }}
        />
      )}

      {/* Playback controls */}
      <div className="wt-controls">
        <button
          type="button"
          className="wt-play-btn"
          aria-label={playing ? (hi ? 'रोकें' : 'Pause') : (hi ? 'चलाएँ' : 'Play')}
          disabled={!audioSrc}
          onClick={() => void togglePlay()}
        >
          {playing ? (
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><rect x="3" y="2.5" width="3.5" height="11" rx="1" /><rect x="9.5" y="2.5" width="3.5" height="11" rx="1" /></svg>
          ) : (
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><path d="M4 2.5l9 5.5-9 5.5V2.5z" /></svg>
          )}
        </button>
        <span className="wt-timer">{formatMs(currentMs)}</span>
        <div className="wt-scrub-wrap">
          <input
            type="range"
            className="wt-scrub"
            min={0}
            max={Math.max(1000, durationMs)}
            step={100}
            value={Math.min(currentMs, Math.max(1000, durationMs))}
            aria-label={hi ? 'वॉकथ्रू समय बदलें' : 'Seek walkthrough timeline'}
            onChange={e => seekTo(Number(e.target.value))}
          />
        </div>
        <span className="wt-timer" style={{ textAlign: 'right' }}>{formatMs(durationMs)}</span>
        <button type="button" className="wt-speed-btn" onClick={cycleSpeed}>{speed}×</button>
        <button
          type="button"
          className="wt-speed-btn"
          aria-pressed={muted}
          onClick={() => {
            const next = !muted;
            setMuted(next);
            if (audioRef.current) audioRef.current.muted = next;
          }}
        >
          {muted ? (hi ? 'म्यूट' : 'Muted') : (hi ? 'आवाज़' : 'Sound')}
        </button>
      </div>

      {/* Jump to numbered retinal spots */}
      {pins.length > 0 && (
        <div className="wt-pin-row" aria-label={hi ? 'चिह्नित बिंदु' : 'Marked spots'}>
          {pins.map((pin, idx) => (
            <button
              key={`chip-${pin.t}-${idx}`}
              type="button"
              className={`wt-pin-chip${activePinIdx === idx ? ' is-active' : ''}`}
              onClick={() => seekTo(pin.t)}
            >
              <b>{idx + 1}</b>
              <span>{pin.label || (hi ? `बिंदु ${idx + 1}` : `Spot ${idx + 1}`)} · {formatMs(pin.t)}</span>
            </button>
          ))}
        </div>
      )}

      {walkthrough.summary_note && (
        <p className="wt-summary-note">{walkthrough.summary_note}</p>
      )}

      <p className="wt-disclosure">
        {walkthrough.has_video && walkthrough.video_status === 'ready'
          ? (hi
            ? `कोने का वीडियो ${walkthrough.doctor_name} की प्रोफ़ाइल फोटो और उनकी वास्तविक रिकॉर्ड की गई आवाज़ से AI लिप-सिंक द्वारा बनाया गया है। रेटिना बिंदु डॉक्टर ने स्वयं चिह्नित किए हैं।`
            : `Corner clip is AI lip-synced from ${walkthrough.doctor_name}'s consented profile photo and recorded voice. Retinal spots were marked manually by the doctor.`)
          : (hi
            ? `डॉक्टर ${walkthrough.doctor_name} द्वारा रिकॉर्ड की गई आवाज़ और हाथ से चिह्नित रेटिना बिंदु। यह अंतिम निदान नहीं है।`
            : `Recorded voice and manually marked retinal spots by ${walkthrough.doctor_name}. Screening explanation only — not a substitute for in-person care.`)}
      </p>
    </section>
  );
}
