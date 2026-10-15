import { useMemo, useState } from 'react';
import type { ClinicalEvidence } from '../api';
import {
  OVERRIDE_AUDIT_ONLY_NOTICE,
  OVERRIDE_BADGE_LABEL,
  type ExerciseRowDecision,
  type ExerciseSuggestion,
  type ExerciseSuggestionsBlock,
  canApproveDirectly,
  emptyDecision,
  requiresOverride,
  suggestionBadgeClass,
  uniquePrimarySuggestions,
  validateOverride,
} from '../exercise-suggestions';

function EvidenceCell({
  item,
  sourceIndex,
  evidenceTableId,
}: {
  item: ExerciseSuggestion;
  sourceIndex: Map<string, number>;
  evidenceTableId: string;
}) {
  const nums = item.citations
    .map(id => sourceIndex.get(id))
    .filter((n): n is number => typeof n === 'number');
  const label = item.evidence_label || 'No citation';
  const excerpts = item.citation_excerpts ?? [];
  if (!item.citations.length || label === 'No citation') {
    return <span className="care-plan-muted">No citation</span>;
  }
  return (
    <div className="exercise-sug-evidence">
      <span className={item.evidence_specific ? 'care-plan-cite-list' : 'care-plan-muted'}>
        {label}
        {nums.length ? (
          <>
            {' '}
            {nums.map(n => (
              <a
                key={`${item.exercise_id}-${n}`}
                className="care-plan-cite-link"
                href={`#${evidenceTableId}-row-${n}`}
                onClick={event => {
                  event.preventDefault();
                  document.getElementById(`${evidenceTableId}-row-${n}`)?.scrollIntoView({
                    behavior: 'smooth',
                    block: 'nearest',
                  });
                }}
              >
                [{n}]
              </a>
            ))}
          </>
        ) : null}
      </span>
      {excerpts[0]?.excerpt ? (
        <p className="exercise-sug-excerpt" role="note">
          “{excerpts[0].excerpt}”
        </p>
      ) : null}
    </div>
  );
}

function RowActions({
  item,
  decision,
  disabled,
  onChange,
}: {
  item: ExerciseSuggestion;
  decision: ExerciseRowDecision;
  disabled: boolean;
  onChange: (next: ExerciseRowDecision) => void;
}) {
  const overrideError = validateOverride(decision, item.status);
  const isBlocked = item.status === 'Not recommended';
  const showOverrideForm = decision.action === 'override';

  return (
    <div className="exercise-sug-actions">
      <div className="exercise-sug-action-row" role="group" aria-label={`Doctor action for ${item.title}`}>
        <button
          type="button"
          className={`button${decision.action === 'approve' ? ' primary' : ''}`}
          disabled={disabled || isBlocked}
          aria-pressed={decision.action === 'approve'}
          aria-label={`Approve ${item.title}`}
          onClick={() => onChange({
            ...decision,
            action: 'approve',
            overridden: false,
            reason: '',
            confirmed: false,
          })}
        >
          Approve
        </button>
        <button
          type="button"
          className={`button${decision.action === 'exclude' ? ' primary' : ''}`}
          disabled={disabled}
          aria-pressed={decision.action === 'exclude'}
          aria-label={`Exclude ${item.title}`}
          onClick={() => onChange({ ...emptyDecision(), action: 'exclude' })}
        >
          Exclude
        </button>
        {requiresOverride(item.status) ? (
          <button
            type="button"
            className={`button${decision.action === 'override' ? ' primary' : ''}`}
            disabled={disabled}
            aria-pressed={decision.action === 'override'}
            aria-label={`Override policy for ${item.title}`}
            onClick={() => onChange({
              ...decision,
              action: 'override',
              overridden: false,
            })}
          >
            Override
          </button>
        ) : null}
      </div>
      {decision.action === 'approve' && canApproveDirectly(item.status) ? (
        <label className="dash-label">
          Frequency / duration / notes (doctor free text)
          <textarea
            rows={2}
            aria-label={`Frequency notes for ${item.title}`}
            disabled={disabled}
            value={decision.frequencyNotes}
            onChange={e => onChange({ ...decision, frequencyNotes: e.target.value })}
            placeholder="No sets, reps, or targets are inferred — enter your prescription here."
          />
        </label>
      ) : null}
      {showOverrideForm ? (
        <div className="exercise-sug-override">
          {isBlocked ? (
            <p className="dash-alert exercise-sug-audit-notice" role="note">
              {OVERRIDE_AUDIT_ONLY_NOTICE}
            </p>
          ) : null}
          <label className="dash-label">
            Override reason (required)
            <textarea
              rows={2}
              aria-label={`Override reason for ${item.title}`}
              disabled={disabled}
              value={decision.reason}
              onChange={e => onChange({ ...decision, reason: e.target.value, overridden: false })}
              placeholder="Document clinical rationale (min 12 characters)"
            />
          </label>
          <label className="dash-label care-plan-approval">
            <input
              type="checkbox"
              checked={decision.confirmed}
              disabled={disabled}
              aria-label={`Confirm override for ${item.title}`}
              onChange={e => onChange({
                ...decision,
                confirmed: e.target.checked,
                overridden: e.target.checked && decision.reason.trim().length >= 12,
              })}
            />
            {isBlocked
              ? `I confirm this audit-only override. ${OVERRIDE_AUDIT_ONLY_NOTICE}`
              : 'I confirm this override of the exercise policy for this patient'}
          </label>
          {overrideError ? <p className="field-error" role="alert">{overrideError}</p> : null}
          {decision.overridden && isBlocked ? (
            <span className="badge badge-referred">{OVERRIDE_BADGE_LABEL}</span>
          ) : null}
          {decision.overridden && !isBlocked ? (
            <span className="badge badge-referred">Overridden</span>
          ) : null}
          {!isBlocked ? (
            <label className="dash-label">
              Frequency / duration / notes (doctor free text)
              <textarea
                rows={2}
                aria-label={`Frequency notes for ${item.title}`}
                disabled={disabled}
                value={decision.frequencyNotes}
                onChange={e => onChange({ ...decision, frequencyNotes: e.target.value })}
              />
            </label>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function RestrictedPanel({
  items,
  decisions,
  disabled,
  onDecision,
}: {
  items: ExerciseSuggestion[];
  decisions: Record<string, ExerciseRowDecision>;
  disabled: boolean;
  onDecision: (exerciseId: string, next: ExerciseRowDecision) => void;
}) {
  if (!items.length) return null;
  return (
    <section className="exercise-sug-restricted" aria-label="Not recommended by policy">
      <h4>Not recommended by policy</h4>
      <p className="queue-subtitle">
        Override is audit-only and never reaches the patient. {OVERRIDE_AUDIT_ONLY_NOTICE}
      </p>
      <ul className="exercise-sug-restricted-list">
        {items.map(item => {
          const decision = decisions[item.exercise_id] ?? emptyDecision();
          return (
            <li key={item.exercise_id}>
              <div className="exercise-sug-restricted-row">
                <div>
                  <strong>{item.title}</strong>
                  <span className="micro"> · {item.category} · {item.intensity}</span>
                  {' '}
                  <span className={suggestionBadgeClass(item.status)}>{item.status}</span>
                  {decision.overridden ? (
                    <> <span className="badge badge-referred">{OVERRIDE_BADGE_LABEL}</span></>
                  ) : null}
                  <p className="queue-subtitle">{item.rationale || item.reasons[0] || ''}</p>
                </div>
                <RowActions
                  item={item}
                  decision={decision}
                  disabled={disabled}
                  onChange={next => onDecision(item.exercise_id, next)}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function ExerciseSuggestionsTable({
  block,
  sources = [],
  evidenceTableId = 'care-plan-evidence',
  decisions,
  onDecision,
  disabled = false,
  loading = false,
  error = '',
}: {
  block: ExerciseSuggestionsBlock | null | undefined;
  sources?: ClinicalEvidence[];
  evidenceTableId?: string;
  decisions: Record<string, ExerciseRowDecision>;
  onDecision: (exerciseId: string, next: ExerciseRowDecision) => void;
  disabled?: boolean;
  loading?: boolean;
  error?: string;
}) {
  const [filterBlocked, setFilterBlocked] = useState(false);
  const sourceIndex = useMemo(() => {
    const map = new Map<string, number>();
    sources.forEach((source, index) => map.set(source.id, index + 1));
    return map;
  }, [sources]);

  const primary = useMemo(
    () => uniquePrimarySuggestions(block?.suggestions ?? [], block?.max_primary ?? 3),
    [block?.suggestions, block?.max_primary],
  );
  const restricted = useMemo(() => {
    const fromBlock = block?.restricted_activities ?? [];
    if (fromBlock.length) {
      const seen = new Set<string>();
      return fromBlock.filter(item => {
        if (seen.has(item.exercise_id)) return false;
        seen.add(item.exercise_id);
        return item.status === 'Not recommended';
      });
    }
    const seen = new Set<string>();
    return (block?.suggestions ?? []).filter(item => {
      if (item.status !== 'Not recommended') return false;
      if (seen.has(item.exercise_id)) return false;
      seen.add(item.exercise_id);
      return true;
    });
  }, [block?.restricted_activities, block?.suggestions]);

  const sharedGates = block?.shared_gating_flags?.length
    ? block.shared_gating_flags
    : Array.from(new Set(primary.flatMap(item => item.gating_flags)));

  if (loading) {
    return <p className="queue-subtitle" role="status">Loading exercise suggestions…</p>;
  }
  if (error) {
    return <p className="dash-error" role="alert">{error}</p>;
  }
  if (!block || (!primary.length && !restricted.length)) {
    return <p className="queue-subtitle" role="status">No exercise suggestions for this draft.</p>;
  }

  const rows = filterBlocked ? [] : primary;

  return (
    <section className="exercise-suggestions" aria-label="Exercise suggestions">
      <div className="exercise-sug-heading">
        <div>
          <h3>Exercise suggestions</h3>
          <p className="queue-subtitle">
            Up to {block.max_primary ?? 3} primary suggestions (no duplicates). Safety status comes from the
            versioned policy table, not the LLM. Set activity clearance separately.
          </p>
        </div>
        <span className="micro">policy {block.policy_version}</span>
      </div>
      {block.unsigned ? (
        <p className="dash-alert" role="status">
          Policy draft pending clinician sign-off ({block.header}). reviewed_by is empty.
        </p>
      ) : null}

      {sharedGates.length ? (
        <div className="exercise-sug-shared-gates" role="region" aria-label="Check before approving">
          <span className="micro">Check before approving (applies to all suggestions)</span>
          <ul className="care-plan-missing-list">
            {sharedGates.map(flag => (
              <li key={flag}><span className="badge badge-pending">{flag.replace(/^Check before approving:\s*/i, '')}</span></li>
            ))}
          </ul>
        </div>
      ) : null}

      <label className="care-plan-filter">
        <input
          type="checkbox"
          checked={filterBlocked}
          onChange={e => setFilterBlocked(e.target.checked)}
        />
        Hide primary suggestions (show restricted only)
      </label>

      {!filterBlocked ? (
        <>
          <div className="admin-table-wrap exercise-sug-wrap">
            <table className="admin-table exercise-sug-table">
              <colgroup>
                <col className="exercise-col-name" />
                <col className="exercise-col-status" />
                <col className="exercise-col-why" />
                <col className="exercise-col-evidence" />
                <col className="exercise-col-track" />
                <col className="exercise-col-action" />
              </colgroup>
              <thead>
                <tr>
                  <th scope="col">Exercise</th>
                  <th scope="col">Status</th>
                  <th scope="col">Why</th>
                  <th scope="col">Evidence</th>
                  <th scope="col">App</th>
                  <th scope="col">Doctor action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(item => {
                  const decision = decisions[item.exercise_id] ?? emptyDecision();
                  return (
                    <tr key={item.exercise_id}>
                      <th scope="row">
                        <div className="exercise-sug-name">
                          <strong>{item.title}</strong>
                          <span className="micro">{item.category} · {item.intensity}</span>
                        </div>
                      </th>
                      <td>
                        <span className={suggestionBadgeClass(item.status)}>{item.status}</span>
                        {decision.overridden && item.status === 'Not recommended' ? (
                          <> <span className="badge badge-referred">{OVERRIDE_BADGE_LABEL}</span></>
                        ) : null}
                        {decision.overridden && item.status !== 'Not recommended' ? (
                          <> <span className="badge badge-referred">Overridden</span></>
                        ) : null}
                      </td>
                      <td>
                        <p className="exercise-sug-why">{item.rationale || item.reasons[0] || ''}</p>
                      </td>
                      <td>
                        <EvidenceCell
                          item={item}
                          sourceIndex={sourceIndex}
                          evidenceTableId={evidenceTableId}
                        />
                      </td>
                      <td>{item.app_trackable ? 'Yes' : 'No'}</td>
                      <td>
                        <RowActions
                          item={item}
                          decision={decision}
                          disabled={disabled}
                          onChange={next => onDecision(item.exercise_id, next)}
                        />
                      </td>
                    </tr>
                  );
                })}
                {!rows.length ? (
                  <tr>
                    <td colSpan={6}>
                      <p className="queue-subtitle" role="status">No primary suggestions to show.</p>
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>

          <div className="care-plan-card-list exercise-sug-cards" aria-label="Exercise suggestion cards">
            {rows.map(item => {
              const decision = decisions[item.exercise_id] ?? emptyDecision();
              return (
                <article key={`card-${item.exercise_id}`} className="care-plan-card">
                  <header>
                    <strong>{item.title}</strong>
                    <span className={suggestionBadgeClass(item.status)}>{item.status}</span>
                  </header>
                  <p className="micro">{item.category} · {item.intensity} · App tracking: {item.app_trackable ? 'Yes' : 'No'}</p>
                  <p>{item.rationale || item.reasons[0] || ''}</p>
                  <footer>
                    <EvidenceCell item={item} sourceIndex={sourceIndex} evidenceTableId={evidenceTableId} />
                  </footer>
                  <RowActions
                    item={item}
                    decision={decision}
                    disabled={disabled}
                    onChange={next => onDecision(item.exercise_id, next)}
                  />
                </article>
              );
            })}
          </div>
        </>
      ) : null}

      <RestrictedPanel
        items={restricted}
        decisions={decisions}
        disabled={disabled}
        onDecision={onDecision}
      />
    </section>
  );
}
