import { useEffect, useState } from 'react';
import { DraftSources, draftOrigin } from './DraftSources';
import { api, type Case, type SavedCarePlan as PlanRecord } from '../api';
import { EXERCISE_FACTORS } from '../exercise-context';
import { formatDate, GRADE_LABELS } from '../dash-utils';

const PLAN_FIELDS = [
  ['clinical_findings', 'Your eye screening result'], ['follow_up_date', 'Follow-up date'],
  ['follow_up_interval', 'Follow-up interval'], ['referral_instructions', 'Referral instructions'],
  ['activity_clearance', 'Activity clearance'], ['approved_activities', 'Approved activities'],
  ['activity_restrictions', 'Exercises to avoid'], ['step_goal', 'Patient-specific step goal'],
  ['glucose_instructions', 'Checking your blood sugar'], ['glucose_targets', 'Glucose targets'],
  ['nutrition_guidance', 'What to eat and drink'], ['precautions', 'Before you start'],
  ['prescription', 'Entered prescription'], ['medication_schedule', 'Medication reminder schedule'],
] as const;

function display(value: unknown): string {
  if (value == null || value === '' || Array.isArray(value) && !value.length) return 'Not recorded';
  if (Array.isArray(value)) return value.map(display).join(', ');
  if (typeof value === 'object') return Object.entries(value).map(([key, item]) => `${key.replaceAll('_', ' ')}: ${display(item)}`).join('\n');
  return String(value);
}

export function SavedCarePlan({c}: {c: Case}) {
  const [plans, setPlans] = useState<PlanRecord[]>(c.care_plan ? [c.care_plan] : []);
  const [version, setVersion] = useState<number | null>(c.care_plan?.version ?? null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setPlans(c.care_plan ? [c.care_plan] : []); setVersion(c.care_plan?.version ?? null);
    setLoading(true); setError('');
    api.doc.carePlanHistory(c.id).then(result => {
      if (!active) return;
      setPlans(result.plans); setVersion(result.plans[0]?.version ?? null);
    }).catch(err => {if (active) setError(err instanceof Error ? err.message : 'Saved reviews could not be loaded.');})
      .finally(() => {if (active) setLoading(false);});
    return () => {active = false;};
  }, [c.id, c.care_plan?.version, c.updated_at, retry]);
  const selected = plans.find(plan => plan.version === version);
  const latest = selected?.version === plans[0]?.version;
  const review = selected?.review_snapshot;
  const doctorNote = review?.doctor_note ?? (latest ? c.doctor_note : undefined);
  const referralNote = review?.referral_note ?? (latest ? c.referral_note : undefined);
  const grade = review?.doctor_grade ?? (latest ? c.doctor_grade : undefined);
  const assessment = selected?.exercise_assessment;
  return <section className="saved-care-plan" aria-label="Saved review and care plan">
    <div className="saved-plan-heading"><div><span className="saved-plan-eyebrow">DOCTOR-APPROVED RECORD</span>
      <h3>Saved review &amp; care plan</h3></div>
      {selected && <span className="saved-plan-badge">Version {selected.version}{latest ? ' · Latest' : ' · Previous'}</span>}
    </div>
    {loading && <p role="status">Loading saved reviews…</p>}
    {error && <div role="alert"><p>{error}</p><button type="button" className="button" onClick={() => setRetry(value => value + 1)}>Retry saved reviews</button></div>}
    {plans.length > 1 && <label className="dash-label">View saved version
      <select aria-label="View saved version" value={version ?? ''} onChange={event => setVersion(Number(event.target.value))}>
        {plans.map(plan => <option key={plan.version} value={plan.version}>Version {plan.version} · {formatDate(plan.approved_at || plan.created_at)} · {plan.author_name || 'Doctor'}</option>)}
      </select>
    </label>}
    {!loading && !error && !selected && <p>No saved care plan was recorded for this case. Existing clinical and referral notes are shown below.</p>}
    {selected && <>
      <p className="saved-plan-meta">Saved by {selected.author_name || c.doctor_name || 'Doctor'} · {formatDate(selected.approved_at || selected.created_at)}</p>
      {!latest && <p className="saved-plan-previous" role="note">Viewing an earlier saved version. The latest approved plan remains active for the patient.</p>}
      {selected.suggestion?.generation_mode && <p>Draft prepared with {draftOrigin(selected.suggestion.generation_mode, selected.suggestion.provider_model)}. The doctor approved the final wording.</p>}
      <dl className="saved-plan-fields">
        <div><dt>Decision</dt><dd>{review?.decision ?? (latest ? c.status : 'Not captured in this older version')}</dd></div>
        <div><dt>Doctor grade</dt><dd>{grade == null ? 'Not captured in this older version' : `Grade ${grade} — ${GRADE_LABELS[grade] ?? ''}`}</dd></div>
        <div><dt>Clinical note</dt><dd>{display(doctorNote)}</dd></div>
        <div><dt>Referral note</dt><dd>{display(referralNote)}</dd></div>
        {latest && selected.reminder_dates?.length ? <div>
          <dt>Follow-up reminders · 9 AM patient local time</dt>
          <dd>{selected.reminder_dates.join(', ')} · Requires app sync and notification permission.</dd>
        </div> : null}
        {PLAN_FIELDS.filter(([key]) => display(selected.plan[key]) !== 'Not recorded' || key === 'activity_clearance').map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{key === 'activity_clearance'
          ? ({none: 'No exercise clearance', limited: 'Limited activity', approved: 'Approved as specified'}[String(selected.plan[key])] ?? 'Not assessed')
          : display(selected.plan[key])}
        </dd></div>)}
      </dl>
      {!review && !latest && <p className="saved-plan-meta">Historical notes and grades were not stored with this older plan; they cannot be reconstructed from the current case.</p>}
      {assessment && <details className="saved-plan-details"><summary>Recorded exercise assessments</summary>
        <dl className="saved-plan-fields">{EXERCISE_FACTORS.map(factor => <div key={factor.key}><dt>{factor.label}</dt><dd>{factor.options.find(([value]) => value === assessment[factor.key])?.[1] ?? 'Not yet assessed'}</dd></div>)}</dl>
      </details>}
      {selected.suggestion?.sources?.length ? <details className="saved-plan-details"><summary>Draft sources and evidence</summary>
        {PLAN_FIELDS.map(([key,label]) => selected.suggestion?.field_citations?.[key]?.length ? <div key={key}><b>{label}</b>
          {selected.suggestion && !!selected.plan[key] && <DraftSources field={key} record={selected.suggestion}
            mode={selected.suggestion.generation_mode} edited={!!selected.suggestion.edits?.[key]} />}
        </div> : null)}
        <strong>All passages including background material</strong>
        {selected.suggestion.sources.map((source, index) => <div className="saved-plan-source" key={`${source.id}-${index}`}>
          {/^https?:\/\//.test(source.url) ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : <strong>{source.title}</strong>}
          {source.excerpt && <p>{source.excerpt}</p>}
        </div>)}
      </details> : null}
      {selected.suggestion?.edits && Object.keys(selected.suggestion.edits).length > 0 && <details className="saved-plan-details"><summary>Doctor edits to the assisted draft</summary>
        {Object.entries(selected.suggestion.edits).map(([key, edit]) => <div className="saved-plan-source" key={key}><strong>{key.replaceAll('_', ' ')}</strong>
          <p>Draft: {display(edit.suggested)}</p><p>Approved: {display(edit.approved)}</p></div>)}
      </details>}
    </>}
  </section>;
}
