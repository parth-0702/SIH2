import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api, apiMediaUrl, type PublicReport, type Eye, type WalkthroughRecord } from '../api';
import { WalkthroughPlayer } from '../components/WalkthroughPlayer';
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

function ReportContent({ token }: { token: string }) {
  const { lang, dateLocale, t, gradeLabel, statusLabel } = useI18n();
  const copy = SCAN_REPORT[lang];
  const [chosen, choose] = useState<Eye>();
  const [report, setReport] = useState<PublicReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [intro, setIntro] = useState(true);
  const [reveal, setReveal] = useState(52);

  useEffect(() => {
    let active = true;
    api.public.report(token).then(data => { if (active) setReport(data); })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : ''); });
    const timer = window.setTimeout(() => setIntro(false), 3400);
    return () => { active = false; window.clearTimeout(timer); };
  }, [token]);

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
          <small>{copy.report} {report.report_id} · {report.patient_name} · {copy.submitted} {formatDate(dateLocale, report.submitted_at)}</small>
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
            {report.has_photo ? <img src={photoUrl} alt={copy.photoAlt} /> : <div className="scan-no-image">{copy.noImage}</div>}
            {report.has_heatmap && <div className="scan-heatmap-layer" style={{ clipPath: `inset(0 ${100 - reveal}% 0 0)` }}><img src={heatmapUrl} alt={copy.overlayAlt} /></div>}
            <div className="scan-divider" style={{ left: `${reveal}%` }}><i /></div>
            <span className="scan-image-label original">{scan?.image_enhanced ? copy.enhanced : copy.original}</span>
            <span className="scan-image-label attention">{copy.aiAttention}</span>
          </div>
          <input type="range" min="5" max="95" value={reveal} onChange={e => setReveal(Number(e.target.value))} aria-label={copy.compareLabel} />
          <p className="scan-attention-note">{copy.attentionNote}</p>
        </div>
      </section>

      {walkthrough && (
        <section className="scan-visual-section" aria-label={hi ? 'डॉक्टर का रेटिना वॉकथ्रू' : 'Doctor walkthrough'}>
          <div className="scan-section-heading">
            <span>02</span>
            <div>
              <h2>{hi ? 'डॉक्टर का निर्देशित आँख स्वास्थ्य विवरण' : 'Doctor’s eye health walkthrough'}</h2>
              <p>{hi ? 'नीचे प्ले दबाएँ और डॉक्टर की आवाज़ के साथ चिह्नित बिंदुओं को देखें।' : 'Press play to hear your doctor explain each marked spot on your retinal image.'}</p>
            </div>
          </div>
          <WalkthroughPlayer
            walkthrough={{
              ...walkthrough,
              audio_url: apiMediaUrl(walkthrough.audio_url),
              video_url: apiMediaUrl(walkthrough.video_url),
              doctor_photo_url: apiMediaUrl(walkthrough.doctor_photo_url),
            }}
            retinaPhotoUrl={
              api.public.imageUrl(token, 'photo') +
              (walkthrough.eye !== 'primary' ? `&eye=${walkthrough.eye}` : '')
            }
            language={language}
          />
        </section>
      )}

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
        <a
          className="scan-primary-action"
          href={api.public.pdfUrl(token)}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={copy.openPdfLabel}
        >
          {copy.openPdf} <span>↗</span>
        </a>
        <small style={{ display: 'block', margin: '12px auto 0', color: '#718783', fontSize: '9px', lineHeight: 1.5 }}>{copy.pdfHelp}</small>
        <p>{copy.footer}</p>
      </div>
    </main>
  );
}
