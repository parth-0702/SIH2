import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, type CreatedStaffAccount, type StaffRole } from '../api';

export function CreateStaffDialog({ role, onClose, onCreated }: {
  role: StaffRole;
  onClose: () => void;
  onCreated: (name: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const credentialHeading = useRef<HTMLHeadingElement>(null);
  const [created, setCreated] = useState<CreatedStaffAccount>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [copyStatus, setCopyStatus] = useState('');
  const isDoctor = role === 'doctor';
  const roleLabel = isDoctor ? 'Doctor' : 'Health worker';

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  useEffect(() => {
    if (created) credentialHeading.current?.focus();
  }, [created]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const value = (field: string) => String(form.get(field) ?? '').trim();
    setError('');
    setBusy(true);
    try {
      const account = await api.admin.createStaff({
        role, name: value('name'), username: value('username'), place_name: value('place_name'),
        city: value('city'), region: value('region'),
        ...(isDoctor ? { latitude: Number(value('latitude')), longitude: Number(value('longitude')) } : {}),
      });
      setCreated(account);
      onCreated(account.staff.name);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not create the account. Please retry.');
    } finally {
      setBusy(false);
    }
  }

  async function copyCredentials(account: CreatedStaffAccount) {
    try {
      const login = new URL('/login', window.location.origin);
      const local = ['127.0.0.1', 'localhost', '[::1]'].includes(login.hostname);
      await navigator.clipboard.writeText([
        'Netra-Screen sign-in', ...(local ? [] : [login.href]), `Role: ${roleLabel}`,
        `Username: ${account.staff.username}`, `Password: ${account.initial_password}`,
      ].join('\n'));
      setCopyStatus('Credentials copied.');
    } catch {
      setCopyStatus('Clipboard unavailable. Select and copy the username and password manually.');
    }
  }

  return (
    <dialog className="admin-staff-dialog" ref={dialog} aria-labelledby="admin-staff-title" onCancel={event => {
      event.preventDefault();
      if (!busy) onClose();
    }}>
      {created ? <>
        <h2 id="admin-staff-title" tabIndex={-1} ref={credentialHeading}>Account created</h2>
        <p>Share these credentials privately with {created.staff.name}. The password is displayed only here.</p>
        <div className="admin-credentials">
          <div><small>Role</small><strong>{roleLabel}</strong></div>
          <div><small>Username</small><code>{created.staff.username}</code></div>
          <div><small>Password</small><code>{created.initial_password}</code></div>
        </div>
        {copyStatus && <p role="status">{copyStatus}</p>}
        <div className="admin-staff-actions">
          <button type="button" className="admin-primary" onClick={() => void copyCredentials(created)}>Copy credentials</button>
          <button type="button" onClick={onClose}>Done</button>
        </div>
      </> : <>
        <h2 id="admin-staff-title">{isDoctor ? 'Add doctor' : 'Add health worker'}</h2>
        <p>A sign-in password is generated when you create the account.</p>
        <form onSubmit={submit}>
          <fieldset className="admin-staff-fields" disabled={busy}>
            <label>Full name<input name="name" required maxLength={100} /></label>
            <label>Username<input name="username" required minLength={3} maxLength={120}
              pattern="[A-Za-z0-9][A-Za-z0-9._\-]{2,119}" autoCapitalize="none" autoComplete="off" spellCheck={false} /></label>
            <label className="admin-full-field">{isDoctor ? 'Hospital' : 'Hospital or centre'}
              <input name="place_name" required maxLength={160} />
            </label>
            <label>City<input name="city" required maxLength={100} /></label>
            <label>State or region<input name="region" required maxLength={100} /></label>
            {isDoctor && <>
              <label>Hospital latitude<input name="latitude" type="number" required min={-90} max={90} step="any" /></label>
              <label>Hospital longitude<input name="longitude" type="number" required min={-180} max={180} step="any" /></label>
              <p className="admin-full-field">Hospital coordinates are used to route cases by distance.</p>
            </>}
          </fieldset>
          {error && <p role="alert">{error}</p>}
          <div className="admin-staff-actions">
            <button type="submit" className="admin-primary" disabled={busy}>{busy ? 'Creating account…' : 'Create account'}</button>
            <button type="button" disabled={busy} onClick={onClose}>Cancel</button>
          </div>
        </form>
      </>}
    </dialog>
  );
}
