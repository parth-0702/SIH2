import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  api,
  apiMediaUrl,
  fetchAuthenticatedImageBlob,
  type Case,
  type DoctorPhotoMeta,
  type Eye,
  type WalkthroughEvent,
  type WalkthroughRecord,
} from '../api';
import { WalkthroughPlayer } from './WalkthroughPlayer';
import './walkthrough.css';

interface WalkthroughRecorderProps {
  caseRecord: Case;
  initialEye?: Eye;
  onClose: () => void;
  onSaved?: (walkthrough: WalkthroughRecord) => void;
}

const MAX_RECORDING_MS = 180_000;
const POINTER_SAMPLE_MS = 70;

function formatMs(ms: number): string {
  const sec = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
}

function chooseMimeType(): string {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
  ];
  return candidates.find(type => MediaRecorder.isTypeSupported(type)) ?? '';
}

function fileExtForMime(mime: string): string {
  if (mime.includes('mp4')) return 'm4a';
  if (mime.includes('ogg')) return 'ogg';
  if (mime.includes('wav')) return 'wav';
  return 'webm';
}

export function WalkthroughRecorder({
  caseRecord,
  initialEye,
  onClose,
  onSaved,
}: WalkthroughRecorderProps) {
  const availableEyes = useMemo<Eye[]>(() => {
    const eyes: Eye[] = [];
    if (caseRecord.eyes?.right) eyes.push('right');
    if (caseRecord.eyes?.left) eyes.push('left');
    return eyes;
  }, [caseRecord.eyes]);

  const [eye, setEye] = useState<'right' | 'left' | 'primary'>(
    initialEye && availableEyes.includes(initialEye)
      ? initialEye
      : availableEyes[0] ?? 'primary',
  );
  const [loading, setLoading] = useState(true);
  const [existing, setExisting] = useState<WalkthroughRecord | null>(null);
  const [photoMeta, setPhotoMeta] = useState<DoctorPhotoMeta | null>(null);
  const [lipsyncConfigured, setLipsyncConfigured] = useState(false);

  const [mode, setMode] = useState<'record' | 'preview' | 'saved'>('record');
  const [recording, setRecording] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [level, setLevel] = useState(0);
  const [events, setEvents] = useState<WalkthroughEvent[]>([]);
  const [livePointer, setLivePointer] = useState<{ x: number; y: number } | null>(null);
  const [pinLabel, setPinLabel] = useState('');
  const [summaryNote, setSummaryNote] = useState('');
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [localAudioUrl, setLocalAudioUrl] = useState('');
  const [retinaBlobUrl, setRetinaBlobUrl] = useState('');
  const [doctorPhotoBlobUrl, setDoctorPhotoBlobUrl] = useState('');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reportPath, setReportPath] = useState('');

  const stageRef = useRef<HTMLDivElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const recStartRef = useRef<number>(0);
  const lastSampleRef = useRef<number>(0);
  const timerRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const meterRafRef = useRef<number>(0);
  const localAudioUrlRef = useRef('');

  const retinaApiUrl = useMemo(() => {
    const base = api.doc.imageUrl(caseRecord.id, 'photo');
    return eye !== 'primary' ? `${base}&eye=${eye}` : base;
  }, [caseRecord.id, eye]);

  const stopTracksAndMeter = useCallback(() => {
    if (timerRef.current != null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (meterRafRef.current) {
      cancelAnimationFrame(meterRafRef.current);
      meterRafRef.current = 0;
    }
    streamRef.current?.getTracks().forEach(track => track.stop());
    streamRef.current = null;
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    setLevel(0);
  }, []);

  useEffect(() => {
    return () => {
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        try { mediaRecorderRef.current.stop(); } catch { /* ignore */ }
      }
      stopTracksAndMeter();
      if (localAudioUrlRef.current) URL.revokeObjectURL(localAudioUrlRef.current);
    };
  }, [stopTracksAndMeter]);

  // Load existing walkthrough + doctor photo status
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      api.doc.walkthrough(caseRecord.id),
      api.doc.photoMeta(),
    ])
      .then(([wtRes, meta]) => {
        if (!active) return;
        setLipsyncConfigured(wtRes.lipsync_configured);
        setPhotoMeta(meta);
        if (wtRes.walkthrough) {
          setExisting(wtRes.walkthrough);
          setEye(wtRes.walkthrough.eye);
          setSummaryNote(wtRes.walkthrough.summary_note || '');
          setMode('saved');
        } else {
          setMode('record');
        }
      })
      .catch(err => {
        if (active) setError(err instanceof Error ? err.message : 'Could not load walkthrough state.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [caseRecord.id]);

  // Load patient report link when case has been reviewed
  useEffect(() => {
    if (caseRecord.status === 'Pending') { setReportPath(''); return; }
    let active = true;
    api.doc.reportLink(caseRecord.id)
      .then(res => { if (active) setReportPath(res.path); })
      .catch(() => { if (active) setReportPath(''); });
    return () => { active = false; };
  }, [caseRecord.id, caseRecord.status]);

  // Fetch authenticated retinal photograph for recording stage
  useEffect(() => {
    const ctrl = new AbortController();
    let blobUrl = '';
    setRetinaBlobUrl('');
    fetchAuthenticatedImageBlob(retinaApiUrl, ctrl.signal)
      .then(url => { blobUrl = url; setRetinaBlobUrl(url); })
      .catch(() => { if (!ctrl.signal.aborted) setRetinaBlobUrl(''); });
    return () => {
      ctrl.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [retinaApiUrl]);

  // Fetch authenticated doctor photo for preview corner bubble
  useEffect(() => {
    if (!photoMeta?.has_photo) { setDoctorPhotoBlobUrl(''); return; }
    const ctrl = new AbortController();
    let blobUrl = '';
    fetchAuthenticatedImageBlob(api.doc.photoUrl(), ctrl.signal)
      .then(url => { blobUrl = url; setDoctorPhotoBlobUrl(url); })
      .catch(() => { if (!ctrl.signal.aborted) setDoctorPhotoBlobUrl(''); });
    return () => {
      ctrl.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [photoMeta?.has_photo]);

  // Poll backend while D-ID lip-sync video is rendering
  useEffect(() => {
    if (!existing || existing.video_status !== 'processing') return;
    const id = window.setInterval(() => {
      api.doc.walkthrough(caseRecord.id)
        .then(res => {
          if (res.walkthrough) {
            setExisting(res.walkthrough);
            onSaved?.(res.walkthrough);
          }
        })
        .catch(() => {});
    }, 4000);
    return () => window.clearInterval(id);
  }, [existing, caseRecord.id, onSaved]);

  const stopRecording = useCallback(() => {
    const rec = mediaRecorderRef.current;
    if (rec && rec.state !== 'inactive') {
      rec.stop();
    }
    setRecording(false);
    stopTracksAndMeter();
  }, [stopTracksAndMeter]);

  const startRecording = async () => {
    setError('');
    setNotice('');
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError('Audio recording is not supported in this browser. Try Chrome, Edge, or Safari.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      // Subtle input level meter using Web Audio API
      try {
        const ctx = new AudioContext();
        audioCtxRef.current = ctx;
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        source.connect(analyser);
        const bins = new Uint8Array(analyser.frequencyBinCount);
        const updateMeter = () => {
          analyser.getByteFrequencyData(bins);
          let sum = 0;
          for (let i = 0; i < bins.length; i++) sum += bins[i];
          setLevel(Math.min(100, Math.round((sum / bins.length / 128) * 100)));
          meterRafRef.current = requestAnimationFrame(updateMeter);
        };
        meterRafRef.current = requestAnimationFrame(updateMeter);
      } catch {
        // Level meter is decorative; continue recording even if AudioContext fails
      }

      const mimeType = chooseMimeType();
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      chunksRef.current = [];
      setEvents([]);
      setLivePointer(null);
      setElapsedMs(0);
      setAudioBlob(null);
      if (localAudioUrlRef.current) {
        URL.revokeObjectURL(localAudioUrlRef.current);
        localAudioUrlRef.current = '';
        setLocalAudioUrl('');
      }

      recStartRef.current = performance.now();
      lastSampleRef.current = 0;

      recorder.ondataavailable = ev => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        const finalDuration = Math.min(MAX_RECORDING_MS, Math.round(performance.now() - recStartRef.current));
        setElapsedMs(finalDuration);
        const resolvedMime = recorder.mimeType || mimeType || 'audio/webm';
        const blob = new Blob(chunksRef.current, { type: resolvedMime });
        if (blob.size > 0) {
          const url = URL.createObjectURL(blob);
          localAudioUrlRef.current = url;
          setAudioBlob(blob);
          setLocalAudioUrl(url);
          setMode('preview');
        }
      };

      recorder.start(250);
      setRecording(true);
      timerRef.current = window.setInterval(() => {
        const ms = Math.round(performance.now() - recStartRef.current);
        setElapsedMs(ms);
        if (ms >= MAX_RECORDING_MS) {
          stopRecording();
          setNotice('Reached the 3-minute recording limit.');
        }
      }, 200);
    } catch {
      stopTracksAndMeter();
      setError('Microphone permission is required to record a walkthrough.');
    }
  };

  const getNormalizedCoords = (clientX: number, clientY: number) => {
    const el = stageRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return {
      x: Math.max(0, Math.min(1, (clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (clientY - rect.top) / rect.height)),
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const coords = getNormalizedCoords(e.clientX, e.clientY);
    if (!coords) return;
    setLivePointer(coords);
    if (!recording) return;
    const now = performance.now();
    if (now - lastSampleRef.current < POINTER_SAMPLE_MS) return;
    lastSampleRef.current = now;
    const t = Math.max(0, Math.round(now - recStartRef.current));
    setEvents(prev => (prev.length >= 1150 ? prev : [...prev, { t, x: coords.x, y: coords.y, kind: 'move' }]));
  };

  const handleStageClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!recording) return;
    const coords = getNormalizedCoords(e.clientX, e.clientY);
    if (!coords) return;
    const t = Math.max(0, Math.round(performance.now() - recStartRef.current));
    const trimmed = pinLabel.trim();
    setEvents(prev => {
      if (prev.length >= 1190) return prev;
      const pinCount = prev.filter(ev => ev.kind === 'pin').length + 1;
      return [...prev, { t, x: coords.x, y: coords.y, kind: 'pin', label: trimmed || `Spot ${pinCount}` }];
    });
    setPinLabel('');
  };

  const pins = useMemo(() => events.filter(ev => ev.kind === 'pin'), [events]);

  const removeLastPin = () => {
    setEvents(prev => {
      for (let i = prev.length - 1; i >= 0; i--) {
        if (prev[i].kind === 'pin') {
          const copy = prev.slice();
          copy.splice(i, 1);
          return copy;
        }
      }
      return prev;
    });
  };

  const saveWalkthrough = async () => {
    if (!audioBlob) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const form = new FormData();
      const mime = audioBlob.type || 'audio/webm';
      form.append('audio', audioBlob, `walkthrough.${fileExtForMime(mime)}`);
      form.append(
        'timeline',
        JSON.stringify({
          eye,
          duration_ms: elapsedMs,
          events,
          summary_note: summaryNote.trim(),
        }),
      );
      form.append('published', 'true');
      const saved = await api.doc.saveWalkthrough(caseRecord.id, form);
      setExisting(saved);
      setMode('saved');
      setNotice(
        saved.video_status === 'processing'
          ? 'Walkthrough published. Audio and pointers are live now; D-ID lip-sync video is rendering in the background.'
          : 'Walkthrough published. Patients can play your voice explanation and guided spots right away.',
      );
      onSaved?.(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save walkthrough.');
    } finally {
      setBusy(false);
    }
  };

  const retryLipsync = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await api.doc.retryWalkthroughLipsync(caseRecord.id);
      setExisting(updated);
      setNotice('Lip-sync rendering restarted in the background.');
      onSaved?.(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not retry lip-sync rendering.');
    } finally {
      setBusy(false);
    }
  };

  const deleteExisting = async () => {
    if (!window.confirm('Delete this recorded walkthrough from the patient report?')) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api.doc.deleteWalkthrough(caseRecord.id);
      setExisting(null);
      setMode('record');
      setEvents([]);
      setAudioBlob(null);
      if (localAudioUrlRef.current) {
        URL.revokeObjectURL(localAudioUrlRef.current);
        localAudioUrlRef.current = '';
        setLocalAudioUrl('');
      }
      setNotice('Walkthrough removed.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete walkthrough.');
    } finally {
      setBusy(false);
    }
  };

  const previewRecord = useMemo<WalkthroughRecord>(() => ({
    id: 'preview',
    case_id: caseRecord.id,
    eye,
    duration_ms: elapsedMs,
    events,
    summary_note: summaryNote.trim(),
    doctor_id: caseRecord.assigned_doctor_id,
    doctor_name: caseRecord.doctor_name || 'Specialist',
    doctor_place: caseRecord.doctor_place || '',
    has_doctor_photo: Boolean(photoMeta?.has_photo),
    doctor_photo_url: photoMeta?.photo_url ?? null,
    has_audio: Boolean(localAudioUrl),
    audio_url: null,
    has_video: false,
    video_url: null,
    video_status: 'fallback',
    video_error: null,
    lipsync_provider: null,
    lipsync_configured: lipsyncConfigured,
    published: false,
  }), [caseRecord, eye, elapsedMs, events, summaryNote, photoMeta, localAudioUrl, lipsyncConfigured]);

  const lipsyncReadyToTrigger = lipsyncConfigured && Boolean(photoMeta?.has_photo) && Boolean(photoMeta?.lipsync_consent);

  return (
    <div
      className="modal-overlay wt-overlay"
      onClick={e => { if (e.target === e.currentTarget && !recording && !busy) onClose(); }}
    >
      <div className="wt-dialog" role="dialog" aria-modal="true" aria-label="Doctor retinal walkthrough">
        <div className="wt-header">
          <div>
            <span className="wt-eyebrow">ASYNC PATIENT EXPLANATION</span>
            <h2>Retinal walkthrough — {caseRecord.patient_name}</h2>
            <p>
              Record your voice while pointing at spots on the retinal photo. Patients watch anytime with no live appointment needed.
            </p>
          </div>
          <button
            type="button"
            className="modal-close"
            disabled={recording || busy}
            onClick={onClose}
            aria-label="Close walkthrough dialog"
          >
            ✕
          </button>
        </div>

        {/* Lip-sync readiness notice */}
        {!loading && (
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
            <span className={`wt-status-pill${lipsyncReadyToTrigger ? ' is-ready' : ''}`}>
              {lipsyncReadyToTrigger
                ? 'D-ID lip-sync ready (photo + consent + API key)'
                : !photoMeta?.has_photo
                  ? 'Audio + pointer mode (add profile photo in My profile for corner lip-sync)'
                  : !photoMeta?.lipsync_consent
                    ? 'Audio + photo mode (enable animation consent in My profile for lip-sync)'
                    : 'Audio + photo mode (D_ID_API_KEY pending on server)'}
            </span>
            {availableEyes.length > 1 && mode === 'record' && !recording && (
              <div className="wt-toolbar-group" role="group" aria-label="Select eye">
                {availableEyes.map(side => (
                  <button
                    key={side}
                    type="button"
                    className={eye === side ? 'button primary' : 'button'}
                    onClick={() => setEye(side)}
                  >
                    {side === 'right' ? 'Right eye' : 'Left eye'}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {error && <p className="dash-error" role="alert" style={{ margin: 0 }}>{error}</p>}
        {notice && (
          <p className="wt-summary-note" role="status" style={{ borderLeftColor: '#216143', background: '#eef6f1' }}>
            {notice}
          </p>
        )}

        {loading ? (
          <p style={{ margin: '18px 0', color: '#607582', fontSize: 13 }}>Loading walkthrough…</p>
        ) : mode === 'saved' && existing ? (
          <div style={{ display: 'grid', gap: 14 }}>
            <WalkthroughPlayer
              walkthrough={{
                ...existing,
                audio_url: apiMediaUrl(existing.audio_url),
                video_url: apiMediaUrl(existing.video_url),
                doctor_photo_url: apiMediaUrl(existing.doctor_photo_url),
              }}
              retinaPhotoUrl={
                existing.eye !== 'primary'
                  ? `${api.doc.imageUrl(caseRecord.id, 'photo')}&eye=${existing.eye}`
                  : api.doc.imageUrl(caseRecord.id, 'photo')
              }
              authenticated
              title="Published patient walkthrough"
            />
            {existing.video_status === 'processing' && (
              <p className="wt-disclosure">D-ID is generating the corner lip-sync clip. Audio and guided spots are already playable for the patient.</p>
            )}
            {existing.video_error && (
              <p className="dash-error" role="alert" style={{ margin: 0 }}>{existing.video_error}</p>
            )}
            <div className="wt-toolbar">
              <div className="wt-toolbar-group">
                <button
                  type="button"
                  className="button primary"
                  disabled={busy}
                  onClick={() => {
                    setEvents([]);
                    setAudioBlob(null);
                    setElapsedMs(0);
                    setNotice('');
                    setMode('record');
                  }}
                >
                  Re-record walkthrough
                </button>
                {lipsyncReadyToTrigger && (existing.video_status === 'failed' || existing.video_status === 'fallback') && (
                  <button type="button" className="button" disabled={busy} onClick={() => void retryLipsync()}>
                    {busy ? 'Starting…' : 'Generate lip-sync video'}
                  </button>
                )}
                {reportPath && (
                  <>
                    <a
                      className="button"
                      href={reportPath}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Open patient report ↗
                    </a>
                    <button
                      type="button"
                      className="button"
                      onClick={() => {
                        const url = `${window.location.origin}${reportPath}`;
                        void navigator.clipboard?.writeText(url)
                          .then(() => setNotice('Patient report link copied. Share it with the patient to view the walkthrough.'))
                          .catch(() => setNotice(`Patient report link: ${url}`));
                      }}
                    >
                      Copy report link
                    </button>
                  </>
                )}
              </div>
              <button type="button" className="button" disabled={busy} onClick={() => void deleteExisting()}>
                Delete walkthrough
              </button>
            </div>
            {caseRecord.status === 'Pending' && (
              <p className="wt-disclosure">
                Complete your doctor review to make this walkthrough visible in the patient&apos;s eye health report and app.
              </p>
            )}
          </div>
        ) : mode === 'preview' && localAudioUrl ? (
          <div style={{ display: 'grid', gap: 14 }}>
            <WalkthroughPlayer
              walkthrough={previewRecord}
              retinaPhotoUrl={retinaApiUrl}
              authenticated
              localAudioUrl={localAudioUrl}
              localDoctorPhotoUrl={doctorPhotoBlobUrl || undefined}
              title="Preview before publishing"
            />
            <label className="dash-label">
              Short written summary (shown under player)
              <textarea
                rows={2}
                maxLength={400}
                value={summaryNote}
                onChange={e => setSummaryNote(e.target.value)}
                placeholder="e.g. Small spots noted near the upper vessel. Please schedule a follow-up in 4 weeks."
              />
            </label>
            <div className="wt-toolbar">
              <div className="wt-toolbar-group">
                <button type="button" className="button primary" disabled={busy} onClick={() => void saveWalkthrough()}>
                  {busy ? 'Publishing…' : 'Save & publish to report'}
                </button>
                <button
                  type="button"
                  className="button"
                  disabled={busy}
                  onClick={() => { setMode('record'); setEvents([]); setElapsedMs(0); }}
                >
                  Re-record
                </button>
              </div>
              {existing && (
                <button type="button" className="button" disabled={busy} onClick={() => setMode('saved')}>
                  Keep previous
                </button>
              )}
            </div>
          </div>
        ) : (
          <div style={{ display: 'grid', gap: 12 }}>
            <div
              ref={stageRef}
              className={`wt-stage-wrap${recording ? ' is-recording' : ''}`}
              onPointerMove={handlePointerMove}
              onPointerLeave={() => setLivePointer(null)}
              onClick={handleStageClick}
            >
              {retinaBlobUrl ? (
                <img src={retinaBlobUrl} alt="Retinal photograph" className="wt-stage-img" />
              ) : (
                <div className="wt-stage-placeholder">Loading retinal photograph…</div>
              )}

              {pins.map((pin, idx) => (
                <div
                  key={`${pin.t}-${idx}`}
                  className="wt-pin"
                  style={{ left: `${pin.x * 100}%`, top: `${pin.y * 100}%`, pointerEvents: 'none' }}
                >
                  {idx + 1}
                  {pin.label && <span className="wt-pin-tooltip">{pin.label}</span>}
                </div>
              ))}

              {recording && livePointer && (
                <div
                  className="wt-pointer"
                  style={{ left: `${livePointer.x * 100}%`, top: `${livePointer.y * 100}%` }}
                  aria-hidden="true"
                >
                  <div className="wt-pointer-ring is-pulsing" />
                </div>
              )}

              {/* Preview of corner doctor tile */}
              <div className={`wt-corner-pip${recording ? ' is-speaking' : ''}`}>
                <div className="wt-pip-media">
                  {doctorPhotoBlobUrl ? (
                    <img src={doctorPhotoBlobUrl} alt="Doctor profile preview" />
                  ) : (
                    <span>DR</span>
                  )}
                </div>
                <div className="wt-pip-caption">{caseRecord.doctor_name || 'You'}</div>
              </div>
            </div>

            <div className="wt-toolbar">
              <div className="wt-toolbar-group">
                {!recording ? (
                  <button type="button" className="button primary" onClick={() => void startRecording()}>
                    Start recording
                  </button>
                ) : (
                  <button type="button" className="button primary" style={{ background: '#a12a2a', borderColor: '#8d2424' }} onClick={stopRecording}>
                    Stop & preview
                  </button>
                )}
                {recording && <span className="wt-rec-dot" aria-label="Recording" />}
                <span className="wt-timer">{formatMs(elapsedMs)} / 3:00</span>
                <div className="wt-level-meter" title="Microphone level">
                  <i style={{ width: `${level}%` }} />
                </div>
              </div>

              <div className="wt-toolbar-group">
                <input
                  type="text"
                  maxLength={60}
                  value={pinLabel}
                  onChange={e => setPinLabel(e.target.value)}
                  placeholder="Next click label (optional)"
                  aria-label="Label for next clicked pin"
                  style={{ minHeight: 36, padding: '4px 10px', borderRadius: 8, border: '1px solid #cddede', fontSize: 12, width: 190 }}
                />
                {pins.length > 0 && (
                  <button type="button" className="button" onClick={removeLastPin}>
                    Undo pin ({pins.length})
                  </button>
                )}
              </div>
            </div>

            <p className="wt-disclosure">
              Move your mouse/finger over the retinal photograph while speaking to guide the patient. Click to drop a numbered marker on a specific area.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
