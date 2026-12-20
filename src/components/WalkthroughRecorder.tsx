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

type GestureTool = 'pointer' | 'pin' | 'circle';

const MAX_RECORDING_MS = 180_000;
const POINTER_SAMPLE_MS = 55;
const POINTER_MIN_DIST = 0.004;
const MAX_MOVE_EVENTS = 2150;
const MAX_TOTAL_EVENTS = 2390;

function formatMs(ms: number): string {
  const sec = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
}

function chooseAudioMimeType(): string {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
  ];
  return candidates.find(type => MediaRecorder.isTypeSupported(type)) ?? '';
}

function chooseVideoMimeType(): string {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = [
    'video/mp4;codecs=avc1.42E01E,mp4a.40.2',
    'video/mp4;codecs=avc1,mp4a.40.2',
    'video/mp4',
    'video/webm;codecs=vp8,opus',
    'video/webm;codecs=vp9,opus',
    'video/webm',
  ];
  return candidates.find(type => MediaRecorder.isTypeSupported(type)) ?? '';
}

function normalizeMime(raw: string, fallback: string): string {
  const clean = (raw || fallback).split(';', 1)[0].trim().toLowerCase();
  return clean || fallback;
}

/**
 * Decode recorded audio, downmix all channels to mono, apply an 80 Hz rumble
 * high-pass filter + gentle speech compressor + safe peak normalization, and
 * encode a seekable 16 kHz 16-bit PCM WAV so playback seeking and gesture
 * timing align to the exact audio duration.
 */
async function enhanceAndEncodeWav(recording: Blob): Promise<{ blob: Blob; durationMs: number }> {
  const targetRate = 16000;
  const arrayBuffer = await recording.arrayBuffer();
  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const decodeCtx = new AudioCtx();
  let decoded: AudioBuffer;
  try {
    decoded = await decodeCtx.decodeAudioData(arrayBuffer);
  } finally {
    void decodeCtx.close().catch(() => {});
  }

  const frameCount = Math.max(1, Math.ceil(decoded.duration * targetRate));
  const offline = new OfflineAudioContext(1, frameCount, targetRate);

  // Downmix all input channels cleanly to mono before filtering.
  const monoBuffer = offline.createBuffer(1, decoded.length, decoded.sampleRate);
  const out = monoBuffer.getChannelData(0);
  const chCount = decoded.numberOfChannels;
  for (let ch = 0; ch < chCount; ch++) {
    const data = decoded.getChannelData(ch);
    for (let i = 0; i < decoded.length; i++) {
      out[i] += data[i] / chCount;
    }
  }

  const src = offline.createBufferSource();
  src.buffer = monoBuffer;

  const hp = offline.createBiquadFilter();
  hp.type = 'highpass';
  hp.frequency.value = 80;
  hp.Q.value = 0.707;

  const comp = offline.createDynamicsCompressor();
  comp.threshold.value = -24;
  comp.knee.value = 18;
  comp.ratio.value = 3.5;
  comp.attack.value = 0.005;
  comp.release.value = 0.12;

  src.connect(hp);
  hp.connect(comp);
  comp.connect(offline.destination);
  src.start(0);

  const rendered = await offline.startRendering();
  const samples = rendered.getChannelData(0);

  // Measure peak for safe normalization (-1 dBFS target, max +15 dB boost).
  let peak = 0;
  for (let i = 0; i < samples.length; i++) {
    const a = Math.abs(samples[i]);
    if (a > peak) peak = a;
  }
  const gain = peak > 0.01 ? Math.min(6, 0.89 / peak) : 1;

  const bytes = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(bytes);
  const header = new Uint8Array(bytes);
  const encoder = new TextEncoder();
  header.set(encoder.encode('RIFF'), 0);
  view.setUint32(4, bytes.byteLength - 8, true);
  header.set(encoder.encode('WAVEfmt '), 8);
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  header.set(encoder.encode('data'), 36);
  view.setUint32(40, samples.length * 2, true);

  for (let i = 0; i < samples.length; i++) {
    let v = samples[i] * gain;
    if (Math.abs(v) > 0.95) {
      v = Math.sign(v) * (0.95 + 0.05 * Math.tanh((Math.abs(v) - 0.95) / 0.05));
    }
    view.setInt16(44 + 2 * i, Math.max(-1, Math.min(1, v)) * 32767, true);
  }

  return {
    blob: new Blob([bytes], { type: 'audio/wav' }),
    durationMs: Math.round((samples.length / targetRate) * 1000),
  };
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
  const [savedByEye, setSavedByEye] = useState<Partial<Record<'right' | 'left' | 'primary', WalkthroughRecord>>>({});
  const existing = savedByEye[eye] ?? null;
  const [photoMeta, setPhotoMeta] = useState<DoctorPhotoMeta | null>(null);

  const [mode, setMode] = useState<'record' | 'preview' | 'saved'>('record');
  const [captureMode, setCaptureMode] = useState<'camera' | 'photo'>('camera');
  const [cameraReady, setCameraReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [paused, setPaused] = useState(false);
  const [processingAudio, setProcessingAudio] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [level, setLevel] = useState(0);
  const [clipping, setClipping] = useState(false);
  const [quietWarning, setQuietWarning] = useState(false);

  const [tool, setTool] = useState<GestureTool>('pointer');
  const [events, setEvents] = useState<WalkthroughEvent[]>([]);
  const [livePointer, setLivePointer] = useState<{ x: number; y: number } | null>(null);
  const [draftCircle, setDraftCircle] = useState<{ x: number; y: number; r: number } | null>(null);
  const [pinLabel, setPinLabel] = useState('');
  const [summaryNote, setSummaryNote] = useState('');

  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [videoBlob, setVideoBlob] = useState<Blob | null>(null);
  const [localAudioUrl, setLocalAudioUrl] = useState('');
  const [localVideoUrl, setLocalVideoUrl] = useState('');
  const [retinaBlobUrl, setRetinaBlobUrl] = useState('');
  const [doctorPhotoBlobUrl, setDoctorPhotoBlobUrl] = useState('');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const stageRef = useRef<HTMLDivElement | null>(null);
  const liveVideoRef = useRef<HTMLVideoElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const recStartRef = useRef<number>(0);
  const pauseStartedRef = useRef<number | null>(null);
  const pausedTotalRef = useRef<number>(0);
  const lastSampleRef = useRef<number>(0);
  const lastSamplePosRef = useRef<{ x: number; y: number } | null>(null);
  const pointerDownPosRef = useRef<{ x: number; y: number; clientX: number; clientY: number } | null>(null);
  const draggedRef = useRef(false);
  const timerRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const meterRafRef = useRef<number>(0);
  const smoothLevelRef = useRef(0);
  const quietFramesRef = useRef(0);
  const clipUntilRef = useRef(0);
  const isPausedRef = useRef(false);
  const localAudioUrlRef = useRef('');
  const localVideoUrlRef = useRef('');
  const mountedRef = useRef(true);

  const retinaApiUrl = useMemo(() => {
    const base = api.doc.imageUrl(caseRecord.id, 'photo');
    return eye !== 'primary' ? `${base}&eye=${eye}` : base;
  }, [caseRecord.id, eye]);

  const currentRecordingMs = useCallback(() => {
    const now = performance.now();
    const activePause = pauseStartedRef.current != null ? now - pauseStartedRef.current : 0;
    return Math.max(0, Math.min(MAX_RECORDING_MS, Math.round(now - recStartRef.current - pausedTotalRef.current - activePause)));
  }, []);

  const revokeLocalMedia = useCallback(() => {
    if (localAudioUrlRef.current) {
      URL.revokeObjectURL(localAudioUrlRef.current);
      localAudioUrlRef.current = '';
      setLocalAudioUrl('');
    }
    if (localVideoUrlRef.current) {
      URL.revokeObjectURL(localVideoUrlRef.current);
      localVideoUrlRef.current = '';
      setLocalVideoUrl('');
    }
  }, []);

  const stopTracksAndMeter = useCallback(() => {
    if (timerRef.current != null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (meterRafRef.current) {
      cancelAnimationFrame(meterRafRef.current);
      meterRafRef.current = 0;
    }
    if (liveVideoRef.current) {
      liveVideoRef.current.srcObject = null;
    }
    streamRef.current?.getTracks().forEach(track => track.stop());
    streamRef.current = null;
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    smoothLevelRef.current = 0;
    quietFramesRef.current = 0;
    clipUntilRef.current = 0;
    setLevel(0);
    setClipping(false);
    setQuietWarning(false);
    setCameraReady(false);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        try { mediaRecorderRef.current.stop(); } catch { /* ignore */ }
      }
      stopTracksAndMeter();
      revokeLocalMedia();
    };
  }, [stopTracksAndMeter, revokeLocalMedia]);

  const startLivePreview = useCallback(async (withVideo = true): Promise<MediaStream | null> => {
    const existingStream = streamRef.current;
    const hasLiveVideo = Boolean(existingStream?.getVideoTracks().some(t => t.readyState === 'live'));
    const hasLiveAudio = Boolean(existingStream?.getAudioTracks().some(t => t.readyState === 'live'));
    if (existingStream && hasLiveAudio && hasLiveVideo === withVideo) {
      if (withVideo && liveVideoRef.current && liveVideoRef.current.srcObject !== existingStream) {
        liveVideoRef.current.srcObject = existingStream;
        void liveVideoRef.current.play().catch(() => {});
      }
      setCameraReady(withVideo);
      return existingStream;
    }
    if (existingStream) {
      stopTracksAndMeter();
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError('Recording is not supported in this browser. Try Chrome, Edge, or Safari.');
      return null;
    }
    try {
      const audioConstraints: MediaTrackConstraints = {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        channelCount: 1,
        sampleRate: { ideal: 48000 },
      };
      const stream = await navigator.mediaDevices.getUserMedia(
        withVideo
          ? {
              audio: audioConstraints,
              video: {
                facingMode: 'user',
                width: { ideal: 480 },
                height: { ideal: 480 },
                frameRate: { ideal: 24, max: 24 },
              },
            }
          : { audio: audioConstraints },
      );
      if (!mountedRef.current) {
        stream.getTracks().forEach(t => t.stop());
        return null;
      }
      if (withVideo) {
        for (const track of stream.getVideoTracks()) {
          if ('contentHint' in track) {
            try { track.contentHint = 'motion'; } catch { /* ignore */ }
          }
        }
      }
      streamRef.current = stream;
      setCameraReady(withVideo);
      setError('');
      if (withVideo && liveVideoRef.current) {
        liveVideoRef.current.srcObject = stream;
        void liveVideoRef.current.play().catch(() => {});
      }
      // RMS + peak time-domain voice meter with clipping and quiet-mic detection
      if (!audioCtxRef.current) {
        try {
          const ctx = new AudioContext();
          audioCtxRef.current = ctx;
          const source = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 512;
          source.connect(analyser);
          const samples = new Uint8Array(analyser.fftSize);
          const updateMeter = () => {
            analyser.getByteTimeDomainData(samples);
            let sumSq = 0;
            let peak = 0;
            for (let i = 0; i < samples.length; i++) {
              const v = (samples[i] - 128) / 128;
              sumSq += v * v;
              const a = Math.abs(v);
              if (a > peak) peak = a;
            }
            const rms = Math.sqrt(sumSq / samples.length);
            const rawLevel = Math.min(100, Math.round(rms * 280));
            smoothLevelRef.current = Math.max(rawLevel, smoothLevelRef.current * 0.82);
            setLevel(Math.round(smoothLevelRef.current));

            const nowMs = performance.now();
            if (peak >= 0.96 && !isPausedRef.current) {
              clipUntilRef.current = nowMs + 700;
              setClipping(true);
            } else if (nowMs > clipUntilRef.current) {
              setClipping(false);
            }

            if (!isPausedRef.current && rms < 0.012) {
              quietFramesRef.current += 1;
              if (quietFramesRef.current === 180) setQuietWarning(true);
            } else if (rms >= 0.025) {
              quietFramesRef.current = 0;
              setQuietWarning(false);
            }
            meterRafRef.current = requestAnimationFrame(updateMeter);
          };
          meterRafRef.current = requestAnimationFrame(updateMeter);
        } catch {
          // Continue even if AudioContext meter fails
        }
      }
      return stream;
    } catch {
      stopTracksAndMeter();
      setError(
        withVideo
          ? 'Camera and microphone permissions are required for Audio + Camera mode. You can switch to Audio + Photo.'
          : 'Microphone permission is required for Audio + Photo mode.',
      );
      return null;
    }
  }, [stopTracksAndMeter]);

  // Open live doctor camera automatically in Audio + Camera mode (or close it in Audio + Photo)
  useEffect(() => {
    if (loading || mode !== 'record') {
      if (!recording) stopTracksAndMeter();
      return;
    }
    if (captureMode === 'camera') {
      void startLivePreview(true);
    } else if (!recording) {
      stopTracksAndMeter();
    }
  }, [loading, mode, captureMode, recording, startLivePreview, stopTracksAndMeter]);

  // Ensure live stream stays attached to the corner video element
  useEffect(() => {
    if (captureMode === 'camera' && cameraReady && liveVideoRef.current && streamRef.current) {
      liveVideoRef.current.srcObject = streamRef.current;
      void liveVideoRef.current.play().catch(() => {});
    }
  }, [captureMode, cameraReady, recording, mode]);

  // Load all existing walkthroughs (per eye) + doctor photo metadata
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
        setPhotoMeta(meta);
        const list = wtRes.walkthroughs ?? (wtRes.walkthrough ? [wtRes.walkthrough] : []);
        const map: Partial<Record<'right' | 'left' | 'primary', WalkthroughRecord>> = {};
        for (const item of list) map[item.eye] = item;
        setSavedByEye(map);
        const preferredEye = initialEye && map[initialEye] ? initialEye : list[0]?.eye;
        if (preferredEye && map[preferredEye]) {
          setEye(preferredEye);
          setSummaryNote(map[preferredEye]!.summary_note || '');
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

  // Fetch authenticated doctor photo as fallback avatar when camera isn't ready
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

  const stopRecording = useCallback(() => {
    isPausedRef.current = false;
    pauseStartedRef.current = null;
    setPaused(false);
    setDraftCircle(null);
    pointerDownPosRef.current = null;
    const rec = mediaRecorderRef.current;
    if (rec && rec.state !== 'inactive') {
      setProcessingAudio(true);
      rec.stop();
    }
    setRecording(false);
    stopTracksAndMeter();
  }, [stopTracksAndMeter]);

  const togglePause = useCallback(() => {
    const rec = mediaRecorderRef.current;
    if (!rec || !recording) return;
    if (rec.state === 'recording' && typeof rec.pause === 'function') {
      rec.pause();
      isPausedRef.current = true;
      pauseStartedRef.current = performance.now();
      setPaused(true);
    } else if (rec.state === 'paused' && typeof rec.resume === 'function') {
      rec.resume();
      if (pauseStartedRef.current != null) {
        pausedTotalRef.current += performance.now() - pauseStartedRef.current;
        pauseStartedRef.current = null;
      }
      isPausedRef.current = false;
      setPaused(false);
    }
  }, [recording]);

  const removeLastMark = useCallback(() => {
    setEvents(prev => {
      for (let i = prev.length - 1; i >= 0; i--) {
        if (prev[i].kind === 'pin' || prev[i].kind === 'circle') {
          const copy = prev.slice();
          copy.splice(i, 1);
          return copy;
        }
      }
      return prev;
    });
  }, []);

  // Keyboard shortcuts while recording: 1=Pointer, 2=Pin, 3=Circle, Z=Undo, Space=Pause/Resume
  useEffect(() => {
    if (!recording) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inField = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);
      if (inField) return;
      if (e.key === '1') setTool('pointer');
      else if (e.key === '2') setTool('pin');
      else if (e.key === '3') setTool('circle');
      else if (e.key === 'z' || e.key === 'Z') { e.preventDefault(); removeLastMark(); }
      else if (e.key === ' ') { e.preventDefault(); togglePause(); }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [recording, removeLastMark, togglePause]);

  const startRecording = async () => {
    setError('');
    setNotice('');
    const withVideo = captureMode === 'camera';
    const stream = await startLivePreview(withVideo);
    if (!stream) return;
    try {
      const mimeType = withVideo ? chooseVideoMimeType() : chooseAudioMimeType();
      const recOptions: MediaRecorderOptions = withVideo
        ? {
            ...(mimeType ? { mimeType } : {}),
            videoBitsPerSecond: 320_000,
            audioBitsPerSecond: 96_000,
          }
        : {
            ...(mimeType ? { mimeType } : {}),
            audioBitsPerSecond: 96_000,
          };

      const recorder = new MediaRecorder(stream, recOptions);
      mediaRecorderRef.current = recorder;
      chunksRef.current = [];
      setEvents([]);
      setLivePointer(null);
      setDraftCircle(null);
      setElapsedMs(0);
      setAudioBlob(null);
      setVideoBlob(null);
      revokeLocalMedia();

      pausedTotalRef.current = 0;
      pauseStartedRef.current = null;
      isPausedRef.current = false;
      setPaused(false);
      recStartRef.current = performance.now();
      lastSampleRef.current = 0;
      lastSamplePosRef.current = null;

      recorder.onstart = () => {
        // Anchor gesture timestamps to actual MediaRecorder start to prevent latency drift.
        recStartRef.current = performance.now();
      };
      recorder.ondataavailable = ev => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        const measuredDuration = currentRecordingMs();
        const resolvedMime = normalizeMime(recorder.mimeType || mimeType, withVideo ? 'video/webm' : 'audio/webm');
        const rawBlob = new Blob(chunksRef.current, { type: resolvedMime });
        if (rawBlob.size === 0) {
          setProcessingAudio(false);
          setError('The recording is empty. Record this eye again.');
          return;
        }

        if (withVideo) {
          const vUrl = URL.createObjectURL(rawBlob);
          localVideoUrlRef.current = vUrl;
          setVideoBlob(rawBlob);
          setLocalVideoUrl(vUrl);
        }

        // Enhance audio right away so preview is seekable and exact duration matches WAV.
        setProcessingAudio(true);
        void enhanceAndEncodeWav(rawBlob)
          .then(({ blob: wavBlob, durationMs }) => {
            if (!mountedRef.current) return;
            const aUrl = URL.createObjectURL(wavBlob);
            localAudioUrlRef.current = aUrl;
            setAudioBlob(wavBlob);
            setLocalAudioUrl(aUrl);
            setElapsedMs(durationMs || measuredDuration);
            setMode('preview');
          })
          .catch(() => {
            if (!mountedRef.current) return;
            const aUrl = URL.createObjectURL(rawBlob);
            localAudioUrlRef.current = aUrl;
            setAudioBlob(rawBlob);
            setLocalAudioUrl(aUrl);
            setElapsedMs(measuredDuration);
            setMode('preview');
          })
          .finally(() => {
            if (mountedRef.current) setProcessingAudio(false);
          });
      };

      // Use 1 s timeslices for cleaner container clusters and smoother seeking.
      recorder.start(1000);
      setRecording(true);
      timerRef.current = window.setInterval(() => {
        if (isPausedRef.current) return;
        const ms = currentRecordingMs();
        setElapsedMs(ms);
        if (ms >= MAX_RECORDING_MS) {
          stopRecording();
          setNotice('Reached the 3-minute recording limit.');
        }
      }, 200);
    } catch {
      stopTracksAndMeter();
      setError('Could not start recording. Please allow camera and microphone access and try again.');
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

  const recordMoveSample = (coords: { x: number; y: number }, force = false) => {
    if (!recording || isPausedRef.current) return;
    const now = performance.now();
    if (!force && now - lastSampleRef.current < POINTER_SAMPLE_MS) return;
    const prev = lastSamplePosRef.current;
    if (!force && prev && Math.hypot(coords.x - prev.x, coords.y - prev.y) < POINTER_MIN_DIST) {
      return;
    }
    lastSampleRef.current = now;
    lastSamplePosRef.current = coords;
    const t = currentRecordingMs();
    setEvents(list => {
      if (list.length >= MAX_MOVE_EVENTS) return list;
      return [...list, { t, x: coords.x, y: coords.y, kind: 'move' }];
    });
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!recording || isPausedRef.current) return;
    const coords = getNormalizedCoords(e.clientX, e.clientY);
    if (!coords) return;
    pointerDownPosRef.current = { ...coords, clientX: e.clientX, clientY: e.clientY };
    draggedRef.current = false;
    setLivePointer(coords);
    if (tool === 'circle') {
      e.currentTarget.setPointerCapture?.(e.pointerId);
      setDraftCircle({ x: coords.x, y: coords.y, r: 0.04 });
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const coords = getNormalizedCoords(e.clientX, e.clientY);
    if (!coords) return;
    setLivePointer(coords);
    if (pointerDownPosRef.current) {
      const distPx = Math.hypot(e.clientX - pointerDownPosRef.current.clientX, e.clientY - pointerDownPosRef.current.clientY);
      if (distPx > 10) draggedRef.current = true;
    }
    if (!recording || isPausedRef.current) return;

    if (tool === 'circle' && pointerDownPosRef.current) {
      const origin = pointerDownPosRef.current;
      const r = Math.max(0.025, Math.min(0.35, Math.hypot(coords.x - origin.x, coords.y - origin.y)));
      setDraftCircle({ x: origin.x, y: origin.y, r });
      return;
    }
    recordMoveSample(coords);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!recording || isPausedRef.current) {
      pointerDownPosRef.current = null;
      setDraftCircle(null);
      return;
    }
    const down = pointerDownPosRef.current;
    pointerDownPosRef.current = null;
    if (tool === 'circle' && down) {
      e.currentTarget.releasePointerCapture?.(e.pointerId);
      const coords = getNormalizedCoords(e.clientX, e.clientY) ?? down;
      const r = Math.max(0.04, Math.min(0.35, Math.hypot(coords.x - down.x, coords.y - down.y)));
      const t = currentRecordingMs();
      const trimmed = pinLabel.trim();
      setEvents(prev => {
        if (prev.length >= MAX_TOTAL_EVENTS) return prev;
        const count = prev.filter(ev => ev.kind === 'circle').length + 1;
        return [...prev, { t, x: down.x, y: down.y, r, kind: 'circle', label: trimmed || `Area ${count}` }];
      });
      setDraftCircle(null);
      setPinLabel('');
      return;
    }

    // Drop a numbered pin on clean click/tap (avoid accidental pin after a touch drag)
    if ((tool === 'pointer' || tool === 'pin') && down && !draggedRef.current) {
      const t = currentRecordingMs();
      const trimmed = pinLabel.trim();
      setEvents(prev => {
        if (prev.length >= MAX_TOTAL_EVENTS) return prev;
        const pinCount = prev.filter(ev => ev.kind === 'pin').length + 1;
        return [...prev, { t, x: down.x, y: down.y, kind: 'pin', label: trimmed || `Spot ${pinCount}` }];
      });
      recordMoveSample(down, true);
      setPinLabel('');
    }
  };

  const marks = useMemo(() => events.filter(ev => ev.kind === 'pin' || ev.kind === 'circle'), [events]);
  const pins = useMemo(() => events.filter(ev => ev.kind === 'pin'), [events]);
  const circles = useMemo(() => events.filter(ev => ev.kind === 'circle'), [events]);

  // Recent fading pointer trail while recording
  const liveTrailPath = useMemo(() => {
    if (!recording) return '';
    const recent = events.filter(ev => ev.kind === 'move' && elapsedMs - ev.t <= 1400).slice(-28);
    if (recent.length < 2) return '';
    return recent.map((pt, i) => `${i === 0 ? 'M' : 'L'} ${pt.x * 100} ${pt.y * 100}`).join(' ');
  }, [recording, events, elapsedMs]);

  const saveWalkthrough = async () => {
    if (!audioBlob) return;
    if (captureMode === 'camera' && !videoBlob) {
      setError('Camera video is missing. Record this eye again before publishing.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const form = new FormData();
      const isWav = audioBlob.type.includes('wav');
      const finalBlob = isWav
        ? audioBlob
        : (await enhanceAndEncodeWav(audioBlob).catch(() => ({ blob: audioBlob, durationMs: elapsedMs }))).blob;
      const audioName = finalBlob.type.includes('wav') ? 'walkthrough.wav' : 'walkthrough.webm';
      form.append('audio', finalBlob, audioName);
      form.append('capture_mode', captureMode);
      if (videoBlob && captureMode === 'camera') {
        const vExt = videoBlob.type.includes('mp4') ? 'mp4' : 'webm';
        form.append('video', videoBlob, `walkthrough_cam.${vExt}`);
      }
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
      setSavedByEye(prev => ({ ...prev, [saved.eye]: saved }));
      setMode('saved');
      setNotice(
        captureMode === 'camera' && saved.has_video
          ? `Saved ${saved.eye === 'right' ? 'right eye' : saved.eye === 'left' ? 'left eye' : ''} video! Patients can watch it in Eye Health after review.`
          : `Saved ${saved.eye === 'right' ? 'right eye' : saved.eye === 'left' ? 'left eye' : ''} audio + photo! Patients can play it in Eye Health after review.`,
      );
      onSaved?.(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save walkthrough.');
    } finally {
      setBusy(false);
    }
  };

  const switchEye = (nextEye: 'right' | 'left' | 'primary') => {
    if (nextEye === eye || recording || busy || processingAudio) return;
    setError('');
    setNotice('');
    setEvents([]);
    setAudioBlob(null);
    setVideoBlob(null);
    revokeLocalMedia();
    setElapsedMs(0);
    setEye(nextEye);
    const saved = savedByEye[nextEye];
    if (saved) {
      setSummaryNote(saved.summary_note || '');
      setMode('saved');
    } else {
      setSummaryNote('');
      setMode('record');
    }
  };

  const deleteExisting = async () => {
    const label = eye === 'right' ? 'right eye' : eye === 'left' ? 'left eye' : '';
    if (!window.confirm(`Delete this${label ? ` ${label}` : ''} walkthrough from the patient app?`)) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api.doc.deleteWalkthrough(caseRecord.id, eye);
      setSavedByEye(prev => {
        const next = { ...prev };
        delete next[eye];
        return next;
      });
      setMode('record');
      setEvents([]);
      setAudioBlob(null);
      setVideoBlob(null);
      revokeLocalMedia();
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
    has_video: Boolean(localVideoUrl),
    video_url: null,
    video_status: localVideoUrl ? 'ready' : 'fallback',
    video_error: null,
    lipsync_provider: localVideoUrl ? 'camera' : null,
    lipsync_configured: false,
    published: false,
  }), [caseRecord, eye, elapsedMs, events, summaryNote, photoMeta, localAudioUrl, localVideoUrl]);

  return (
    <div
      className="modal-overlay wt-overlay"
      onClick={e => { if (e.target === e.currentTarget && !recording && !busy && !processingAudio) onClose(); }}
    >
      <div className="wt-dialog" role="dialog" aria-modal="true" aria-label="Doctor retinal walkthrough">
        <div className="wt-header">
          <div>
            <span className="wt-eyebrow">ASYNC PATIENT EXPLANATION</span>
            <h2>Retinal walkthrough — {caseRecord.patient_name}</h2>
            <p>
              Record your live video and voice while pointing, pinning, or circling areas on the retinal photo.
            </p>
          </div>
          <button
            type="button"
            className="modal-close"
            disabled={recording || busy || processingAudio}
            onClick={onClose}
            aria-label="Close walkthrough dialog"
          >
            ✕
          </button>
        </div>

        {/* Status pill & eye selector (visible in both record and saved modes) */}
        {!loading && (mode === 'record' || mode === 'saved') && (
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
            <span className={`wt-status-pill${mode === 'saved' || (captureMode === 'camera' && cameraReady) || captureMode === 'photo' ? ' is-ready' : ''}`}>
              {mode === 'saved'
                ? `${eye === 'right' ? 'Right eye' : eye === 'left' ? 'Left eye' : 'Walkthrough'} saved`
                : captureMode === 'camera'
                  ? (cameraReady ? 'Audio + Camera ready' : 'Waiting for camera & microphone access…')
                  : 'Audio + Photo ready'}
            </span>
            {mode === 'record' && captureMode === 'camera' && !cameraReady && !recording && error && (
              <button type="button" className="button" onClick={() => void startLivePreview(true)}>
                Retry camera
              </button>
            )}
            {availableEyes.length > 1 && !recording && (
              <div className="wt-toolbar-group" role="group" aria-label="Select eye">
                {availableEyes.map(side => (
                  <button
                    key={side}
                    type="button"
                    className={eye === side ? 'button primary' : 'button'}
                    onClick={() => switchEye(side)}
                  >
                    {side === 'right' ? 'Right eye' : 'Left eye'}{savedByEye[side] ? ' ✓' : ''}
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
        ) : processingAudio ? (
          <p style={{ margin: '18px 0', color: '#26746f', fontSize: 13, fontWeight: 500 }}>
            Enhancing voice clarity and aligning gesture timeline…
          </p>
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
            <div className="wt-toolbar">
              <div className="wt-toolbar-group">
                <button
                  type="button"
                  className="button primary"
                  disabled={busy}
                  onClick={() => {
                    setEvents([]);
                    setAudioBlob(null);
                    setVideoBlob(null);
                    revokeLocalMedia();
                    setElapsedMs(0);
                    setNotice('');
                    setMode('record');
                  }}
                >
                  Re-record walkthrough
                </button>
              </div>
              <button type="button" className="button" disabled={busy} onClick={() => void deleteExisting()}>
                Delete walkthrough
              </button>
            </div>
            {caseRecord.status === 'Pending' && (
              <p className="wt-disclosure">
                Complete your doctor review to make this walkthrough visible in the patient app under Eye Health.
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
              localVideoUrl={localVideoUrl || undefined}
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
                  {busy ? 'Publishing…' : 'Save for patient app'}
                </button>
                <button
                  type="button"
                  className="button"
                  disabled={busy}
                  onClick={() => {
                    setMode('record');
                    setEvents([]);
                    setElapsedMs(0);
                    setAudioBlob(null);
                    setVideoBlob(null);
                    revokeLocalMedia();
                  }}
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
            {/* Capture mode buttons & gesture tool bar */}
            <div className="wt-toolbar" style={{ padding: '8px 12px' }}>
              <div className="wt-toolbar-group" role="group" aria-label="Recording mode">
                <button
                  type="button"
                  className={captureMode === 'camera' ? 'button primary' : 'button'}
                  disabled={recording}
                  onClick={() => setCaptureMode('camera')}
                >
                  Audio + Camera
                </button>
                <button
                  type="button"
                  className={captureMode === 'photo' ? 'button primary' : 'button'}
                  disabled={recording}
                  onClick={() => setCaptureMode('photo')}
                >
                  Audio + Photo
                </button>
              </div>
              <div className="wt-toolbar-group" role="group" aria-label="Gesture tool">
                <button
                  type="button"
                  className={tool === 'pointer' ? 'wt-tool-btn is-active' : 'wt-tool-btn'}
                  onClick={() => setTool('pointer')}
                  title="Move pointer freely; click to pin (shortcut: 1)"
                >
                  Pointer
                </button>
                <button
                  type="button"
                  className={tool === 'pin' ? 'wt-tool-btn is-active' : 'wt-tool-btn'}
                  onClick={() => setTool('pin')}
                  title="Click to drop numbered marker (shortcut: 2)"
                >
                  Pin
                </button>
                <button
                  type="button"
                  className={tool === 'circle' ? 'wt-tool-btn is-active' : 'wt-tool-btn'}
                  onClick={() => setTool('circle')}
                  title="Click and drag to highlight a retinal area (shortcut: 3)"
                >
                  Circle
                </button>
              </div>
            </div>

            <div
              ref={stageRef}
              className={`wt-stage-wrap${recording && !paused ? ' is-recording' : ''}${tool === 'circle' ? ' is-circle-tool' : ''}`}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerLeave={() => { setLivePointer(null); }}
            >
              {retinaBlobUrl ? (
                <img src={retinaBlobUrl} alt="Retinal photograph" className="wt-stage-img" />
              ) : (
                <div className="wt-stage-placeholder">Loading retinal photograph…</div>
              )}

              {/* Live fading motion trail */}
              {liveTrailPath && (
                <svg className="wt-trail-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                  <path d={liveTrailPath} fill="none" stroke="rgba(255,255,255,0.72)" strokeWidth="0.9" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}

              {/* Drawn circle highlights */}
              {circles.map((c, idx) => {
                const rPct = (c.r ?? 0.08) * 100;
                return (
                  <div
                    key={`c-${c.t}-${idx}`}
                    className="wt-circle-mark"
                    style={{
                      left: `${c.x * 100}%`,
                      top: `${c.y * 100}%`,
                      width: `${rPct * 2}%`,
                      aspectRatio: '1',
                      pointerEvents: 'none',
                    }}
                  >
                    {c.label && <span className="wt-pin-tooltip">{c.label}</span>}
                  </div>
                );
              })}

              {/* In-progress circle drag */}
              {draftCircle && (
                <div
                  className="wt-circle-mark is-draft"
                  style={{
                    left: `${draftCircle.x * 100}%`,
                    top: `${draftCircle.y * 100}%`,
                    width: `${draftCircle.r * 200}%`,
                    aspectRatio: '1',
                    pointerEvents: 'none',
                  }}
                />
              )}

              {/* Numbered pins */}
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

              {recording && !paused && livePointer && (
                <div
                  className="wt-pointer"
                  style={{ left: `${livePointer.x * 100}%`, top: `${livePointer.y * 100}%` }}
                  aria-hidden="true"
                >
                  <div className="wt-pointer-ring is-pulsing" />
                </div>
              )}

              {/* Live camera feed (Audio + Camera) or doctor photo (Audio + Photo) */}
              <div className={`wt-corner-pip${recording && !paused ? ' is-speaking' : ''}`}>
                <div className="wt-pip-media">
                  {captureMode === 'camera' && cameraReady ? (
                    <video
                      ref={liveVideoRef}
                      muted
                      playsInline
                      autoPlay
                      style={{ transform: 'scaleX(-1)' }}
                    />
                  ) : doctorPhotoBlobUrl ? (
                    <img src={doctorPhotoBlobUrl} alt="Doctor preview" />
                  ) : (
                    <span>{captureMode === 'camera' ? 'CAM' : 'DR'}</span>
                  )}
                  {captureMode === 'camera' && cameraReady && (
                    <span className="wt-pip-badge">{recording && !paused ? 'REC' : 'Live'}</span>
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
                  <>
                    <button type="button" className="button" onClick={togglePause}>
                      {paused ? 'Resume' : 'Pause'}
                    </button>
                    <button
                      type="button"
                      className="button primary"
                      style={{ background: '#a12a2a', borderColor: '#8d2424' }}
                      onClick={stopRecording}
                    >
                      Stop &amp; preview
                    </button>
                  </>
                )}
                {recording && (
                  <span className={`wt-rec-dot${paused ? ' is-paused' : ''}`} aria-label={paused ? 'Paused' : 'Recording'} />
                )}
                <span className="wt-timer">{formatMs(elapsedMs)} / 3:00</span>
                <div className={`wt-level-meter${clipping ? ' is-clipping' : ''}`} title="Microphone level (RMS)">
                  <i style={{ width: `${level}%` }} />
                </div>
                {clipping && <span className="wt-mic-warn is-clip">Too loud</span>}
                {!clipping && quietWarning && recording && !paused && (
                  <span className="wt-mic-warn">Quiet mic?</span>
                )}
              </div>

              <div className="wt-toolbar-group">
                <input
                  type="text"
                  maxLength={60}
                  value={pinLabel}
                  onChange={e => setPinLabel(e.target.value)}
                  placeholder={tool === 'circle' ? 'Label for next circle' : 'Next pin label (optional)'}
                  aria-label="Label for next marker or circle"
                  style={{ minHeight: 36, padding: '4px 10px', borderRadius: 8, border: '1px solid #cddede', fontSize: 12, width: 185 }}
                />
                {marks.length > 0 && (
                  <button type="button" className="button" onClick={removeLastMark}>
                    Undo ({marks.length})
                  </button>
                )}
              </div>
            </div>

            <p className="wt-disclosure">
              Move over the photo to guide the patient. Click to drop a numbered pin, or switch to <strong>Circle</strong> (key <code>3</code>) and drag to highlight an area. Shortcuts: <code>1</code> Pointer · <code>2</code> Pin · <code>3</code> Circle · <code>Z</code> Undo · <code>Space</code> Pause.
              Voice is automatically filtered (80 Hz high-pass) and level-normalized for clear playback.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
