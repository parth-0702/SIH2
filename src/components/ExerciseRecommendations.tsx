import { useEffect, useState } from 'react';
import { api, type ExerciseAssessment, type ExerciseRecommendations as RecommendationData } from '../api';
import { EXERCISE_FACTORS, hasUnavailableExerciseSelection } from '../exercise-context';

export function ExerciseRecommendations({caseId, grade, assessment, selected, disabled, onAssessment, onSelect, onInvalidSelection}: {
  caseId: string; grade: number | ''; assessment: ExerciseAssessment; selected: string; disabled: boolean;
  onAssessment: (value: ExerciseAssessment) => void; onSelect: (name: string, selected: boolean) => void;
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
  return <section className="exercise-recommendations" aria-label="Patient-specific exercise candidates">
    <div className="exercise-heading"><div><strong>Exercise candidates for this patient</strong>
      <p>Age: {data?.age ?? 'not recorded'} · Safety grade: {data?.effective_grade ?? 'not recorded'}</p></div>
      <span className="exercise-review-badge">Doctor assessment required</span></div>
    <p>Complete the clinical factors before selecting an activity. The doctor sets final clearance separately.</p>
    <details className="exercise-factors">
      <summary>Assess clinical factors · {data?.missing_information.length ?? 0} missing</summary>
      <div className="care-suggest-row">
        <p>Changing a factor clears selections for reassessment.</p>
        <button type="button" className="button" disabled={disabled}
          onClick={() => onAssessment(Object.fromEntries(EXERCISE_FACTORS.map(f => [f.key, f.options[0][0]])))}>
          Mark all routine checks stable
        </button>
      </div>
      <div className="exercise-factor-grid">{EXERCISE_FACTORS.map(factor => <label className="dash-label" key={factor.key}>
        <span>{factor.label}</span>
        <select aria-label={factor.label} disabled={disabled} value={assessment[factor.key] ?? 'unknown'}
          onChange={event => onAssessment({...assessment, [factor.key]: event.target.value})}>
          <option value="unknown">Not yet assessed</option>
          {factor.options.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
        </select>
      </label>)}</div>
    </details>
    {loading && <p role="status">Updating exercise candidates…</p>}
    {error && <div role="alert"><p>{error}</p><button type="button" className="button" onClick={() => setRetry(value => value + 1)}>Retry exercise list</button></div>}
    {!loading && !error && data && <>
      {data.hold_reasons.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
      {data.warnings.map(warning => <p className="exercise-warning" key={warning}>{warning}</p>)}
      {data.missing_information.length > 0 && <p className="exercise-warning">No activity is cleared while required assessments are missing.</p>}
      {!data.options.some(option => option.selectable) && <p>No activities are selectable yet. Open “Assess clinical factors” above.</p>}
      <div className="exercise-candidate-grid">{data.options.filter(option => option.selectable).map(option => <article key={option.id} className={`exercise-candidate ${option.status}`}>
        <label className="care-plan-approval">
          <input type="checkbox" aria-label={`Select ${option.title}`} checked={chosen.has(option.name.toLowerCase())}
            disabled={disabled || !option.selectable} onChange={event => onSelect(option.name, event.target.checked)} />
          <span><strong>{option.title}</strong><small>{option.category} · {option.status === 'candidate' ? 'Available for doctor selection' : option.status === 'withheld' ? 'Withheld for reassessment' : 'Assessment needed'}</small></span>
        </label>
        {(option.reasons.length > 0 || option.barriers.length > 0) && <details className="exercise-candidate-details">
          <summary>Why this activity?</summary>
          {option.reasons.map(reason => <p key={reason}>{reason}</p>)}
          {option.barriers.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
        </details>}
      </article>)}</div>
      {data.options.some(option => !option.selectable) && <details className="exercise-factors">
        <summary>Why other activities are unavailable</summary>
        <div className="exercise-candidate-grid">{data.options.filter(option => !option.selectable).map(option => <article key={option.id} className={`exercise-candidate ${option.status}`}>
          <strong>{option.title}</strong>
          <p>{option.status === 'withheld' ? 'Withheld by safety policy' : 'Assessment needed'}</p>
          {option.barriers.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
        </article>)}</div>
      </details>}
      <details className="exercise-factors"><summary>Guideline sources</summary>
        <small className="exercise-source-links">{data.sources.map(source => <a key={source.id} href={source.url} target="_blank" rel="noreferrer">{source.title}</a>)}
          Candidate matching is a conservative rule set; no duration, repetitions or step goal is assigned.</small>
      </details>
    </>}
  </section>;
}
