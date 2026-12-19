import { useEffect, useRef, useState } from 'react';
import { assessCaptureMetrics, type CaptureQualityMetrics } from '../capture-quality';
import { useR1Strings } from '../i18n/r1-strings';

interface Props {
  eyeLabel: string;
  onCapture: (file: File) => void;
  onClose: () => void;
}

export function LiveRetinaCamera({ eyeLabel, onCapture, onClose }: Props) {
  const copy = useR1Strings();
  const dialog = useRef<HTMLDialogElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [quality, setQuality] = useState<CaptureQualityMetrics>();
  const [problem, setProblem] = useState<'denied' | 'unavailable'>();
  const [capturing, setCapturing] = useState(false);

  useEffect(() => {
    const modal = dialog.current;
    const preview = video.current;
    if (!modal || !preview) return;
    modal.showModal();
    let active = true;
    let stream: MediaStream | undefined;
    let timer: number | undefined;
    function stop() {
      stream?.getTracks().forEach(track => track.stop());
      window.clearInterval(timer);
    }
    async function start() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280, max: 1920 }, height: { ideal: 960, max: 1920 } },
        });
        if (!active || !preview) {
          stop();
          return;
        }
        preview.srcObject = stream;
        await preview.play();
        if (!active) return;
        timer = window.setInterval(() => {
          if (preview.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) return;
          try {
            setQuality(assessCaptureMetrics(preview));
          } catch {
            stop();
            setProblem('unavailable');
          }
        }, 450);
      } catch (error) {
        stop();
        if (active) setProblem(error instanceof DOMException && error.name === 'NotAllowedError' ? 'denied' : 'unavailable');
      }
    }
    void start();
    return () => {
      active = false;
      stop();
      preview.srcObject = null;
      modal.close();
    };
  }, []);

  function capture() {
    const preview = video.current;
    if (!preview || capturing || !quality || problem) return;
    const canvas = document.createElement('canvas');
    canvas.width = preview.videoWidth;
    canvas.height = preview.videoHeight;
    const context = canvas.getContext('2d');
    if (!context || !canvas.width || !canvas.height) {
      setProblem('unavailable');
      return;
    }
    context.drawImage(preview, 0, 0);
    setCapturing(true);
    canvas.toBlob(blob => {
      if (!dialog.current?.open) return;
      if (blob) onCapture(new File([blob], 'capture.jpg', { type: 'image/jpeg' }));
      else { setProblem('unavailable'); setCapturing(false); }
    }, 'image/jpeg', 0.93);
  }

  return (
    <dialog ref={dialog} className="capture-dialog" aria-labelledby="live-camera-title"
      onCancel={event => { event.preventDefault(); onClose(); }}>
      <h2 id="live-camera-title">{copy.liveCamTitle(eyeLabel)}</h2>
      <p>{copy.liveCamHint}</p>
      <div className="capture-preview" hidden={!!problem}>
        <video ref={video} muted playsInline />
        <span className={quality && !quality.issues.length ? 'capture-guide ready' : 'capture-guide'} aria-hidden="true" />
      </div>
      {problem ? <p role="alert">{problem === 'denied' ? copy.liveCamDenied : copy.liveCamUnavailable}</p> : (
        <>
          {quality && <ul>
            <li>{copy.liveCamFocus}: {Math.round(quality.focus * 10) / 10}</li>
            <li>{copy.liveCamBrightness}: {Math.round(quality.exposure)} / 255</li>
            <li>{copy.liveCamField}: {Math.round(quality.visibleRatio * 100)}%</li>
          </ul>}
          <div role="status">
            {!quality ? <p>{copy.liveCamStarting}</p> : quality.issues.length > 0
              ? <ul>{quality.issues.map(issue => <li key={issue}>{copy.qcIssuesMap[issue] ?? issue}</li>)}</ul>
              : <p>{copy.liveCamReady}</p>}
          </div>
        </>
      )}
      <div className="capture-dialog-actions">
        <button type="button" className="button" onClick={onClose}>{copy.liveCamClose}</button>
        <button type="button" className="button primary" disabled={!quality || !!problem || capturing} onClick={capture}>
          {copy.liveCamCapture}
        </button>
      </div>
    </dialog>
  );
}
