import { useState, type FormEvent } from 'react';
import { api, type Case } from '../api';
import { GRADE_LABELS } from '../dash-utils';
import { LogoLoader } from './LogoLoader';

interface Props {
  c: Case;
  onClose: () => void;
  onDone: (updated: Case) => void;
}

export default function DoctorReviewPanel({ c, onClose, onDone }: Props) {
  const hasRealModelOutput = c.model_mode === 'trained';
  const [action, setAction] = useState<'review' | 'refer'>('review');
  const [doctorGrade, setDoctorGrade] = useState<number | ''>(c.ai_grade ?? '');
  const [note, setNote] = useState('');
  const [referralNote, setReferralNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (action === 'refer' && !referralNote.trim()) {
      setError('Referral note is required when referring a case.'); return;
    }
    setBusy(true);
    try {
      const updated = await api.doc.review(c.id, {
        action,
        doctor_grade: doctorGrade === '' ? c.ai_grade : doctorGrade,
        doctor_note: note,
        referral_note: referralNote,
      });
      onDone(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Review failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      {busy && <LogoLoader fullscreen label="Saving the clinical review…" />}
      <div className="modal-card review-modal" role="dialog" aria-modal="true">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">Review: {c.patient_name}</h2>
            <p className="modal-meta">{hasRealModelOutput ? 'AI screening grade' : 'Placeholder grade'}: {c.ai_grade} — {GRADE_LABELS[c.ai_grade ?? 0]} · {hasRealModelOutput ? 'Uncalibrated model' : 'Dummy'} confidence: {((c.ai_confidence ?? 0) * 100).toFixed(1)}%</p>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <form className="review-form" onSubmit={handleSubmit} >
          {/* Grade */}
          <label className="dash-label">
            Doctor grade (independently assess, then confirm or override)
            <select required value={doctorGrade} onChange={e => setDoctorGrade(e.target.value === '' ? '' : Number(e.target.value))}>
              
              {[0,1,2,3,4].map(g => (
                <option key={g} value={g}>Grade {g} — {GRADE_LABELS[g]}</option>
              ))}
            </select>
          </label>

          {/* Clinical note */}
          <label className="dash-label">
            Clinical Note
            <textarea rows={4} value={note} onChange={e => setNote(e.target.value)}
              placeholder="Observations, recommendations, follow-up instructions…" />
          </label>

          {/* Action */}
          <fieldset className="action-fieldset">
            <legend>Decision</legend>
            <div className="action-radio-group">
              <label className={`action-radio ${action === 'review' ? 'action-radio-selected' : ''}`}>
                <input type="radio" name="action" value="review" checked={action === 'review'}
                  onChange={() => setAction('review')} />
                <span>✓ Mark as Reviewed</span>
              </label>
              <label className={`action-radio ${action === 'refer' ? 'action-radio-selected action-radio-refer' : ''}`}>
                <input type="radio" name="action" value="refer" checked={action === 'refer'}
                  onChange={() => setAction('refer')} />
                <span>↗ Refer Patient</span>
              </label>
            </div>
          </fieldset>

          {action === 'refer' && (
            <label className="dash-label">
              Referral Note *
              <textarea rows={3} value={referralNote} onChange={e => setReferralNote(e.target.value)}
                placeholder="Where to refer, reason, urgency level…" required />
            </label>
          )}

          {/* Call patient */}
          {c.urgent && (
            <a href={`tel:${c.patient_mobile}`} className="call-btn-large">
              📞 Call Patient (URGENT): {c.patient_mobile}
            </a>
          )}

          {error && <p className="dash-error" role="alert">{error}</p>}

          <div className="modal-actions">
            <button type="button" className="button" onClick={onClose} disabled={busy}>Cancel</button>
            <button type="submit" className="button primary" id="doc-submit-review" disabled={busy}>
              {busy ? 'Saving…' : action === 'refer' ? 'Save & Refer ↗' : 'Save Review ✓'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
