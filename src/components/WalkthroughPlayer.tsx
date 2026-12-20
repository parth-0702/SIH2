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
  localVideoUrl?: string;
  localDoctorPhotoUrl?: string;
}

function formatMs(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function interpolatePointer(events: WalkthroughEvent[], tMs: number): { x: number; y: number; active: boolean } {
  const moveEvents = events.filter(ev => ev.kind === 'move' || ev.kind === 'pin');
  if (!moveEvents.length) return { x: 0.5, y: 0.5, active: false };
  if (tMs <= moveEvents[0].t) return { x: moveEvents[0].x, y: moveEvents[0].y, active: tMs >= moveEvents[0].t - 250 };
  for (let i = 1; i < moveEvents.length; i++) {
    if (moveEvents[i].t >= tMs) {
      const prev = moveEvents[i - 1];
      const next = moveEvents[i];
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
  const last = moveEvents[moveEvents.length - 1];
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
  localVideoUrl,
  localDoctorPhotoUrl,
}: WalkthroughPlayerProps) {
  const hi = language === 'hi';
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const lastVideoSeekRef = useRef(0);
  const [playing, setPlaying] = useState(false);
  const [currentMs, setCurrentMs] = useState(0);
  const [durationMs, setDurationMs] = useState(walkthrough.duration_ms || 0);
  const [speed, setSpeed] = useState(1);
  const [muted, setMuted] = useState(false);
  const [cornerLeft, setCornerLeft] = useState(false);
  const [pipExpanded, setPipExpanded] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);
  const [showTooltipKey, setShowTooltipKey] = useState<string | null>(null);

  const imgSrc = useMaybeAuthMedia(retinaPhotoUrl, authenticated);
  const audioSrc = useMaybeAuthMedia(localAudioUrl ?? walkthrough.audio_url, authenticated && !localAudioUrl);
  const remoteVideoUrl = !localVideoUrl && walkthrough.has_video ? walkthrough.video_url : null;
  const videoSrc = useMaybeAuthMedia(localVideoUrl ?? remoteVideoUrl, authenticated && !localVideoUrl);
  const photoSrc = useMaybeAuthMedia(localDoctorPhotoUrl ?? walkthrough.doctor_photo_url, authenticated && !localDoctorPhotoUrl);
  const showVideo = Boolean(videoSrc) && !videoFailed;
  const isCameraVideo = walkthrough.lipsync_provider === 'camera';
  const isLocal = walkthrough.lipsync_provider === 'local';
  const useVideoClock = showVideo && isCameraVideo;

  const marks = useMemo(
    () => walkthrough.events.filter(ev => ev.kind === 'pin' || ev.kind === 'circle'),
    [walkthrough.events],
  );
  const pins = useMemo(() => marks.filter(ev => ev.kind === 'pin'), [marks]);
  const circles = useMemo(() => marks.filter(ev => ev.kind === 'circle'), [marks]);
  const pointer = useMemo(
    () => interpolatePointer(walkthrough.events, currentMs),
    [walkthrough.events, currentMs],
  );
  const trailPath = useMemo(() => {
    const recent = walkthrough.events
      .filter(ev => ev.kind === 'move' && ev.t <= currentMs && currentMs - ev.t <= 1200)
      .slice(-26);
    if (recent.length < 2) return '';
    return recent.map((pt, i) => `${i === 0 ? 'M' : 'L'} ${pt.x * 100} ${pt.y * 100}`).join(' ');
  }, [walkthrough.events, currentMs]);

  useEffect(() => {
    setPlaying(false);
    setCurrentMs(0);
    setVideoFailed(false);
    setDurationMs(walkthrough.duration_ms || 0);
  }, [walkthrough.id, walkthrough.duration_ms]);

  useEffect(() => { setVideoFailed(false); }, [videoSrc]);

  // Drive timeline from the single camera video clock (zero A/V drift!) when
  // playing Audio + Camera; otherwise drive from audio and gently sync avatar.
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const tick = () => {
      if (useVideoClock) {
        const vid = videoRef.current;
        if (vid) {
          setCurrentMs(vid.currentTime * 1000);
        }
      } else {
        const el = audioRef.current;
        if (el) {
          const ms = el.currentTime * 1000;
          setCurrentMs(ms);
          const vid = videoRef.current;
          if (vid && showVideo && vid.readyState >= 2) {
            const vDur = Number.isFinite(vid.duration) && vid.duration > 0 ? vid.duration : null;
            const pastVideoEnd = vDur != null && el.currentTime >= vDur - 0.08;
            const targetTime = vDur != null ? Math.min(el.currentTime, vDur) : el.currentTime;
            const now = performance.now();
            if (
              !pastVideoEnd
              && !vid.seeking
              && Math.abs(vid.currentTime - targetTime) > 0.5
              && now - lastVideoSeekRef.current > 900
            ) {
              lastVideoSeekRef.current = now;
              vid.currentTime = targetTime;
            }
            if (vid.playbackRate !== el.playbackRate) {
              vid.playbackRate = el.playbackRate;
            }
            if (pastVideoEnd) {
              if (!vid.paused) vid.pause();
            } else if (!el.paused && !el.ended && vid.paused && !vid.ended) {
              void vid.play().catch(() => { if (vid.error) setVideoFailed(true); });
            }
          }
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, showVideo, useVideoClock]);

  const activeMarkIdx = useMemo(() => {
    let idx = -1;
    marks.forEach((p, i) => { if (currentMs >= p.t - 300) idx = i; });
    return idx;
  }, [marks, currentMs]);

  const togglePlay = async () => {
    if (useVideoClock) {
      const vid = videoRef.current;
      if (!vid) return;
      if (playing) {
        vid.pause();
        setPlaying(false);
        return;
      }
      try {
        if (vid.ended) vid.currentTime = 0;
        vid.playbackRate = speed;
        vid.muted = muted;
        await vid.play();
        setPlaying(true);
      } catch {
        setPlaying(false);
      }
      return;
    }
    const el = audioRef.current;
    if (!el || !audioSrc) return;
    if (playing) {
      el.pause();
      videoRef.current?.pause();
      setPlaying(false);
      return;
    }
    try {
      if (el.ended) el.currentTime = 0;
      el.playbackRate = speed;
      await el.play();
      if (videoRef.current && showVideo) {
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
    const sec = clamped / 1000;
    setCurrentMs(clamped);
    if (!useVideoClock && audioRef.current) audioRef.current.currentTime = sec;
    if (videoRef.current && showVideo) {
      const vid = videoRef.current;
      const vDur = Number.isFinite(vid.duration) && vid.duration > 0 ? vid.duration : null;
      lastVideoSeekRef.current = performance.now();
      vid.currentTime = vDur != null ? Math.min(sec, vDur) : sec;
    }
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
        {showVideo ? (
          <span className="wt-status-pill is-ready">
            {isLocal ? (hi ? 'एनिमेटेड फ़ोटो' : 'Animated photo') : isCameraVideo
              ? (hi ? 'डॉक्टर वीडियो' : 'Recorded video')
              : (hi ? 'लिप-सिंक वीडियो' : 'Lip-sync video ready')}
          </span>
        ) : walkthrough.video_status === 'processing' ? (
          <span className="wt-status-pill is-processing">{hi ? 'वीडियो तैयार हो रहा है' : 'Video rendering'}</span>
        ) : (
          <span className="wt-status-pill">{videoFailed ? (hi ? 'वीडियो उपलब्ध नहीं है' : 'Video unavailable')
            : photoSrc ? (hi ? 'ऑडियो + स्थिर फ़ोटो' : 'Audio + still photo') : (hi ? 'ऑडियो' : 'Audio only')}</span>
        )}
      </div>

      {/* Main retinal stage with synced trail, pointer, circles, pins, and corner doctor bubble */}
      <div className="wt-stage-wrap">
        {imgSrc ? (
          <img src={imgSrc} alt={hi ? 'रेटिना छवि' : 'Retinal photograph'} className="wt-stage-img" />
        ) : (
          <div className="wt-stage-placeholder">{hi ? 'रेटिना छवि लोड हो रही है…' : 'Loading retinal photograph…'}</div>
        )}

        {/* Fading motion trail behind pointer */}
        {trailPath && (
          <svg className="wt-trail-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <path d={trailPath} fill="none" stroke="rgba(255,255,255,0.68)" strokeWidth="0.85" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}

        {/* Highlighted retinal circles */}
        {circles.map((c, idx) => {
          const isActive = Math.abs(currentMs - c.t) <= 3500 && currentMs >= c.t - 300;
          const key = `c-${idx}`;
          const rPct = (c.r ?? 0.08) * 100;
          return (
            <button
              key={`circle-${c.t}-${idx}`}
              type="button"
              className={`wt-circle-mark${isActive ? ' is-active' : ''}`}
              style={{
                left: `${c.x * 100}%`,
                top: `${c.y * 100}%`,
                width: `${rPct * 2}%`,
                aspectRatio: '1',
              }}
              aria-label={`Jump to area ${idx + 1}${c.label ? `: ${c.label}` : ''}`}
              onClick={() => seekTo(c.t)}
              onMouseEnter={() => setShowTooltipKey(key)}
              onMouseLeave={() => setShowTooltipKey(null)}
              onFocus={() => setShowTooltipKey(key)}
              onBlur={() => setShowTooltipKey(null)}
            >
              {(showTooltipKey === key || isActive) && c.label && (
                <span className="wt-pin-tooltip">{c.label}</span>
              )}
            </button>
          );
        })}

        {pins.map((pin, idx) => {
          const key = `p-${idx}`;
          const isActive = marks[activeMarkIdx] === pin;
          return (
            <button
              key={`${pin.t}-${idx}`}
              type="button"
              className={`wt-pin${isActive ? ' is-active' : ''}`}
              style={{ left: `${pin.x * 100}%`, top: `${pin.y * 100}%` }}
              aria-label={`Jump to marker ${idx + 1}${pin.label ? `: ${pin.label}` : ''}`}
              onClick={() => seekTo(pin.t)}
              onMouseEnter={() => setShowTooltipKey(key)}
              onMouseLeave={() => setShowTooltipKey(null)}
              onFocus={() => setShowTooltipKey(key)}
              onBlur={() => setShowTooltipKey(null)}
            >
              {idx + 1}
              {(showTooltipKey === key || isActive) && pin.label && (
                <span className="wt-pin-tooltip">{pin.label}</span>
              )}
            </button>
          );
        })}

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
        <div
          className={`wt-corner-pip${cornerLeft ? ' is-left' : ''}${pipExpanded ? ' is-expanded' : ''}${playing ? ' is-speaking' : ''}`}
        >
          <div className="wt-pip-media">
            {showVideo ? (
              <video
                key={videoSrc}
                ref={videoRef}
                src={videoSrc}
                muted={useVideoClock ? muted : true}
                playsInline
                preload="auto"
                onLoadedMetadata={e => {
                  if (useVideoClock) {
                    const d = e.currentTarget.duration;
                    if (Number.isFinite(d) && d > 0) setDurationMs(Math.round(d * 1000));
                    e.currentTarget.playbackRate = speed;
                  } else {
                    const audio = audioRef.current;
                    if (audio) {
                      e.currentTarget.currentTime = audio.currentTime;
                      e.currentTarget.playbackRate = audio.playbackRate;
                    }
                  }
                }}
                onPause={() => { if (useVideoClock) setPlaying(false); }}
                onPlaying={() => { if (useVideoClock) setPlaying(true); }}
                onEnded={() => { if (useVideoClock) setPlaying(false); }}
                style={isCameraVideo ? { transform: 'scaleX(-1)' } : undefined}
                onError={() => setVideoFailed(true)}
              />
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
            <button
              type="button"
              className="wt-pip-size"
              title={pipExpanded ? 'Shrink doctor view' : 'Enlarge doctor view'}
              aria-label={pipExpanded ? 'Shrink doctor view' : 'Enlarge doctor view'}
              onClick={() => setPipExpanded(v => !v)}
            >
              {pipExpanded ? '−' : '+'}
            </button>
            {showVideo && (
              <span className="wt-pip-badge">
                {isCameraVideo ? (hi ? 'वीडियो' : 'Camera') : (hi ? 'एनिमेशन' : 'Animated')}
              </span>
            )}
          </div>
          <div className="wt-pip-caption">{walkthrough.doctor_name || (hi ? 'डॉक्टर' : 'Specialist')}</div>
        </div>
      </div>

      {/* Hidden audio driver (only for Audio + Photo or legacy silent avatar videos) */}
      {audioSrc && !useVideoClock && (
        <audio
          ref={audioRef}
          src={audioSrc}
          muted={muted}
          preload="auto"
          onPause={() => { setPlaying(false); videoRef.current?.pause(); }}
          onPlaying={() => setPlaying(true)}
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
          disabled={!useVideoClock && !audioSrc}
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
            if (useVideoClock && videoRef.current) videoRef.current.muted = next;
            if (audioRef.current) audioRef.current.muted = next;
          }}
        >
          {muted ? (hi ? 'म्यूट' : 'Muted') : (hi ? 'आवाज़' : 'Sound')}
        </button>
      </div>

      {/* Jump to numbered retinal spots and circled areas */}
      {marks.length > 0 && (
        <div className="wt-pin-row" aria-label={hi ? 'चिह्नित बिंदु' : 'Marked spots'}>
          {marks.map((mark, idx) => (
            <button
              key={`chip-${mark.kind}-${mark.t}-${idx}`}
              type="button"
              className={`wt-pin-chip${activeMarkIdx === idx ? ' is-active' : ''}`}
              onClick={() => seekTo(mark.t)}
            >
              <b className={mark.kind === 'circle' ? 'is-circle' : undefined}>
                {mark.kind === 'circle' ? '○' : pins.indexOf(mark) + 1}
              </b>
              <span>{mark.label || (hi ? `बिंदु ${idx + 1}` : mark.kind === 'circle' ? 'Area' : `Spot ${idx + 1}`)} · {formatMs(mark.t)}</span>
            </button>
          ))}
        </div>
      )}

      {walkthrough.summary_note && (
        <p className="wt-summary-note">{walkthrough.summary_note}</p>
      )}

      <p className="wt-disclosure">
        {showVideo && isLocal
          ? (hi ? 'डॉक्टर की आवाज़ के अनुसार फ़ोटो के होंठ हिलते हैं। यह अनुमानित एनिमेशन है।'
            : 'The photo moves with the doctor’s recorded voice. Mouth movements are approximate.')
          : showVideo && isCameraVideo
          ? (hi
            ? `डॉक्टर ${walkthrough.doctor_name} का वास्तविक रिकॉर्ड किया गया वीडियो, आवाज़ और हाथ से चिह्नित रेटिना बिंदु। यह अंतिम निदान नहीं है।`
            : `Recorded directly by ${walkthrough.doctor_name} with live camera, voice, and manually marked retinal spots. Screening explanation only — not a substitute for in-person care.`)
          : showVideo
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
