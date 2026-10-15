import { useEffect, useState } from 'react';
import { Brand } from '../components/Brand';
import { BASE } from '../api';
import './patient-start.css';

const instructions = {
  activation: {
    title: 'Welcome to your patient app.',
    intro: 'A few simple steps to bring your reviewed screening and care plan into one place.',
    steps: ['Install the Netra-Screen Android app using the trusted link from your clinic.', 'Open this invitation on the same phone, then tap “Open Netra-Screen” below.', 'Choose a password of at least 12 characters. Then sign in using the email address that received your invitation.', 'Go to Eye health to view your reviewed screening and your doctor’s care plan.'],
  },
  claim: {
    title: 'Link your new screening.',
    intro: 'Already have an account? Keep your screenings together — no new account needed.',
    steps: ['Open the Netra-Screen Android app and sign in with the email address that received this invitation.', 'Return to this invitation on the same phone and tap “Open Netra-Screen” below.', 'In Eye health, refresh to see your linked screening. If it does not appear, sign in first and open this invitation again.'],
  },
  reset: {
    title: 'Get back to your care.',
    intro: 'Reset your password securely in the Netra-Screen Android app.',
    steps: ['Use the Android phone where you installed Netra-Screen.', 'Tap “Open Netra-Screen” below and choose a new password of at least 12 characters.', 'Sign in with the email address that received this email and your new password.'],
  },
};

function readInvitation() {
    const params = new URLSearchParams(window.location.hash.slice(1));
    const action = params.get('action');
    const token = params.get('token') || '';
    return action && Object.hasOwn(instructions, action) && /^[A-Za-z0-9_-]{16,256}$/.test(token)
      ? { action: action as keyof typeof instructions, token } : null;
}

export default function PatientStart() {
  const [invitation, setInvitation] = useState(readInvitation);
  const [download, setDownload] = useState('');
  const [copyStatus, setCopyStatus] = useState('');
  const [showToken, setShowToken] = useState(false);
  useEffect(() => {
    document.title = 'Get started with Netra-Screen';
    // No activation/claim/reset request is made by opening a browser link.
    if (window.location.hash) window.history.replaceState(null, '', window.location.pathname + window.location.search);
    const onInvitation = () => {
      setInvitation(readInvitation());
      setCopyStatus('');
      setShowToken(false);
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    };
    window.addEventListener('hashchange', onInvitation);
    const controller = new AbortController();
    fetch(`${BASE}/v1/patient/onboarding`, { signal: controller.signal, credentials: 'omit', referrerPolicy: 'no-referrer' })
      .then(response => response.ok ? response.json() : null)
      .then(data => {
        if (!data?.download_url) return;
        const url = new URL(data.download_url);
        if (url.protocol === 'https:' && !url.username && !url.password) setDownload(url.href);
      }).catch(() => { /* Clinic installation instructions remain usable offline. */ });
    return () => { controller.abort(); window.removeEventListener('hashchange', onInvitation); };
  }, []);
  const selected = instructions[invitation?.action || 'activation'];
  const appLink = invitation ? `netrascreen://patient/${invitation.action}?token=${encodeURIComponent(invitation.token)}` : '';
  async function copyToken() {
    try {
      await navigator.clipboard.writeText(invitation!.token);
      setCopyStatus('Token copied. Keep it private.');
    } catch {
      setShowToken(true);
      setCopyStatus('Select and copy the token below.');
    }
  }
  return <main className="patient-start">
    <header><Brand /><span>YOUR PATIENT COMPANION</span></header>
    <section className="patient-start-card">
      <p className="patient-start-eyebrow">LET’S GET STARTED</p>
      <h1>{selected.title}</h1><p className="patient-start-intro">{selected.intro}</p>
      <ol>{selected.steps.map(step => <li key={step}>{step}</li>)}</ol>
      {invitation ? <>
        <a className="patient-start-primary" href={appLink} referrerPolicy="no-referrer">Open Netra-Screen <span aria-hidden="true">↗</span></a>
        <p className="patient-start-small">Use this button on your Android phone after installing the app. Opening this page does not activate your account or link a screening.</p>
        <p className="patient-start-notice">This link is single-use and expires {invitation.action === 'activation' ? '24 hours' : '1 hour'} after the email was sent. If it has expired, {invitation.action === 'reset' ? 'request another link using Forgot password? in the app' : 'ask your clinic for a new invitation'}.</p>
        <details><summary>App did not open?</summary>
          <p>Check that Netra-Screen is installed, then try the button again. On a computer? Open the original email on your Android phone.</p>
          {invitation.action === 'activation' ? <><p>You can also choose <strong>Have an invitation? Activate account</strong> on the app’s sign-in screen and paste your activation token.</p><button type="button" onClick={copyToken}>Copy activation token</button></> : invitation.action === 'claim' ? <p>Sign in with the invited email address first, then return here and tap Open Netra-Screen again. Contact your clinic if the screening still does not appear.</p> : <p>If the button still does not work, use Forgot password? in the app to request a fresh reset email.</p>}
          <p role="status">{copyStatus}</p>{showToken && <code className="patient-start-token">{invitation.token}</code>}
        </details>
      </> : <p className="patient-start-notice">To activate or link your account, open the private invitation sent by your clinic. This guide alone cannot create an account.</p>}
      <div className="patient-start-install"><h2>Need the Android app?</h2>{download ? <a href={download} rel="noreferrer">Download Netra-Screen for Android ↗</a> : <p>Ask your clinic for its trusted installation link. Only install the app supplied by your clinic.</p>}<p className="patient-start-small">Android 8.0 or newer. Health Connect is optional and is not required to sign in.</p></div>
    </section>
    <section className="patient-start-card patient-start-tour"><h2>Make yourself at home.</h2><dl>
      <div><dt>Home</dt><dd>Your care overview and reminders.</dd></div>
      <div><dt>Eye health</dt><dd>Reviewed screenings and doctor-approved plans.</dd></div>
      <div><dt>Records</dt><dd>Add your observations, or import today’s steps when Health Connect is available and you grant permission.</dd></div>
      <div><dt>Activity</dt><dd>Activities your doctor has approved for you.</dd></div>
      <div><dt>Profile</dt><dd>Language, display preferences and privacy controls.</dd></div>
    </dl></section>
    <footer>Keep your invitation private. Never share your password or token. If this email was unexpected, ignore it and contact your clinic.<br />Netra-Screen does not replace advice from your care team.</footer>
  </main>;
}
