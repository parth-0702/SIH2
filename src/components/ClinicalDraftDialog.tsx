import { useEffect, useRef, useState } from 'react';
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
  const [choice, setChoice] = useState('');
  const option = draft.options.find(item => item.id === choice) ?? draft.options[0];
  const audit = draft.safety_audit;
  const exercise = draft.exercise_recommendations;
  const eligible = exercise?.options.filter(item => item.selectable) ?? [];
  const evidenceId = 'draft-evidence';
  return createPortal(<div className="clinical-workspace">
    <dialog className="clinical-draft-dialog clinical-draft-dialog-wide" ref={dialog} aria-labelledby="clinical-draft-title"
      onCancel={event => {event.preventDefault(); onClose();}}>
      <div className="clinical-draft-heading">
        <div><span className="clinical-draft-eyebrow">DRAFT ONLY · {draftOrigin(draft.generation_mode, draft.provider_model)}</span>
          <h2 id="clinical-draft-title">Choose a care-plan draft</h2></div>
        <button className="button" type="button" onClick={onClose} aria-label="Close care options">Close</button>
      </div>
      <div className="clinical-draft-content">
        {aiStatus && <p role="status">{aiStatus}</p>}
        {onViewAI && <button type="button" className="button primary" onClick={onViewAI}>View personalized AI drafts</button>}
        <div className="plan-picker" role="group" aria-label="Draft focus">
          {draft.options.map(item => <button type="button" key={item.id} aria-pressed={option === item}
            onClick={() => setChoice(item.id)}>{({assessment: 'Eye review', nutrition: 'Food & sugar', activity: 'Activity'} as Record<string,string>)[item.id] || item.title}</button>)}
        </div>
        <div className={`clinical-draft-audit risk-${audit.retinal_strain_risk_level.toLowerCase()}`} role="note">
          <strong>Retinal strain risk: {audit.retinal_strain_risk_level}</strong> · Safety grade {audit.effective_grade ?? 'unknown'}
          {audit.grade_disagreement && <p><strong>Grades differ. Check the images. The higher grade sets the safety limits.</strong></p>}
          {exercise?.hold_reasons.map(reason => <p key={reason}>{reason}</p>)}
          <p>{eligible.length ? 'For doctor consideration only: ' + eligible.map(item => item.title).join(', ')
            : 'No exercise cleared. Review activity safety in step 3.'}</p>
          {!!audit.missing_vital_information.length && <details><summary>Verify {audit.missing_vital_information.length} missing details</summary>
            <p>{audit.missing_vital_information.join(', ').replaceAll('_', ' ')}</p></details>}
        </div>
        {option && <article className="clinical-draft-option clinical-draft-option-wide" key={option.id}>
          <dl className="clinical-draft-answers">
            {DRAFT_SECTIONS.map(([key, label]) => <div key={key}>
              <dt>{label}</dt><dd>{key === 'nutrition_guidance' && option.plan[key]
                ? String(option.plan[key]).split('\n').map((line, i) => {
                    const prefix = line.match(/^(Choose|Limit|Check first|Until then):/)?.[0];
                    return <span className="food-answer" key={i}>{prefix && <b>{prefix}</b>}{line.slice(prefix?.length ?? 0)}{i < String(option.plan[key]).split('\n').length - 1 ? '\n' : ''}</span>;
                  })
                : String(option.plan[key] || 'Doctor input required')}</dd>
            </div>)}
          </dl>
          <details className="clinical-draft-evidence">
            <summary>Sources &amp; reasoning · {option.sources.length} passages</summary>
            <p>{draft.notice}</p>
            {DRAFT_SECTIONS.map(([key, label]) => <div key={key}><b>{label}</b>
              <DraftSources field={key} record={option} mode={draft.generation_mode}/></div>)}
            {option.personalization && <ul>{Object.entries(option.personalization).map(([key, reason]) => <li key={key}>{reason}</li>)}</ul>}
            <details><summary>All retrieved passages and policy</summary>
              <p>{draft.policy.title} · {draft.policy.text}</p>
              <small>Collection {draft.collection_version.slice(0,16)} · Review due {draft.review_due} · {draft.retrieval_engine}</small>
              <CarePlanEvidenceTable sources={option.sources} tableId={evidenceId} />
              <CarePlanDraftTable option={option} draft={draft} evidenceTableId={evidenceId} />
            </details>
          </details>
          <div className="plan-apply"><small>Replaces these five answers and resets activity clearance. Keeps follow-up, referral and medicines.</small>
            <button type="button" className="button primary" onClick={() => onApply(option)}>Use this draft</button></div>
        </article>}
      </div>
    </dialog>
  </div>, document.body);
}
