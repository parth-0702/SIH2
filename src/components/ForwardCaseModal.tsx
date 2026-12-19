import { useEffect, useState } from 'react';
import { api, ApiError, type Case, type ForwardDoctorOption, type ForwardOptionsResponse } from '../api';
import { urgencyBadge } from '../dash-utils';
import { useI18n } from '../i18n/I18nContext';
import { LogoLoader } from './LogoLoader';

interface Props {
  caseItem: Case;
  onClose: () => void;
  onSuccess: (updated: Case, doctorName: string) => void;
}

export default function ForwardCaseModal({ caseItem, onClose, onSuccess }: Props) {
  const { t, lang, gradeLabel } = useI18n();
  const [options, setOptions] = useState<ForwardOptionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');

  const loadOptions = () => {
    setLoading(true);
    setLoadError('');
    setSelectedId(null);
    api.hw.forwardOptions(caseItem.id)
      .then((data) => {
        setOptions(data);
        const recommended = data.doctors.find((d) => d.is_recommended);
        if (recommended) setSelectedId(recommended.doctor_id);
      })
      .catch((err: unknown) => {
        setLoadError(lang === 'en' && err instanceof ApiError ? err.message : t.forwardLoadError);
        setOptions(null);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadOptions();
  }, [caseItem.id]);

  const confirm = async () => {
    if (selectedId == null || submitting) return;
    setSubmitting(true);
    setSubmitError('');
    try {
      const updated = await api.hw.forward(caseItem.id, {
        doctor_id: selectedId,
        reason: reason.trim() || undefined,
      });
      const doctorName = options?.doctors.find((d) => d.doctor_id === selectedId)?.name
        || updated.doctor_name
        || '—';
      onSuccess(updated, doctorName);
    } catch (err: unknown) {
      setSubmitError(lang === 'en' && err instanceof ApiError ? err.message : t.forwardFailed);
    } finally {
      setSubmitting(false);
    }
  };

  const grade = caseItem.ai_grade ?? 0;

  return (
    <div className="modal-overlay forward-overlay" onClick={(e) => { if (e.target === e.currentTarget && !submitting) onClose(); }}>
      <div className="modal-card forward-modal" role="dialog" aria-modal="true" aria-label={t.forwardAria}>
        <div className="modal-header">
          <div>
            <h2 className="modal-title">{t.forwardTitle}</h2>
            <div className="modal-meta">{t.forwardSubtitle}</div>
          </div>
          <button type="button" className="modal-close" onClick={onClose} disabled={submitting} aria-label={t.close}>✕</button>
        </div>

        <div className="forward-summary">
          <div>
            <span className="micro">{t.forwardPatient}</span>
            <strong>{caseItem.patient_name}</strong>
            <small>{t.casePrefix} {caseItem.id.slice(0, 8)} · {caseItem.patient_place}</small>
          </div>
          <div>
            <span className="micro">{t.forwardAiGrade}</span>
            <strong>{t.gradeWord(caseItem.ai_grade ?? '—')} · {gradeLabel(grade)}</strong>
            {urgencyBadge(caseItem.urgent)}
          </div>
        </div>

        {options?.location_missing && (
          <p className="forward-notice" role="status">
            {t.forwardLocationMissing}
          </p>
        )}

        <div className="forward-body">
          {loading && <LogoLoader label={t.forwardLoading} />}
          {!loading && loadError && (
            <div className="forward-error-block">
              <p role="alert">{loadError}</p>
              <button type="button" className="button" onClick={loadOptions}>{t.retry}</button>
            </div>
          )}
          {!loading && !loadError && options && (
            <ul className="forward-doctor-list" role="radiogroup" aria-label={t.assignedDoctor}>
              {options.doctors.map((doctor: ForwardDoctorOption) => {
                const disabled = doctor.is_current;
                const selected = selectedId === doctor.doctor_id;
                return (
                  <li key={doctor.doctor_id}>
                    <label
                      className={[
                        'forward-doctor-row',
                        doctor.is_recommended ? 'is-recommended' : '',
                        selected ? 'is-selected' : '',
                        disabled ? 'is-disabled' : '',
                      ].filter(Boolean).join(' ')}
                    >
                      <input
                        type="radio"
                        name="forward-doctor"
                        value={doctor.doctor_id}
                        checked={selected}
                        disabled={disabled || submitting}
                        onChange={() => setSelectedId(doctor.doctor_id)}
                      />
                      <div className="forward-doctor-main">
                        <div className="forward-doctor-top">
                          <strong>{doctor.name}</strong>
                          {doctor.is_recommended && <span className="badge badge-recommended">{t.forwardRecommended}</span>}
                          {doctor.is_current && <span className="badge badge-current">{t.forwardCurrent}</span>}
                          {doctor.is_at_capacity && !doctor.is_current && <span className="badge badge-busy">{t.forwardBusy}</span>}
                        </div>
                        <span className="forward-doctor-hospital">{doctor.hospital || doctor.place_name || '—'}</span>
                        <div className="forward-doctor-meta">
                          <span>
                            {doctor.distance_km == null
                              ? t.forwardDistanceUnavailable
                              : t.forwardDistanceKm(doctor.distance_km.toFixed(1))}
                          </span>
                          <span>{t.forwardPendingCount(doctor.pending_cases)}</span>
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
          {t.forwardReasonLabel}
          <textarea
            value={reason}
            maxLength={300}
            rows={3}
            disabled={submitting}
            placeholder={t.forwardReasonPlaceholder}
            onChange={(e) => setReason(e.target.value)}
          />
          <small>{reason.length}/300</small>
        </label>

        {submitError && <p className="forward-submit-error" role="alert">{submitError}</p>}

        <div className="modal-actions forward-actions">
          <button type="button" className="button" onClick={onClose} disabled={submitting}>{t.cancel}</button>
          <button
            type="button"
            className="button primary"
            onClick={confirm}
            disabled={selectedId == null || submitting || loading || Boolean(loadError)}
          >
            {submitting ? t.forwardConfirming : t.forwardConfirmBtn}
          </button>
        </div>
      </div>
    </div>
  );
}
