import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { api, fetchAuthenticatedImageBlob, type DoctorPhotoMeta } from '../api';
import { useAuth } from '../auth-context';
import { LogoLoader } from './LogoLoader';
import './walkthrough.css';

export default function DoctorProfile() {
  const { user, updateUser } = useAuth();
  const [form, setForm] = useState({ name: user?.name ?? '', place_name: user?.place_name ?? '',
    city: user?.city ?? '', region: user?.region ?? '', specialty: user?.specialty ?? '',
    contact_phone: user?.contact_phone ?? '', latitude: String(user?.latitude ?? ''), longitude: String(user?.longitude ?? '') });
  const [busy, setBusy] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [photoMeta, setPhotoMeta] = useState<DoctorPhotoMeta | null>(null);
  const [photoSrc, setPhotoSrc] = useState('');
  const [photoBusy, setPhotoBusy] = useState(false);
  const [photoError, setPhotoError] = useState('');
  const [photoNotice, setPhotoNotice] = useState('');
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let active = true;
    api.doc.photoMeta()
      .then(meta => { if (active) setPhotoMeta(meta); })
      .catch(() => { /* optional card */ });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!photoMeta?.has_photo) { setPhotoSrc(''); return; }
    const ctrl = new AbortController();
    let blobUrl = '';
    fetchAuthenticatedImageBlob(api.doc.photoUrl(), ctrl.signal)
      .then(url => { blobUrl = url; setPhotoSrc(url); })
      .catch(() => { if (!ctrl.signal.aborted) setPhotoSrc(''); });
    return () => {
      ctrl.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [photoMeta?.has_photo, photoMeta?.lipsync_consent_at]);

  const handlePhotoUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setPhotoBusy(true); setPhotoError(''); setPhotoNotice('');
    try {
      const fd = new FormData();
      fd.append('photo', file);
      fd.append('lipsync_consent', String(Boolean(photoMeta?.lipsync_consent)));
      const updated = await api.doc.uploadPhoto(fd);
      setPhotoMeta(updated);
      setPhotoNotice('Profile photo updated.');
    } catch (err) {
      setPhotoError(err instanceof Error ? err.message : 'Could not upload photo.');
    } finally {
      setPhotoBusy(false);
    }
  };

  const handleConsentToggle = async (checked: boolean) => {
    if (!photoMeta?.has_photo) return;
    setPhotoBusy(true); setPhotoError(''); setPhotoNotice('');
    try {
      const fd = new FormData();
      fd.append('lipsync_consent', String(checked));
      const updated = await api.doc.uploadPhoto(fd);
      setPhotoMeta(updated);
      setPhotoNotice(checked ? 'Lip-sync animation consent enabled.' : 'Lip-sync animation consent turned off.');
    } catch (err) {
      setPhotoError(err instanceof Error ? err.message : 'Could not update consent.');
    } finally {
      setPhotoBusy(false);
    }
  };

  const handlePhotoDelete = async () => {
    setPhotoBusy(true); setPhotoError(''); setPhotoNotice('');
    try {
      await api.doc.deletePhoto();
      setPhotoMeta(current => current ? { ...current, has_photo: false, lipsync_consent: false, lipsync_consent_at: null, photo_url: null } : null);
      setPhotoSrc('');
      setPhotoNotice('Profile photo removed.');
    } catch (err) {
      setPhotoError(err instanceof Error ? err.message : 'Could not remove photo.');
    } finally {
      setPhotoBusy(false);
    }
  };

  const initials = (user?.name || 'DR').replace(/^Dr\.?\s*/i, '').split(/\s+/).slice(0, 2).map(p => p[0]?.toUpperCase() || '').join('') || 'DR';
  const change = (key: keyof typeof form, value: string) => { setSaved(false); setForm(current => ({ ...current, [key]: value })); };
  const locate = () => {
    setError(''); setSaved(false);
    if (!navigator.geolocation) { setError('Location is unavailable. Enter your practice coordinates manually.'); return; }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(position => {
      setForm(current => ({ ...current, latitude: position.coords.latitude.toFixed(6), longitude: position.coords.longitude.toFixed(6) }));
      setLocating(false);
    }, () => { setLocating(false); setError('Could not get your location. Allow location access or enter practice coordinates manually.'); }, { timeout: 15000, enableHighAccuracy: true });
  };
  const save = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError(''); setSaved(false);
    try {
      const updated = await api.doc.saveProfile({ ...form, latitude: Number(form.latitude), longitude: Number(form.longitude) });
      updateUser(updated); setSaved(true);
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not save your profile.'); }
    finally { setBusy(false); }
  };
  return <section className="dash-section">
    {busy && <LogoLoader fullscreen label="Saving your profile…" />}
    {locating && <LogoLoader fullscreen label="Finding your current location…" />}
    <div className="dash-section-header"><div><span className="queue-eyebrow">DOCTOR WORKSPACE</span><h1>My profile</h1><p className="queue-subtitle">Your practice details help direct cases to the right place.</p></div><span className="queue-role-tag">Practice & location</span></div>
    <form className="doctor-profile-form" onSubmit={save}>
      <fieldset className="intake-panel" disabled={busy || locating}>
        <legend>Practice details</legend>
        <div className="form-grid-2">
          <label className="dash-label">Full name *<input required maxLength={100} autoComplete="name" value={form.name} onChange={e => change('name', e.target.value)} /></label>
          <label className="dash-label">Hospital / clinic *<input required maxLength={160} autoComplete="organization" value={form.place_name} onChange={e => change('place_name', e.target.value)} /></label>
          <label className="dash-label">City *<input required maxLength={100} autoComplete="address-level2" value={form.city} onChange={e => change('city', e.target.value)} /></label>
          <label className="dash-label">State / region *<input required maxLength={100} autoComplete="address-level1" value={form.region} onChange={e => change('region', e.target.value)} /></label>
          <label className="dash-label">Specialty<input maxLength={120} placeholder="e.g. Ophthalmology" value={form.specialty} onChange={e => change('specialty', e.target.value)} /></label>
          <label className="dash-label">Contact phone<input type="tel" maxLength={30} autoComplete="tel" value={form.contact_phone} onChange={e => change('contact_phone', e.target.value)} /></label>
        </div>
      </fieldset>
      <fieldset className="intake-panel" disabled={busy || locating}>
        <legend>Practice location for case assignment</legend>
        <p className="profile-explanation">New cases are assigned using the distance from the submitting centre to these coordinates and each doctor’s pending workload. City and specialty describe your practice; they are not separate routing filters.</p>
        <div className="form-grid-2">
          <label className="dash-label">Latitude *<input type="number" required min={-90} max={90} step="any" value={form.latitude} onChange={e => change('latitude', e.target.value)} /></label>
          <label className="dash-label">Longitude *<input type="number" required min={-180} max={180} step="any" value={form.longitude} onChange={e => change('longitude', e.target.value)} /></label>
        </div>
        <div className="profile-location-action"><button type="button" className="button" onClick={locate}>{locating ? 'Finding location…' : 'Use my current location'}</button><p>Use this only while at your practice. Otherwise, enter the hospital’s coordinates. Changing the city does not update coordinates automatically.</p></div>
      </fieldset>
      <fieldset className="intake-panel" disabled={photoBusy}>
        <legend>Profile photo &amp; walkthrough consent</legend>
        <div className="wt-photo-card">
          <div className="wt-avatar-preview">
            {photoSrc ? <img src={photoSrc} alt="Doctor profile preview" /> : <span style={{ fontSize: 22, fontWeight: 600 }}>{initials}</span>}
          </div>
          <div className="wt-photo-controls">
            <p className="profile-explanation" style={{ margin: 0 }}>
              Add a clear, front-facing photo (JPEG or PNG) to show in the corner of your recorded retinal walkthroughs.
            </p>
            <span className={`wt-status-pill${photoMeta?.lipsync_configured ? ' is-ready' : ''}`}>
              {photoMeta?.lipsync_configured ? 'D-ID lip-sync configured' : 'D-ID API key pending'}
            </span>
            <div className="wt-photo-actions">
              <input ref={fileInputRef} type="file" accept="image/jpeg,image/png" hidden onChange={e => void handlePhotoUpload(e)} />
              <button type="button" className="button" onClick={() => fileInputRef.current?.click()}>
                {photoMeta?.has_photo ? 'Replace photo' : 'Upload photo'}
              </button>
              {photoMeta?.has_photo && (
                <button type="button" className="button" onClick={() => void handlePhotoDelete()}>
                  Remove photo
                </button>
              )}
            </div>
            <label className="consent-label" style={{ display: 'flex', alignItems: 'flex-start', gap: 8, fontSize: 13, color: '#243c48' }}>
              <input
                type="checkbox"
                checked={Boolean(photoMeta?.lipsync_consent)}
                disabled={!photoMeta?.has_photo || photoBusy}
                onChange={e => void handleConsentToggle(e.target.checked)}
              />
              <span>I consent to animating this profile photo strictly with my own recorded report explanations.</span>
            </label>
            {photoError && <p className="dash-error" role="alert" style={{ margin: 0 }}>{photoError}</p>}
            {photoNotice && <p className="profile-saved" role="status" style={{ margin: 0 }}>{photoNotice}</p>}
          </div>
        </div>
      </fieldset>
      <div className="intake-confirmation">
        {error && <p className="dash-error" role="alert">{error}</p>}
        {saved && <p className="profile-saved" role="status">Profile saved. New assignments will use your updated practice location.</p>}
        <div className="form-actions"><button type="submit" className="button primary" disabled={busy || locating}>{busy ? 'Saving profile…' : 'Save profile'}</button><small className="dash-note">Existing cases stay with their assigned doctor.</small></div>
      </div>
    </form>
  </section>;
}
