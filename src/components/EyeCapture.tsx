import { useEffect, useRef, useState } from 'react';
import { api, type Eye } from '../api';
import './eyes.css';

export const sides: Eye[] = ['right', 'left'];
export const labels = {right: 'Right eye (OD)', left: 'Left eye (OS)'};
type Shot = { file: File; enhanced?: File; useEnhanced?: boolean };
export type Capture = Partial<Record<Eye, Shot>> & {
  mode: Eye | 'both'; reason: string; override: string; confirmed: boolean;
};
export const emptyCapture = (): Capture => ({mode: 'both', reason: '', override: '', confirmed: false});
const active = (c: Capture) => sides.filter(side => c.mode === 'both' || c.mode === side);
function conflict(side: Eye, file?: File) {
  return file?.name.toLowerCase().split(/[^a-z]+/).some(word =>
    (side === 'right' ? ['left','os'] : ['right','od']).includes(word));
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
async function samplePixels(file: File) {
  const image = await createImageBitmap(file);
  try {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(image, 0, 0, 128, 128);
    return ctx.getImageData(0, 0, 128, 128).data;
  } finally { image.close(); }
}

function samePreview(a: Uint8ClampedArray, b: Uint8ClampedArray) {
  let direct = 0, mirrored = 0;
  for (let i = 0; i < a.length; i += 4) {
    const j = i + (127 - 2 * ((i / 4) % 128)) * 4;
    for (let c = 0; c < 3; c++) {
      direct += (a[i+c] - b[i+c]) ** 2;
      mirrored += (a[i+c] - b[j+c]) ** 2;
    }
  }
  return Math.min(direct, mirrored) < 128 * 128 * 3 * 9;
}

function Preview({file, label}: {file: File; label: string}) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const src = URL.createObjectURL(file);
    setUrl(src);
    return () => URL.revokeObjectURL(src);
  }, [file]);
  return url ? <img src={url} alt={label} className="upload-preview" /> : null;
}

type Props = { value: Capture; onChange: (c: Capture) => void; busy: boolean;
  error?: {side: string; message: string; issues: string[]} };
export function EyeCapture({value: c, onChange, busy, error}: Props) {
  const [working, setWorking] = useState<Eye>();
  const [issue, setIssue] = useState('');
  const refs = useRef<Partial<Record<Eye, HTMLInputElement | null>>>({});
  const locked = busy || !!working;
  const update = (patch: Partial<Capture>) => {
    setIssue('');
    onChange({...c, confirmed: false, ...patch});
  };
  const choose = async (side: Eye, file?: File) => {
    if (!file || locked) return;
    onChange({...c, confirmed:false});
    setWorking(side);
    try {
      if (!['image/jpeg','image/png'].includes(file.type) || file.size > 15 * 1024 * 1024)
        throw new Error('Choose a JPEG or PNG up to 15 MB.');
      const pixels = await samplePixels(file);
      const other = c[side === 'right' ? 'left' : 'right']?.file;
      const previous = other && await samplePixels(other);
      if (pixels && previous && samePreview(pixels, previous)) {
        throw new Error('This photo is already in the other slot. Select a separate capture.');
      }
      update({[side]: {file}, override: ''});
    } catch (e) {
      update({[side]: undefined, override: ''});
      setIssue(labels[side] + ' — ' + (e instanceof Error && !(e instanceof DOMException) ? e.message : 'Cannot open this image.'));
    } finally { setWorking(undefined); }
  };
  async function enhance(side: Eye, shot: Shot) {
    onChange({...c, confirmed:false});
    setWorking(side);
    try {
      const fd = new FormData(); fd.append('photo', shot.file);
      const result = await api.hw.enhance(fd);
      if (!result.eligibleForInference) throw new Error(result.enhancedQc.message + ' Retake this photo.');
      const blob = await (await fetch(result.image)).blob();
      update({[side]: {file: shot.file, enhanced: new File([blob], 'enhanced.png', {type:'image/png'}), useEnhanced: true}});
    } catch (e) { setIssue(e instanceof Error ? e.message : 'Enhancement failed.'); }
    finally { setWorking(undefined); }
  }
  const warnings = active(c).filter(side => conflict(side, c[side]?.file));
  return <fieldset className="eye-capture" disabled={locked}>
    <label className="dash-label">Eyes captured
      <select value={c.mode} onChange={e => {
        const mode = e.target.value as Capture['mode'];
        update({mode, reason:'', override:'', left: mode === 'right' ? undefined : c.left, right: mode === 'left' ? undefined : c.right});
      }}>
        <option value="both">Both eyes</option><option value="right">Right eye only</option><option value="left">Left eye only</option>
      </select>
    </label>
    {c.mode !== 'both' && <label className="dash-label">Why is the {c.mode === 'right' ? 'left' : 'right'} eye missing?
      <input required minLength={5} maxLength={300} value={c.reason} onChange={e => update({reason:e.target.value})} />
    </label>}
    <small className="dash-note" aria-live="polite">{active(c).filter(side => c[side]).length} of {active(c).length} photos selected. Check both the eye label and patient before confirming.</small>
    <div className="eye-grid">{active(c).map(side => {
      const shot = c[side];
      return <div key={side} className="eye-slot">
        <strong>{labels[side]}</strong>
        <button type="button" className="upload-drop" aria-label={'Choose ' + side + ' eye photo'}
          onClick={() => refs.current[side]?.click()} onDragOver={e=>e.preventDefault()}
          onDrop={e=>{e.preventDefault(); void choose(side,e.dataTransfer.files[0]);}}>
          {shot && <Preview file={shot.file} label={side + ' original'} />}
          {shot?.enhanced && <Preview file={shot.enhanced} label={side + ' enhanced'} />}
          {working === side ? 'Processing…' : shot ? 'Replace photo' : 'Drop or select photo'}
          <small>{shot?.file.name ?? 'JPEG or PNG, up to 15 MB'}</small>
        </button>
        <input hidden type="file" aria-label={labels[side]} accept="image/jpeg,image/png"
          ref={el => {refs.current[side] = el;}} onChange={e => {void choose(side,e.target.files?.[0]); e.target.value='';}} />
        <label className="button eye-camera">
          Take photo
          <input type="file" capture="environment" accept="image/jpeg,image/png"
            aria-label={'Take ' + side + ' eye photo'}
            onChange={e => {void choose(side,e.target.files?.[0]); e.target.value='';}} />
        </label>
        {error?.side === side && <p className="dash-error">{error.message}</p>}
        {shot && error?.side === side && error.issues.join() === 'dark' &&
          <button type="button" className="button" onClick={()=>enhance(side,shot)}>Enhance image</button>}
        {shot?.enhanced && <label><input type="checkbox" checked={!!shot.useEnhanced}
          onChange={e=>update({[side]:{...shot,useEnhanced:e.target.checked}})} /> Use enhanced preview below the original. This aid is unvalidated. The original is retained.</label>}
      </div>;
    })}</div>
    {c.mode === 'both' && (c.left || c.right) && <button className="button" type="button"
      onClick={()=>update({left:c.right,right:c.left,override:''})}>Swap left and right</button>}
    {warnings.length > 0 && <label className="dash-label">Filename conflicts with {warnings.join(' and ')} eye. Swap or replace the photo, or explain how you verified the side.
      <input required minLength={5} maxLength={300} value={c.override} onChange={e=>update({override:e.target.value})} /></label>}
    {issue && <p role="alert" className="dash-error">{issue}</p>}
    <label className="consent-label"><input type="checkbox" required disabled={!active(c).every(side=>c[side])}
      checked={c.confirmed} onChange={e=>update({confirmed:e.target.checked})} />
      I verified the patient and eye labels against the capture record.</label>
  </fieldset>;
}
