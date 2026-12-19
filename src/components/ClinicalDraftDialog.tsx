import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import type { AiDraftOption, AiDraftResponse } from '../api';
import { CarePlanDraftTable } from './CarePlanDraftTable';
import { CarePlanEvidenceTable } from './CarePlanEvidenceTable';
import { DRAFT_SECTIONS } from '../clinical-draft';
import { DraftSources, draftOrigin } from './DraftSources';

export function ClinicalDraftDialog({draft, onApply, onClose, aiStatus, onViewAI}: {
  aiStatus?: string;
  onViewAI?: () => void;
  draft: AiDraftResponse;
  onApply: (option: AiDraftOption) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return createPortal(<div className="clinical-workspace">
    <dialog className="clinical-draft-dialog clinical-draft-dialog-wide" ref={dialog} aria-labelledby="clinical-draft-title"
      onCancel={event => {event.preventDefault(); onClose();}}>
      <div className="clinical-draft-heading">
        <div><span className="clinical-draft-eyebrow">DOCTOR WORKSPACE · DRAFT ONLY</span>
          <h2 id="clinical-draft-title">Choose a care-plan draft</h2>
          <p>Compare the options, choose one, then edit and approve it on the review page.</p></div>
        <button className="button" type="button" onClick={onClose} aria-label="Close care options">Close ✕</button>
      </div>
      <div className="clinical-draft-content">
        <div className="clinical-draft-notice" role="status">
          <strong>Viewing {draftOrigin(draft.generation_mode, draft.provider_model)}</strong>
          <p>{draft.notice}</p>
          <p>The screening grade comes from the retinal image model. The doctor enters a separate grade.
            Netra-Screen uses the higher available grade for its activity safety rules.
            Missing means the information was unavailable for this draft.</p>
        </div>
        {aiStatus && <p role="status">{aiStatus}</p>}
        {onViewAI && <button type="button" className="button primary" onClick={onViewAI}>View personalized AI drafts</button>}
        <div className={`clinical-draft-audit risk-${draft.safety_audit.retinal_strain_risk_level.toLowerCase()}`} role="note">
          <strong>Retinal strain risk: {draft.safety_audit.retinal_strain_risk_level}</strong>
          {draft.safety_audit.contraindications_flagged.map(text => <p key={text}>{text}</p>)}
          {draft.safety_audit.grade_disagreement ? <p><strong>Screening and doctor grades disagree.</strong> The higher recorded grade is used for the conservative safety guard.</p> : null}
          <p>Missing or unverified: {draft.safety_audit.missing_vital_information.length
            ? draft.safety_audit.missing_vital_information.join(', ').replaceAll('_', ' ') : 'none recorded; clinician verification still required'}.</p>
          <small>Safety grade {draft.safety_audit.effective_grade ?? 'unknown'} · Netra-Screen policy.
            This risk label does not grant exercise clearance.</small>
        </div>
        <p className="dash-alert">Applying a draft replaces the five answers below and resets activity clearance.
          Existing follow-up, referral and medicine entries are kept.
          {draft.exercise_recommendations?.missing_information?.length > 0 &&
            ` Complete the ${draft.exercise_recommendations.missing_information.length} missing activity checks in step 3 before selecting an exercise.`}
        </p>
        <div className="clinical-draft-stack">
          {draft.options.map((option, index) => {
            const evidenceId = `care-plan-evidence-${option.id}`;
            return (
              <article className="clinical-draft-option clinical-draft-option-wide" key={option.id}>
                <div className="clinical-draft-option-intro">
                  <div>
                    <span className="clinical-draft-eyebrow">OPTION {String.fromCharCode(65 + index)}</span>
                    <h3>{option.title}</h3>
                    <p>{option.emphasis}</p>
                    <span className="clinical-draft-badge">{option.safety_status}</span>
                  </div>
                  <button type="button" className="button primary" onClick={() => onApply(option)}>Use this draft</button>
                </div>
                <dl className="clinical-draft-answers">
                  {DRAFT_SECTIONS.map(([key, label]) => {
                    return <div key={key}>
                      <dt>{label}</dt>
                      <dd>{String(option.plan[key] || 'Doctor input required')}
                        <DraftSources field={key} record={option} mode={draft.generation_mode} />
                      </dd>
                    </div>;
                  })}
                </dl>
                {option.personalization && <details>
                  <summary>Why this fits the recorded patient details</summary>
                  <dl>{Object.entries(option.personalization ?? {}).map(([key, reason]) => <div key={key}>
                    <dt><strong>{key.replaceAll('_', ' ')}</strong></dt><dd>{reason}</dd>
                  </div>)}</dl>
                </details>}
                <details>
                  <summary>Inspect complete draft</summary>
                  <CarePlanDraftTable option={option} draft={draft} evidenceTableId={evidenceId} />
                </details>
                <details className="clinical-draft-evidence">
                  <summary>All retrieved passages · {option.sources.length} · Includes background material</summary>
                  <CarePlanEvidenceTable sources={option.sources} tableId={evidenceId} />
                </details>
              </article>
            );
          })}
        </div>
        <details className="clinical-draft-policy">
          <summary>Evidence collection and safety policy</summary>
          <p>{draft.policy.title}: {draft.policy.text}</p>
          <small>Collection {draft.collection_version.slice(0, 16)} · review due {draft.review_due} · retrieval: {draft.retrieval_engine.replaceAll('_', ' ')} · generation: {draft.generation_mode.replaceAll('_', ' ')}</small>
          <p>Policy is a Netra-Screen product constraint; it is not a verbatim guideline quotation. Drafts are not shared with patients.</p>
        </details>
      </div>
    </dialog>
  </div>, document.body);
}
