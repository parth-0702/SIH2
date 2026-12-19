import { useEffect, useRef, useState } from 'react';
import { api, type Eye } from '../api';
import { useI18n } from '../i18n/I18nContext';
import { useR1Strings } from '../i18n/r1-strings';
import { LiveRetinaCamera } from './LiveRetinaCamera';
import { ListenToAlert } from './ListenToAlert';
import './eyes.css';

export const sides: Eye[] = ['right', 'left'];
export const labels = { right: 'Right eye (OD)', left: 'Left eye (OS)' };
type Shot = { file: File; qualityIssues?: string[]; enhanced?: File; useEnhanced?: boolean };
export type Capture = Partial<Record<Eye, Shot>> & {
  mode: Eye | 'both'; reason: string; override: string; confirmed: boolean;
};
export const emptyCapture = (): Capture => ({ mode: 'both', reason: '', override: '', confirmed: false });
const active = (c: Capture) => sides.filter(side => c.mode === 'both' || c.mode === side);

export const hasRequiredPhotos = (c: Capture) => active(c).every(side => Boolean(c[side]));

export const passesOfflineQuality = (c: Capture) => active(c).every(side => c[side]?.qualityIssues?.length === 0);

function conflict(side: Eye, file?: File) {
  return file?.name.toLowerCase().split(/[^a-z]+/).some(word =>
    (side === 'right' ? ['left', 'os'] : ['right', 'od']).includes(word));
}

export function appendCapture(fd: FormData, c: Capture) {
  if (!c.confirmed) throw new Error('Confirm the patient and eye labels first.');
  fd.set('capture_mode', c.mode);
  fd.set('eyes_confirmed', 'true');
  if (c.mode !== 'both') fd.set('missing_eye_reason', c.reason.trim());
  fd.set('laterality_override', c.override.trim());
  for (const side of active(c)) {
    const shot = c[side];
    if (!shot) throw new Error('Add a photo for the ' + side + ' eye.');
    const derivative = shot.useEnhanced && shot.enhanced;
    fd.set(side + '_photo', derivative || shot.file);
    fd.set(side + '_image_variant', derivative ? 'enhanced' : 'original');
    if (derivative) fd.set(side + '_original_photo', shot.file);
  }
}

// Local feedback only. The API independently compares the original and selected images.
async function samplePixels(file: File, checkQuality = false) {
  const image = await createImageBitmap(file);
  try {
    const qualityIssues = checkQuality ? (await import('../capture-quality')).assessCapture(image) : undefined;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(image, 0, 0, 128, 128);
    return {pixels: ctx.getImageData(0, 0, 128, 128).data, qualityIssues};
  } finally { image.close(); }
}

function samePreview(a: Uint8ClampedArray, b: Uint8ClampedArray) {
  let direct = 0, mirrored = 0;
  for (let i = 0; i < a.length; i += 4) {
    const j = i + (127 - 2 * ((i / 4) % 128)) * 4;
    for (let c = 0; c < 3; c++) {
      direct += (a[i + c] - b[i + c]) ** 2;
      mirrored += (a[i + c] - b[j + c]) ** 2;
    }
  }
  return Math.min(direct, mirrored) < 128 * 128 * 3 * 9;
}

function Preview({ file, label }: { file: File; label: string }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const src = URL.createObjectURL(file);
    setUrl(src);
    return () => URL.revokeObjectURL(src);
  }, [file]);
  return url ? <img src={url} alt={label} className="upload-preview" /> : null;
}

type Props = {
  value: Capture;
  onChange: (c: Capture) => void;
  onProcessingChange: (processing: boolean) => void;
  busy: boolean;
  offline?: boolean;
  error?: { side: string; message: string; issues: string[] };
};

export function EyeCapture({ value: c, onChange, onProcessingChange, busy, offline, error }: Props) {
  const { t, lang } = useI18n();
  const r1 = useR1Strings();
  const [working, setWorking] = useState<Eye>();
  const [cameraEye, setCameraEye] = useState<Eye>();
  const [issue, setIssue] = useState('');
  const refs = useRef<Partial<Record<Eye, HTMLInputElement | null>>>({});
  const locked = busy || !!working;
  const sideLabels: Record<Eye, string> = { right: t.rightEyeLabel, left: t.leftEyeLabel };
  const sideWords: Record<Eye, string> = { right: t.rightWord, left: t.leftWord };

  const update = (patch: Partial<Capture>) => {
    setIssue('');
    onChange({ ...c, confirmed: false, ...patch });
  };

  const choose = async (side: Eye, file?: File) => {
    if (!file || locked) return;
    onChange({ ...c, confirmed: false });
    setWorking(side);
    onProcessingChange(true);
    try {
      if (!['image/jpeg', 'image/png'].includes(file.type) || file.size > 15 * 1024 * 1024) {
        throw new Error(t.errFileFormat);
      }
      const sample = await samplePixels(file, true);
      if (!sample?.qualityIssues) throw new Error(t.errCannotOpenImage);
      const other = c[side === 'right' ? 'left' : 'right']?.file;
      const previous = other && await samplePixels(other);
      if (previous && samePreview(sample.pixels, previous.pixels)) {
        throw new Error(t.errDuplicateEye);
      }
      update({ [side]: { file, qualityIssues: sample.qualityIssues }, override: '' });
    } catch (e) {
      update({ [side]: undefined, override: '' });
      setIssue(`${sideLabels[side]} — ${e instanceof Error && !(e instanceof DOMException) ? e.message : t.errCannotOpenImage}`);
    } finally { setWorking(undefined); onProcessingChange(false); }
  };

  async function enhance(side: Eye, shot: Shot) {
    onChange({ ...c, confirmed: false });
    setWorking(side);
    onProcessingChange(true);
    try {
      const fd = new FormData(); fd.append('photo', shot.file);
      const result = await api.hw.enhance(fd);
      if (!result.eligibleForInference) {
        throw new Error(`${result.enhancedQc.message} ${t.errRetakeSuffix}`);
      }
      const blob = await (await fetch(result.image)).blob();
      update({ [side]: { ...shot, enhanced: new File([blob], 'enhanced.png', { type: 'image/png' }), useEnhanced: true } });
    } catch (e) {
      setIssue(lang === 'en' && e instanceof Error ? e.message : t.errEnhanceFailed);
    } finally { setWorking(undefined); onProcessingChange(false); }
  }

  const warnings = active(c).filter(side => conflict(side, c[side]?.file));
  const missingSideWord = c.mode === 'right' ? sideWords.left : sideWords.right;

  return (
    <fieldset className="eye-capture" disabled={locked}>
      <label className="dash-label">
        {t.eyesCapturedLabel}
        <select
          value={c.mode}
          onChange={e => {
            const mode = e.target.value as Capture['mode'];
            update({ mode, reason: '', override: '', left: mode === 'right' ? undefined : c.left, right: mode === 'left' ? undefined : c.right });
          }}
        >
          <option value="both">{t.modeBoth}</option>
          <option value="right">{t.modeRight}</option>
          <option value="left">{t.modeLeft}</option>
        </select>
      </label>

      {c.mode !== 'both' && (
        <label className="dash-label">
          {t.missingEyeReason(missingSideWord)}
          <input required minLength={5} maxLength={300} value={c.reason} onChange={e => update({ reason: e.target.value })} />
        </label>
      )}

      <small className="dash-note" aria-live="polite">
        {t.photosSelected(active(c).filter(side => c[side]).length, active(c).length)}
      </small>

      <div className="eye-grid">
        {active(c).map(side => {
          const shot = c[side];
          const chooseLabel = working === side ? t.processingPhoto : shot ? t.replacePhoto : t.dropOrSelect;
          const fileLabel = shot?.file.name ?? t.fileHint;
          return (
            <div key={side} className="eye-slot">
              <strong>{sideLabels[side]}</strong>
              <button
                type="button"
                className="upload-drop"
                onClick={() => refs.current[side]?.click()}
                onDragOver={e => e.preventDefault()}
                onDrop={e => { e.preventDefault(); void choose(side, e.dataTransfer.files[0]); }}
              >
                {shot && <Preview file={shot.file} label={sideLabels[side]} />}
                {shot?.enhanced && <Preview file={shot.enhanced} label={`${sideLabels[side]} — ${t.enhanceImage}`} />}
                <span>{chooseLabel} <span className="capture-accessible-label">{sideLabels[side]}</span></span>
                <small>{fileLabel}</small>
              </button>
              <input
                hidden
                type="file"
                aria-label={sideLabels[side]}
                accept="image/jpeg,image/png"
                ref={el => { refs.current[side] = el; }}
                onChange={e => { void choose(side, e.target.files?.[0]); e.target.value = ''; }}
              />
              <label className="button eye-camera">
                {t.takePhoto}
                <input
                  type="file"
                  capture="environment"
                  accept="image/jpeg,image/png"
                  aria-label={t.takeEyeAria(sideWords[side])}
                  onChange={e => { void choose(side, e.target.files?.[0]); e.target.value = ''; }}
                />
              </label>
              <button type="button" className="button" onClick={() => setCameraEye(side)}>
                {r1.openLiveCamBtn}
              </button>

              {shot?.qualityIssues && <div aria-live="polite">
                {shot.qualityIssues.length ? <ul className="dash-error">
                  {shot.qualityIssues.map(message => <li key={message}>{r1.qcIssuesMap[message] ?? message}</li>)}
                </ul> : <p className="eye-qc-pass">{r1.qcPassOnDevice}</p>}
              </div>}
              {!!shot?.qualityIssues?.length && <ListenToAlert
                clips={shot.qualityIssues.map(issue => 'quality-' + Object.keys(r1.qcIssuesMap).indexOf(issue))}
                message={shot.qualityIssues
                .map(message => r1.qcIssuesMap[message] ?? message).join(' ')} />}
              {error?.side === side && (
                <p className="dash-error" role="alert">{error.message}</p>
              )}

              {!offline && shot && error?.side === side && error.issues.join() === 'dark' && (
                <button type="button" className="button" onClick={() => enhance(side, shot)}>
                  {t.enhanceImage}
                </button>
              )}

              {shot?.enhanced && (
                <label className="consent-label">
                  <input
                    type="checkbox"
                    checked={!!shot.useEnhanced}
                    onChange={e => update({ [side]: { ...shot, useEnhanced: e.target.checked } })}
                  />
                  <span>{t.useEnhancedLabel}</span>
                </label>
              )}
            </div>
          );
        })}
      </div>

      {c.mode === 'both' && (c.left || c.right) && (
        <button className="button" type="button" onClick={() => update({ left: c.right, right: c.left, override: '' })}>
          {t.swapEyesBtn}
        </button>
      )}

      {warnings.length > 0 && (
        <label className="dash-label">
          {t.filenameConflict(warnings.map(s => sideWords[s]).join(', '))}
          <input required minLength={5} maxLength={300} value={c.override} onChange={e => update({ override: e.target.value })} />
        </label>
      )}

      {issue && <p role="alert" className="dash-error">{issue}</p>}

      {cameraEye && <LiveRetinaCamera eyeLabel={sideLabels[cameraEye]} onClose={() => setCameraEye(undefined)}
        onCapture={file => { setCameraEye(undefined); void choose(cameraEye, file); }} />}
    </fieldset>
  );
}
