import { useEffect, useState } from 'react';
import { api, type ExerciseAssessment, type ExerciseRecommendations as RecommendationData } from '../api';
import { EXERCISE_FACTORS, hasUnavailableExerciseSelection } from '../exercise-context';

export function ExerciseRecommendations({caseId, grade, assessment, selected, disabled, onReviewChecks, onSelect, onInvalidSelection}: {
  caseId: string; grade: number | ''; assessment: ExerciseAssessment; selected: string; disabled: boolean;
  onReviewChecks: () => void; onSelect: (name: string, selected: boolean) => void;
  onInvalidSelection?: () => void;
}) {
  const [data, setData] = useState<RecommendationData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true); setError(''); setData(null);
    api.doc.exerciseOptions(caseId, {...(grade === '' ? {} : {doctor_grade: grade}), exercise_context: assessment})
      .then(result => {if (active) setData(result);})
      .catch(err => {if (active) setError(err instanceof Error ? err.message : 'Exercise list unavailable.');})
      .finally(() => {if (active) setLoading(false);});
    return () => {active = false;};
  }, [caseId, grade, assessment, retry]);
  const chosen = new Set(selected.split(',').map(value => value.trim().toLowerCase()));
  useEffect(() => {
    if ((!data && !error) || !onInvalidSelection || !selected.trim()) return;
    if (error || hasUnavailableExerciseSelection(selected, data?.options ?? [])) {
      onInvalidSelection();
    }
  }, [data, error, selected, onInvalidSelection]);
  const available = data && !data.hold_reasons.length && !data.missing_information.length
    ? data.options.filter(option => option.selectable) : [];
  const missing = data?.missing_information ?? [];
  const barriers = new Map<string, string[]>();
  for (const option of data?.options ?? []) {
    if (option.selectable) continue;
    for (const reason of new Set(option.barriers)) {
      if (!data?.hold_reasons.includes(reason)) barriers.set(reason, [...(barriers.get(reason) ?? []), option.title]);
    }
  }
  return <section className="exercise-recommendations" aria-label="Patient-specific exercise candidates">
    {loading && <p role="status">Updating exercise candidates…</p>}
    {error && <div role="alert"><p>{error}</p><button type="button" className="button" onClick={() => setRetry(value => value + 1)}>Retry exercise list</button></div>}
    {!loading && !error && data && <>
      <strong>{available.length ? 'Select activities to approve' : 'No exercise cleared'}</strong>
      {available.length ? <p>Leave all activities unchecked to withhold approval.</p> : <>
        {!!missing.length && <p>{missing.length} safety {missing.length === 1 ? 'check remains' : 'checks remain'}. You can save this review without approving exercise.</p>}
        {missing.includes('patient_age') && <p>Verify the patient’s age in the record.</p>}
        {missing.includes('retinal_grade') && <p>Confirm the eye grade in step 1.</p>}
        {!missing.length && !data.hold_reasons.length && <p>No activities meet the current safety criteria.</p>}
        <button type="button" className="button" onClick={onReviewChecks}>Review safety checks</button>
      </>}
      {data.hold_reasons.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
      {data.warnings.map(warning => <p className="exercise-warning" key={warning}>{warning}</p>)}

      <div className="exercise-candidate-grid">{available.map(option => <article key={option.id} className={`exercise-candidate ${option.status}`}>
        <label className="care-plan-approval">
          <input type="checkbox" aria-label={`Select ${option.title}`} checked={chosen.has(option.name.toLowerCase())}
            disabled={disabled || !option.selectable} onChange={event => onSelect(option.name, event.target.checked)} />
          <span><strong>{option.title}</strong><small>{option.category}</small></span>
        </label>
        {(option.reasons.length > 0 || option.barriers.length > 0) && <details className="exercise-candidate-details">
          <summary>Why this activity?</summary>
          {option.reasons.map(reason => <p key={reason}>{reason}</p>)}
          {option.barriers.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
        </details>}
      </article>)}</div>
      {!missing.length && barriers.size > 0 && <details className="exercise-factors">
        <summary>Additional checks for specific activities</summary>
        {Array.from(barriers, ([reason, titles]) => <div className="activity-barrier" key={reason}>
          <strong>{titles.join(', ')}</strong>
          <p>{reason}</p>
        </div>)}
      </details>}
      <details className="exercise-factors"><summary>Safety rules and sources</summary>
        <p>Age {data.age ?? 'unknown'} · Eye safety grade {data.effective_grade ?? 'unknown'}</p>
        <small className="exercise-source-links">{data.sources.map(source => <a key={source.id} href={source.url} target="_blank" rel="noreferrer">{source.title}</a>)}
          Candidate matching is a conservative rule set; no duration, repetitions or step goal is assigned.</small>
      </details>
    </>}
  </section>;
}


export function ActivityChecks({assessment, disabled, onAssessment}: {
  assessment: ExerciseAssessment;
  disabled: boolean;
  onAssessment: (next: ExerciseAssessment) => void;
}) {
  const checked = EXERCISE_FACTORS.filter(({key}) => assessment[key] && assessment[key] !== 'unknown').length;
  return <details id="activity-checks" className="review-collapsible exercise-factors">
    <summary>Exercise safety checks · {checked} of {EXERCISE_FACTORS.length} recorded
      <small>Complete before generating a plan if you intend to approve exercise.</small>
    </summary>
    <p className="review-helper">Leave unknown items unassessed. Changes reset activity choices and require a fresh draft.</p>
    {['Movement and balance', 'Feet, heart and kidneys', 'Blood pressure, blood sugar and eyes'].map((group, index) =>
      <fieldset key={group} className="check-group"><legend>{group}</legend>
        <div className="exercise-factor-grid">{EXERCISE_FACTORS.slice(index * 3, index * 3 + 3).map(factor =>
          <label className="dash-label" key={factor.key}>
            <span>{factor.label}</span>
            <select aria-label={factor.label} disabled={disabled} value={assessment[factor.key] ?? 'unknown'}
              onChange={event => onAssessment({...assessment, [factor.key]: event.target.value})}>
              <option value="unknown">Not yet assessed</option>
              {factor.options.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </select>
          </label>)}</div>
      </fieldset>)}
  </details>;
}
