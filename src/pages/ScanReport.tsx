import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { BASE, api, type PublicReport, type Eye } from '../api';
import { GRADE_COLORS } from '../dash-utils';
import { useI18n } from '../i18n/I18nContext';
import { SCAN_REPORT } from '../i18n/scan-report';
import { LANG_META, type Lang } from '../i18n/translations';

const REPORT_LANGUAGES: Lang[] = ['en', 'hi', 'te'];

function ReportLanguageSelect() {
  const { lang, setLang, t } = useI18n();
  return (
    <select
      className="scan-language-select"
      aria-label={t.languageLabel}
      value={lang}
      onChange={event => {
        const next = REPORT_LANGUAGES.find(code => code === event.target.value);
        if (next) setLang(next);
      }}
    >
      {REPORT_LANGUAGES.map(code =>
        <option key={code} value={code} lang={code}>{LANG_META[code].nativeName}</option>
      )}
    </select>
  );
}

function formatDate(locale: string, value?: string) {
  const date = value ? new Date(value) : null;
  if (!date || Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

export default function ScanReport() {
  const { token = '' } = useParams();
  return <ReportContent key={token} token={token} />;
}

async function fetchReport(url: string, access: string) {
  return fetch(url, {
    redirect: 'error', cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer',
    headers: access ? { Authorization: 'Bearer ' + access } : {},
  });
}

function ReportPhoto({ url, access, alt }: { url: string; access: string; alt: string }) {
  const [src, setSrc] = useState('');
  useEffect(() => {
    let active = true;
    let local = '';
    setSrc('');
    fetchReport(url, access).then(async response => {
      if (!response.ok) return;
      const blob = await response.blob();
      if (active) setSrc(local = URL.createObjectURL(blob));
    }).catch(() => {});
    return () => { active = false; if (local) URL.revokeObjectURL(local); };
  }, [url, access]);
  return src ? <img src={src} alt={alt} /> : <span>{alt}</span>;
}

function ReportContent({ token }: { token: string }) {
  const { lang, dateLocale, t, gradeLabel, statusLabel } = useI18n();
  const copy = SCAN_REPORT[lang];
  const [chosen, choose] = useState<Eye>();
  const [report, setReport] = useState<PublicReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [intro, setIntro] = useState(true);
  const [reveal, setReveal] = useState(52);

  const [access, setAccess] = useState(() => localStorage.getItem('netra_jwt') || '');
  const [signIn, setSignIn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [denied, setDenied] = useState(false);

  useEffect(() => {
    let active = true;
    fetchReport(BASE + '/public/report/' + encodeURIComponent(token), access)
      .then(async response => {
        if (response.status === 401 || response.status === 403) {
          if (active) {
            setSignIn(true);
            setDenied(Boolean(access));
          }
          return;
        }
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (active) setReport(data);
      }).catch(() => { if (active) setError(''); });
    const timer = window.setTimeout(() => setIntro(false), 3400);
    return () => { active = false; window.clearTimeout(timer); };
  }, [token, access]);

  async function authenticate(form: FormData) {
    setBusy(true);
    try {
      const response = await fetch(BASE + '/v1/patient/login', {
        method: 'POST', redirect: 'error', credentials: 'omit', referrerPolicy: 'no-referrer',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: form.get('email'), password: form.get('password') }),
      });
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (!data.token || data.token === access) throw new Error();
      setSignIn(false);
      setAccess(data.token);
    } catch { setDenied(true); }
    finally { setBusy(false); }
  }

  async function download() {
    setBusy(true);
    try {
      const response = await fetchReport(api.public.pdfUrl(token), access);
      if (!response.ok) throw new Error();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await response.blob());
      link.download = 'netra-report.pdf';
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch { setError(''); }
    finally { setBusy(false); }
  }

  if (signIn) return (
    <main className="scan-error">
      <ReportLanguageSelect />
      <form style={{ display: 'grid', gap: 16, maxWidth: '90vw' }} onSubmit={event => {
        event.preventDefault();
        void authenticate(new FormData(event.currentTarget));
      }}>
        <h1>{copy.secureReport}</h1>
        <label className="login-field">{t.emailField}<input name="email" type="email" autoComplete="username" required /></label>
        <label className="login-field">{t.loginPassword}<input name="password" type="password" autoComplete="current-password" required /></label>
        {denied && <p role="alert">{copy.verificationFailed}</p>}
        <button className="button primary" disabled={busy}>{busy ? t.loginSubmitting : t.loginSubmit}</button>
      </form>
    </main>
  );

  if (error !== null) return (
    <main className="scan-error">
      <ReportLanguageSelect />
      <div className="scan-error-mark" aria-hidden="true">!</div>
      <div role="alert">
        <h1>{copy.verificationFailed}</h1>
        {lang === 'en' && error && <p>{error}</p>}
        <small>{copy.checkLink}</small>
      </div>
    </main>
  );

  if (report && (report.awaiting_doctor_review || report.status === 'Pending')) {
    return (
      <main className="scan-error">
        <ReportLanguageSelect />
        <div className="scan-error-mark" aria-hidden="true">…</div>
        <div role="status">
          <h1>{copy.pendingTitle}</h1>
          <p>{(lang === 'en' && report.message) || copy.pendingDetail}</p>
        </div>
      </main>
    );
  }

  if (intro || !report) return (
    <main className="scan-cinematic">
      <ReportLanguageSelect />
      <div className="scan-stars" aria-hidden="true" />
      <div className="scan-orbit" aria-hidden="true"><i /><i /><i /><span /></div>
      <div className="scan-cinematic-copy" aria-live="polite">
        <span>{copy.secureReport}</span>
        <h1>{report ? copy.verified : copy.verifying}</h1>
        <p>{report ? `${copy.report} ${report.report_id} · ${copy.signatureValid}` : copy.verifyingDetail}</p>
        <div className="scan-cinematic-line"><i /></div>
      </div>
      {report && <button type="button" onClick={() => setIntro(false)}>{copy.enterReport} ↗</button>}
    </main>
  );

  const eyes = { right: t.rightEyeLabel, left: t.leftEyeLabel };
  const eye = chosen && report.eye_results?.[chosen] ? chosen : report.primary_eye;
  const scan = eye ? report.eye_results?.[eye] : undefined;
  const screen = scan ?? report;
  const suffix = eye ? '&eye=' + eye : '';
  const grade = screen.ai_grade ?? 0;
  const gradeColor = GRADE_COLORS[grade] ?? '#6aa99e';
  const photoUrl = api.public.imageUrl(token, 'photo') + suffix;
  const heatmapUrl = api.public.imageUrl(token, 'heatmap') + suffix;
  const decimal = new Intl.NumberFormat(dateLocale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const percent = new Intl.NumberFormat(dateLocale, { style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const quality = [
    { label: copy.focus, value: screen.qc_blur == null ? '—' : decimal.format(screen.qc_blur), note: copy.sharpness },
    { label: copy.brightness, value: screen.qc_brightness == null ? '—' : decimal.format(screen.qc_brightness), note: copy.exposure },
    { label: copy.retinalField, value: screen.qc_circle == null ? '—' : percent.format(screen.qc_circle), note: copy.coverage },
  ];
  const qualityMessage = screen.qc_message === SCAN_REPORT.en.qualityPassed ? copy.qualityPassed : screen.qc_message;

  return (
    <main className="scan-report-page">
      <nav className="scan-report-nav">
        <div className="scan-report-logo"><span>◉</span><b>netra<em>screen</em></b></div>
        <div className="scan-verified-pill"><i>✓</i> {copy.verifiedReport} · {report.report_id}</div>
        <ReportLanguageSelect />
      </nav>

      <header className="scan-report-hero">
        <div>
          <span className="scan-eyebrow">{copy.result}</span>
          <h1>{copy.eyeReport(report.patient_name)}</h1>
          <p>{copy.overview}</p>
          {eye && <div className="image-choice-actions">
            {(['right', 'left'] as const).map(side => report.eye_results?.[side] &&
              <button key={side} type="button" aria-pressed={eye === side}
                className={eye === side ? 'button primary' : 'button'} onClick={() => choose(side)}>
                {eyes[side]}
              </button>)}
          </div>}
          <dl className="scan-patient-meta">
            <div><dt>{copy.age}</dt><dd>{report.patient_age}</dd></div>
            <div><dt>{copy.place}</dt><dd>{report.patient_place}</dd></div>
            <div><dt>{copy.submitted}</dt><dd>{formatDate(dateLocale, report.submitted_at)}</dd></div>
          </dl>
        </div>
        <div className="scan-grade-orb" style={{ '--grade': gradeColor } as React.CSSProperties}>
          <span>{copy.screeningGrade}</span><strong>{grade}</strong>
          {screen.uncertainty?.flagged && <span>{copy.uncertain}</span>}
          <b>{lang === 'en' ? screen.grade_label : gradeLabel(grade)}</b>
          <small>{screen.ai_confidence == null ? '—' : percent.format(screen.ai_confidence)} {copy.modelScore}</small>
        </div>
      </header>

      {report.urgent ? <div className="scan-urgent">{copy.urgency} <span>{copy.notDiagnosis}</span></div> : null}

      <section className="scan-visual-section">
        {eye && <p>{eyes[eye]}</p>}
        <div className="scan-section-heading"><span>01</span><div><h2>{copy.imageHeading}</h2><p>{copy.compareInstructions}</p></div></div>
        <div className="scan-comparison">
          <div key={eye} className="scan-comparison-frame">
            {report.has_photo ? <ReportPhoto access={access} url={photoUrl} alt={copy.photoAlt} /> : <div className="scan-no-image">{copy.noImage}</div>}
            {report.has_heatmap && <div className="scan-heatmap-layer" style={{ clipPath: `inset(0 ${100 - reveal}% 0 0)` }}><ReportPhoto access={access} url={heatmapUrl} alt={copy.overlayAlt} /></div>}
            <div className="scan-divider" style={{ left: `${reveal}%` }}><i /></div>
            <span className="scan-image-label original">{scan?.image_enhanced ? copy.enhanced : copy.original}</span>
            <span className="scan-image-label attention">{copy.aiAttention}</span>
          </div>
          <input type="range" min="5" max="95" value={reveal} onChange={e => setReveal(Number(e.target.value))} aria-label={copy.compareLabel} />
          <p className="scan-attention-note">{copy.attentionNote}</p>
        </div>
      </section>

      <section className="scan-data-grid">
        <article className="scan-panel">
          <div className="scan-section-heading compact"><span>02</span><div><h2>{copy.imageQuality}</h2><p>{qualityMessage}</p></div></div>
          <div className="scan-quality-grid">{quality.map(item => <div key={item.label}><span>{item.label}</span><strong>{item.value}</strong><small>{item.note}</small></div>)}</div>
        </article>
        <article className="scan-panel">
          <div className="scan-section-heading compact"><span>03</span><div><h2>{copy.doctorReview}</h2><p>{copy.doctorReviewDetail}</p></div></div>
          <div className="scan-doctor-status"><i className={report.status.toLowerCase()}>✓</i><div><span>{statusLabel(report.status)}</span><strong>{report.doctor_name}</strong><small>{report.doctor_place}</small></div></div>
          {report.eye_grades && (['right', 'left'] as const).map(side => {
            const value = report.eye_grades?.[side];
            return value == null ? null : <p key={side}>{eyes[side]} · {copy.doctorGrade} {value}</p>;
          })}
          {report.doctor_grade != null && <p className="scan-doctor-grade">{copy.doctorGrade} <b>{report.doctor_grade} · {lang === 'en' ? report.doctor_grade_label : gradeLabel(report.doctor_grade)}</b></p>}
          {report.doctor_note && <blockquote>{report.doctor_note}</blockquote>}
        </article>
      </section>

      <section className="scan-model-card">
        <div><span>{copy.authenticity}</span><h2>{copy.verifiedSignature}</h2><p>{copy.authenticityDetail}</p></div>
        <dl><div><dt>{copy.model}</dt><dd>{report.model_version ?? copy.notRecorded}</dd></div><div><dt>{copy.lastUpdated}</dt><dd>{formatDate(dateLocale, report.updated_at)}</dd></div></dl>
      </section>

      <div className="scan-report-actions">
        <button className="scan-primary-action" disabled={busy} onClick={download}
          aria-label={copy.openPdfLabel}
        >
          {copy.openPdf} <span>↗</span>
        </button>
        <small style={{ display: 'block', margin: '12px auto 0', color: '#718783', fontSize: '9px', lineHeight: 1.5 }}>{copy.pdfHelp}</small>
        <p>{copy.footer}</p>
      </div>
    </main>
  );
}
