import { useEffect, useState } from 'react';
import {
  api, ApiError, type Case, type ForwardDoctorOption,
  type TransferOptionsResponse, type TransferReasonType, type TransferRequestSummary,
} from '../api';
import { GRADE_LABELS, urgencyBadge } from '../dash-utils';
import { LogoLoader } from './LogoLoader';

const REASON_LABELS: Record<TransferReasonType, string> = {
  second_opinion: 'Second opinion',
  specialist_needed: 'Specialist needed',
  overloaded: 'Overloaded / capacity',
  unavailable: 'Unavailable',
};

interface Props {
  caseItem: Case;
  onClose: () => void;
  onRequested: (request: TransferRequestSummary) => void;
}

export default function TransferCaseModal({ caseItem, onClose, onRequested }: Props) {
  const [options, setOptions] = useState<TransferOptionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [reasonType, setReasonType] = useState<TransferReasonType | ''>('');
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');

  const loadOptions = () => {
    setLoading(true);
    setLoadError('');
    setSelectedId(null);
    api.doc.transferOptions(caseItem.id)
      .then((data) => {
        setOptions(data);
        const recommended = data.doctors.find((d) => d.is_recommended);
        if (recommended) setSelectedId(recommended.doctor_id);
      })
      .catch((err: unknown) => {
        setLoadError(err instanceof ApiError ? err.message : 'Could not load doctors.');
        setOptions(null);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => { loadOptions(); }, [caseItem.id]);

  const confirm = async () => {
    if (selectedId == null || !reasonType || submitting) return;
    setSubmitting(true);
    setSubmitError('');
    try {
      const created = await api.doc.createTransferRequest(caseItem.id, {
        doctor_id: selectedId,
        reason_type: reasonType,
        note: note.trim() || undefined,
      });
      onRequested(created);
    } catch (err: unknown) {
      setSubmitError(err instanceof ApiError ? err.message : 'Transfer request failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const grade = caseItem.ai_grade ?? 0;

  return (
    <div className="modal-overlay forward-overlay" onClick={(e) => { if (e.target === e.currentTarget && !submitting) onClose(); }}>
      <div className="modal-card forward-modal" role="dialog" aria-modal="true" aria-label="Transfer case to another doctor">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">Transfer to doctor</h2>
            <div className="modal-meta">Case stays with you until the other doctor accepts</div>
          </div>
          <button className="modal-close" onClick={onClose} disabled={submitting} aria-label="Close">✕</button>
        </div>

        <div className="forward-summary">
          <div>
            <span className="micro">Patient</span>
            <strong>{caseItem.patient_name}</strong>
            <small>Case {caseItem.id.slice(0, 8)} · {caseItem.patient_place}</small>
          </div>
          <div>
            <span className="micro">AI grade</span>
            <strong>Grade {caseItem.ai_grade ?? '—'} · {GRADE_LABELS[grade] ?? '—'}</strong>
            {urgencyBadge(caseItem.urgent)}
          </div>
        </div>

        {options?.location_missing && (
          <p className="forward-notice" role="status">
            Patient location missing — distance unavailable. Doctors are listed alphabetically with no recommendation.
          </p>
        )}

        <div className="forward-body">
          {loading && <LogoLoader label="Loading transfer options…" />}
          {!loading && loadError && (
            <div className="forward-error-block">
              <p role="alert">{loadError}</p>
              <button type="button" className="button" onClick={loadOptions}>Retry</button>
            </div>
          )}
          {!loading && !loadError && options && (
            <ul className="forward-doctor-list" role="radiogroup" aria-label="Doctors">
              {options.doctors.map((doctor: ForwardDoctorOption) => {
                const selected = selectedId === doctor.doctor_id;
                return (
                  <li key={doctor.doctor_id}>
                    <label className={[
                      'forward-doctor-row',
                      doctor.is_recommended ? 'is-recommended' : '',
                      selected ? 'is-selected' : '',
                    ].filter(Boolean).join(' ')}>
                      <input
                        type="radio"
                        name="transfer-doctor"
                        value={doctor.doctor_id}
                        checked={selected}
                        disabled={submitting}
                        onChange={() => setSelectedId(doctor.doctor_id)}
                      />
                      <div className="forward-doctor-main">
                        <div className="forward-doctor-top">
                          <strong>{doctor.name}</strong>
                          {doctor.is_recommended && <span className="badge badge-recommended">Recommended · Nearest</span>}
                          {doctor.is_at_capacity && <span className="badge badge-busy">Busy</span>}
                        </div>
                        <span className="forward-doctor-hospital">{doctor.hospital || doctor.place_name || '—'}</span>
                        <div className="forward-doctor-meta">
                          <span>
                            {doctor.distance_km == null
                              ? 'Distance unavailable'
                              : `${doctor.distance_km.toFixed(1)} km from patient`}
                          </span>
                          <span>{doctor.pending_cases} pending</span>
                        </div>
                      </div>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <label className="forward-reason">
          Reason type *
          <select
            value={reasonType}
            disabled={submitting}
            onChange={(e) => setReasonType(e.target.value as TransferReasonType | '')}
            required
          >
            <option value="">Select a reason</option>
            {(options?.reason_types || Object.keys(REASON_LABELS) as TransferReasonType[]).map((key) => (
              <option key={key} value={key}>{REASON_LABELS[key]}</option>
            ))}
          </select>
        </label>

        <label className="forward-reason">
          Note (optional)
          <textarea
            value={note}
            maxLength={300}
            rows={3}
            disabled={submitting}
            placeholder="Clinical context for the receiving doctor…"
            onChange={(e) => setNote(e.target.value)}
          />
          <small>{note.length}/300</small>
        </label>

        {submitError && <p className="forward-submit-error" role="alert">{submitError}</p>}

        <div className="modal-actions forward-actions">
          <button type="button" className="button" onClick={onClose} disabled={submitting}>Cancel</button>
          <button
            type="button"
            className="button primary"
            onClick={confirm}
            disabled={selectedId == null || !reasonType || submitting || loading || Boolean(loadError)}
          >
            {submitting ? 'Sending…' : 'Send transfer request'}
          </button>
        </div>
      </div>
    </div>
  );
}

export { REASON_LABELS };
