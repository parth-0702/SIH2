import { useState, type FormEvent } from 'react';
import { api } from '../api';
import { useAuth } from '../auth-context';
import { LogoLoader } from './LogoLoader';

export default function DoctorProfile() {
  const { user, updateUser } = useAuth();
  const [form, setForm] = useState({ name: user?.name ?? '', place_name: user?.place_name ?? '',
    city: user?.city ?? '', region: user?.region ?? '', specialty: user?.specialty ?? '',
    contact_phone: user?.contact_phone ?? '', latitude: String(user?.latitude ?? ''), longitude: String(user?.longitude ?? '') });
  const [busy, setBusy] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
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
      <div className="intake-confirmation">
        {error && <p className="dash-error" role="alert">{error}</p>}
        {saved && <p className="profile-saved" role="status">Profile saved. New assignments will use your updated practice location.</p>}
        <div className="form-actions"><button type="submit" className="button primary" disabled={busy || locating}>{busy ? 'Saving profile…' : 'Save profile'}</button><small className="dash-note">Existing cases stay with their assigned doctor.</small></div>
      </div>
    </form>
  </section>;
}
