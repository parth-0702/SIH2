import { useState, type FormEvent } from 'react';
import { api } from '../api';
import { useAuth } from '../auth-context';
import { useI18n } from '../i18n/I18nContext';
import { LanguageSwitcher } from './AccessibilityBar';
import { LogoLoader } from './LogoLoader';

export default function HealthWorkerProfile() {
  const { user, updateUser } = useAuth();
  const { t, lang } = useI18n();
  const [form, setForm] = useState({
    name: user?.name ?? '',
    place_name: user?.place_name ?? '',
    city: user?.city ?? '',
    region: user?.region ?? '',
    specialty: user?.specialty ?? '',
    contact_phone: user?.contact_phone ?? '',
    latitude: String(user?.latitude ?? ''),
    longitude: String(user?.longitude ?? ''),
  });
  const [busy, setBusy] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  const change = (key: keyof typeof form, value: string) => {
    setSaved(false);
    setForm(current => ({ ...current, [key]: value }));
  };

  const locate = () => {
    setError('');
    setSaved(false);
    if (!navigator.geolocation) {
      setError(t.profileErrGeoUnavailable);
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      position => {
        setForm(current => ({
          ...current,
          latitude: position.coords.latitude.toFixed(6),
          longitude: position.coords.longitude.toFixed(6),
        }));
        setLocating(false);
      },
      () => {
        setLocating(false);
        setError(t.profileErrGeoFailed);
      },
      { timeout: 15000, enableHighAccuracy: true }
    );
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      const updated = await api.hw.saveProfile({
        ...form,
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
      });
      updateUser(updated);
      setSaved(true);
    } catch (err) {
      setError(lang === 'en' && err instanceof Error ? err.message : t.profileErrSave);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="dash-section">
      {busy && <LogoLoader fullscreen label={t.profileSaving} />}
      {locating && <LogoLoader fullscreen label={t.profileLocating} />}
      <div className="dash-section-header">
        <div>
          <span className="queue-eyebrow">{t.eyebrow}</span>
          <h1>{t.profileTitle}</h1>
          <p className="queue-subtitle">{t.profileSubtitle}</p>
        </div>
        <span className="queue-role-tag">{t.profileTag}</span>
      </div>

      {/* App Language card */}
      <div className="doctor-profile-form" style={{ marginBottom: '24px' }}>
        <fieldset className="intake-panel">
          <legend>{t.a11yLanguageHeading}</legend>
          <div className="r5-a11y-row">
            <strong>{t.a11yLanguageHeading}</strong>
            <LanguageSwitcher />
          </div>
        </fieldset>
      </div>

      <form className="doctor-profile-form" onSubmit={save}>
        <fieldset className="intake-panel" disabled={busy || locating}>
          <legend>{t.profileCentreLegend}</legend>
          <div className="form-grid-2">
            <label className="dash-label">
              {t.profileFullName}
              <input required maxLength={100} autoComplete="name" value={form.name} onChange={e => change('name', e.target.value)} />
            </label>
            <label className="dash-label">
              {t.profileClinic}
              <input required maxLength={160} autoComplete="organization" value={form.place_name} onChange={e => change('place_name', e.target.value)} />
            </label>
            <label className="dash-label">
              {t.profileCity}
              <input required maxLength={100} autoComplete="address-level2" value={form.city} onChange={e => change('city', e.target.value)} />
            </label>
            <label className="dash-label">
              {t.profileRegion}
              <input required maxLength={100} autoComplete="address-level1" value={form.region} onChange={e => change('region', e.target.value)} />
            </label>
            <label className="dash-label">
              {t.profileDesignation}
              <input maxLength={120} placeholder={t.profileDesignationPlaceholder} value={form.specialty} onChange={e => change('specialty', e.target.value)} />
            </label>
            <label className="dash-label">
              {t.profilePhone}
              <input type="tel" maxLength={30} autoComplete="tel" value={form.contact_phone} onChange={e => change('contact_phone', e.target.value)} />
            </label>
          </div>
        </fieldset>
        <fieldset className="intake-panel" disabled={busy || locating}>
          <legend>{t.profileLocationLegend}</legend>
          <p className="profile-explanation">{t.profileLocationExplain}</p>
          <div className="form-grid-2">
            <label className="dash-label">
              {t.profileLat}
              <input type="number" required min={-90} max={90} step="any" value={form.latitude} onChange={e => change('latitude', e.target.value)} />
            </label>
            <label className="dash-label">
              {t.profileLon}
              <input type="number" required min={-180} max={180} step="any" value={form.longitude} onChange={e => change('longitude', e.target.value)} />
            </label>
          </div>
          <div className="profile-location-action">
            <button type="button" className="button" onClick={locate}>
              {locating ? t.profileFindingLocation : t.profileUseLocation}
            </button>
            <p>{t.profileLocationNote}</p>
          </div>
        </fieldset>
        <div className="intake-confirmation">
          {error && <p className="dash-error" role="alert">{error}</p>}
          {saved && <p className="profile-saved" role="status">{t.profileSaved}</p>}
          <div className="form-actions">
            <button type="submit" className="button primary" disabled={busy || locating}>
              {busy ? t.profileSavingBtn : t.profileSaveBtn}
            </button>
            <small className="dash-note">{t.profileSaveNote}</small>
          </div>
        </div>
      </form>
    </section>
  );
}
