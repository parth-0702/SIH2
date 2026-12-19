import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api, apiMediaUrl, type PublicReport, type Eye, type WalkthroughRecord } from '../api';
import { WalkthroughPlayer } from '../components/WalkthroughPlayer';
import { GRADE_COLORS } from '../dash-utils';

const GRADE_NAMES_HI: Record<number, string> = {
  0: 'डायबिटिक रेटिनोपैथी नहीं', 1: 'हल्की', 2: 'मध्यम', 3: 'गंभीर', 4: 'प्रोलिफेरेटिव',
};

function formatDate(value?: string) {
  if (!value) return '—';
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}

export default function ScanReport() {
  const { token = '' } = useParams();
  const [chosen, choose] = useState<Eye>();
  const [report, setReport] = useState<PublicReport | null>(null);
  const [walkthrough, setWalkthrough] = useState<WalkthroughRecord | null>(null);
  const [error, setError] = useState('');
  const [intro, setIntro] = useState(true);
  const [language, setLanguage] = useState<'en' | 'hi'>('en');
  const [reveal, setReveal] = useState(52);

  useEffect(() => {
    let active = true;
    api.public.report(token).then(data => { if (active) setReport(data); })
      .catch(err => { if (active) { setError(err instanceof Error ? err.message : 'Report verification failed.'); setIntro(false); } });
    const timer = window.setTimeout(() => setIntro(false), 3400);
    return () => { active = false; window.clearTimeout(timer); };
  }, [token]);

  useEffect(() => {
    if (!report || report.awaiting_doctor_review || report.status === 'Pending') return;
    let active = true;
    api.public.walkthrough(token)
      .then(res => { if (active) setWalkthrough(res.walkthrough); })
      .catch(() => { /* optional section */ });
    return () => { active = false; };
  }, [token, report]);

  if (error) return <main className="scan-error"><div className="scan-error-mark">!</div><h1>Report could not be verified</h1><p>{error}</p><small>Check that the complete QR link was opened.</small></main>;

  if (report && (report.awaiting_doctor_review || report.status === 'Pending')) {
    return (
      <main className="scan-error" role="status">
        <div className="scan-error-mark">…</div>
        <h1>Awaiting doctor review</h1>
        <p>{report.message || 'This screening is awaiting doctor review. Clinical results are not available yet.'}</p>
        <small>Report {report.report_id} · {report.patient_name} · submitted {formatDate(report.submitted_at)}</small>
      </main>
    );
  }

  if (intro || !report) return (
    <main className="scan-cinematic" aria-live="polite">
      <div className="scan-stars" aria-hidden="true" />
      <div className="scan-orbit" aria-hidden="true"><i /><i /><i /><span /></div>
      <div className="scan-cinematic-copy">
        <span>NETRASCREEN SECURE REPORT</span>
        <h1>{report ? 'Authenticity confirmed' : 'Verifying retinal report'}</h1>
        <p>{report ? `Report ${report.report_id} · Cryptographic signature valid` : 'Reading the report signature and retrieving the screening record…'}</p>
        <div className="scan-cinematic-line"><i /></div>
      </div>
      {report && <button onClick={() => setIntro(false)}>Enter report ↗</button>}
    </main>
  );

  const eye = chosen && report.eye_results?.[chosen] ? chosen : report.primary_eye;
  const scan = eye ? report.eye_results?.[eye] : undefined;
  const screen = scan ?? report;
  const suffix = eye ? '&eye=' + eye : '';
  const grade = screen.ai_grade ?? 0;
  const gradeColor = GRADE_COLORS[grade] ?? '#6aa99e';
  const photoUrl = api.public.imageUrl(token, 'photo') + suffix;
  const heatmapUrl = api.public.imageUrl(token, 'heatmap') + suffix;
  const hi = language === 'hi';
  const quality = [
    { label: hi ? 'फोकस स्कोर' : 'Focus score', value: screen.qc_blur?.toFixed(1) ?? '—', note: hi ? 'छवि की स्पष्टता' : 'Image sharpness' },
    { label: hi ? 'औसत चमक' : 'Mean brightness', value: screen.qc_brightness?.toFixed(1) ?? '—', note: hi ? 'एक्सपोज़र स्तर' : 'Exposure level' },
    { label: hi ? 'रेटिनल क्षेत्र' : 'Retinal field', value: screen.qc_circle == null ? '—' : `${(screen.qc_circle * 100).toFixed(1)}%`, note: hi ? 'दृश्य कवरेज' : 'Visible coverage' },
  ];

  return (
    <main className="scan-report-page">
      <nav className="scan-report-nav">
        <div className="scan-report-logo"><span>◉</span><b>netra<em>screen</em></b></div>
        <div className="scan-verified-pill"><i>✓</i> {hi ? 'सत्यापित रिपोर्ट' : 'Verified report'} · {report.report_id}</div>
        <button onClick={() => setLanguage(hi ? 'en' : 'hi')}>{hi ? 'English' : 'हिंदी'}</button>
      </nav>

      <header className="scan-report-hero">
        <div>
          <span className="scan-eyebrow">{hi ? 'एआई रेटिनल स्क्रीनिंग परिणाम' : 'AI RETINAL SCREENING RESULT'}</span>
          <h1>{hi ? `${report.patient_name} की आँखों की रिपोर्ट` : `${report.patient_name}'s eye report`}</h1>
          <p>{hi ? 'समझने योग्य परिणाम, सुरक्षित सत्यापन और डॉक्टर की समीक्षा—एक ही स्थान पर।' : 'A clear result, secure verification and doctor review—all in one place.'}</p>
          {eye && <div className="image-choice-actions">
            {(['right','left'] as const).map(side => report.eye_results?.[side] &&
              <button key={side} type="button" aria-pressed={eye === side}
                className={eye === side ? 'button primary' : 'button'} onClick={() => choose(side)}>
                {side === 'right' ? (hi ? 'दायीं आँख' : 'Right eye') : (hi ? 'बायीं आँख' : 'Left eye')}
              </button>)}
          </div>}
          <dl className="scan-patient-meta">
            <div><dt>{hi ? 'आयु' : 'Age'}</dt><dd>{report.patient_age}</dd></div>
            <div><dt>{hi ? 'स्थान' : 'Place'}</dt><dd>{report.patient_place}</dd></div>
            <div><dt>{hi ? 'जमा किया' : 'Submitted'}</dt><dd>{formatDate(report.submitted_at)}</dd></div>
          </dl>
        </div>
        <div className="scan-grade-orb" style={{ '--grade': gradeColor } as React.CSSProperties}>
          <span>{hi ? 'स्क्रीनिंग ग्रेड' : 'SCREENING GRADE'}</span><strong>{grade}</strong>
          {screen.uncertainty?.flagged && <span>{hi ? 'मॉडल अनिश्चित है' : 'Uncertain prediction'}</span>}
          <b>{hi ? GRADE_NAMES_HI[grade] : screen.grade_label}</b>
          <small>{screen.ai_confidence == null ? '—' : `${(screen.ai_confidence * 100).toFixed(1)}%`} {hi ? 'मॉडल स्कोर' : 'model score'}</small>
        </div>
      </header>

      {report.urgent ? <div className="scan-urgent">{hi ? 'शीघ्र डॉक्टर समीक्षा के लिए चिह्नित' : 'Flagged for prompt doctor review'} <span>{hi ? 'यह निदान नहीं है' : 'This is not a diagnosis'}</span></div> : null}

      <section className="scan-visual-section">
        {eye && <p>{hi ? (eye === 'right' ? 'दायीं आँख' : 'बायीं आँख') : 'Screening image and model results for the ' + eye + ' eye'}</p>}
        <div className="scan-section-heading"><span>01</span><div><h2>{hi ? 'मॉडल ने क्या देखा' : 'What the model looked at'}</h2><p>{hi ? 'स्लाइडर को खींचकर मूल छवि और एआई ध्यान दृश्य की तुलना करें।' : 'Drag the slider to compare the selected image with the AI attention view.'}</p></div></div>
        <div className="scan-comparison">
          <div key={eye} className="scan-comparison-frame">
            {report.has_photo ? <img src={photoUrl} alt="Retinal photograph used for analysis" /> : <div className="scan-no-image">No retinal image available</div>}
            {report.has_heatmap && <div className="scan-heatmap-layer" style={{ clipPath: `inset(0 ${100 - reveal}% 0 0)` }}><img src={heatmapUrl} alt="Grad-CAM model attention overlay" /></div>}
            <div className="scan-divider" style={{ left: `${reveal}%` }}><i /></div>
            <span className="scan-image-label original">{scan?.image_enhanced ? (hi ? 'संवर्धित' : 'ENHANCED') : (hi ? 'मूल' : 'ORIGINAL')}</span><span className="scan-image-label attention">{hi ? 'एआई ध्यान' : 'AI ATTENTION'}</span>
          </div>
          <input type="range" min="5" max="95" value={reveal} onChange={e => setReveal(Number(e.target.value))} aria-label="Compare original image with AI attention" />
          <p className="scan-attention-note">{hi ? 'रंग केवल मॉडल के सापेक्ष प्रभाव को दिखाते हैं—बीमारी की सीमा या निदान नहीं।' : 'Colours show relative model influence only—not lesion boundaries, disease severity or a diagnosis.'}</p>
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
          <div className="scan-section-heading compact"><span>{walkthrough ? '03' : '02'}</span><div><h2>{hi ? 'छवि गुणवत्ता' : 'Image quality'}</h2><p>{screen.qc_message}</p></div></div>
          <div className="scan-quality-grid">{quality.map(item => <div key={item.label}><span>{item.label}</span><strong>{item.value}</strong><small>{item.note}</small></div>)}</div>
        </article>
        <article className="scan-panel">
          <div className="scan-section-heading compact"><span>{walkthrough ? '04' : '03'}</span><div><h2>{hi ? 'डॉक्टर समीक्षा' : 'Doctor review'}</h2><p>{hi ? 'एआई परिणाम के बाद मानवीय नैदानिक निर्णय।' : 'Human clinical decision following the AI screening output.'}</p></div></div>
          <div className="scan-doctor-status"><i className={report.status.toLowerCase()}>✓</i><div><span>{report.status}</span><strong>{report.doctor_name}</strong><small>{report.doctor_place}</small></div></div>
          {report.eye_grades && Object.entries(report.eye_grades).map(([side, value]) =>
            <p key={side}>{side === 'right' ? (hi ? 'दायीं आँख' : 'Right eye') : (hi ? 'बायीं आँख' : 'Left eye')} · {hi ? 'डॉक्टर ग्रेड' : 'Doctor grade'} {value}</p>)}
          {report.doctor_grade != null && <p className="scan-doctor-grade">{hi ? 'डॉक्टर ग्रेड' : 'Doctor grade'} <b>{report.doctor_grade} · {hi ? GRADE_NAMES_HI[report.doctor_grade] : report.doctor_grade_label}</b></p>}
          {report.doctor_note && <blockquote>{report.doctor_note}</blockquote>}
        </article>
      </section>

      <section className="scan-model-card">
        <div><span>{hi ? 'सत्यापन' : 'AUTHENTICITY'}</span><h2>Cryptographically verified</h2><p>{hi ? 'यह लिंक NetraScreen द्वारा हस्ताक्षरित है। बदला हुआ रिपोर्ट लिंक सत्यापन में विफल होगा।' : 'This link is signed by NetraScreen. Any altered report link fails verification.'}</p></div>
        <dl><div><dt>{hi ? 'मॉडल' : 'Model'}</dt><dd>{report.model_version ?? 'Not recorded'}</dd></div><div><dt>{hi ? 'अद्यतन' : 'Last updated'}</dt><dd>{formatDate(report.updated_at)}</dd></div></dl>
      </section>

      <div className="scan-report-actions">
        <a
          className="scan-primary-action"
          href={api.public.pdfUrl(token)}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={hi ? 'सत्यापित PDF नई टैब में खोलें' : 'Open verified PDF in a new tab'}
        >
          {hi ? 'सत्यापित PDF खोलें / डाउनलोड करें' : 'Open / download verified PDF'} <span>↗</span>
        </a>
        <small style={{ display: 'block', margin: '12px auto 0', color: '#718783', fontSize: '9px', lineHeight: 1.5 }}>{hi ? 'PDF नई टैब में खुलेगी। इसे सहेजने के लिए ब्राउज़र का डाउनलोड या शेयर बटन चुनें।' : 'The PDF opens in a new tab. Use your browser\'s download or share option to save it.'}</small>
        <p>{hi ? 'स्क्रीनिंग सहायता उपकरण। निदान नहीं। अंतिम निर्णय डॉक्टर लेते हैं।' : 'Screening support tool. Not a diagnosis. The doctor makes the final decision.'}</p>
      </div>
    </main>
  );
}
