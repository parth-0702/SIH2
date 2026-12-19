import { useMemo, useState, type ReactNode } from 'react';
import type { AiDraftOption, AiDraftResponse } from '../api';
import {
  buildDraftRows,
  needsInputCount,
  parseClinicalFindings,
  splitDisplayParagraphs,
  type DraftRow,
  type DraftStatus,
} from '../care-plan-draft';

const LONG_CELL = 320;

function statusBadgeClass(status: DraftStatus): string {
  if (status === 'Needs clinician input') return 'badge badge-pending';
  if (status === 'Safety policy') return 'badge badge-urgent';
  return 'badge badge-reviewed';
}

function citationMarkers(
  row: DraftRow,
  sourceIndex: Map<string, number>,
  evidenceTableId: string,
) {
  const nums = row.citationIds
    .map(id => sourceIndex.get(id))
    .filter((n): n is number => typeof n === 'number');
  if (!nums.length) {
    return <span className="care-plan-muted">Template text, no citation</span>;
  }
  return (
    <span className="care-plan-cite-list">
      {nums.map(n => (
        <a
          key={`${row.key}-${n}`}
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
    </span>
  );
}

function RecommendationCell({
  text,
  forceExpand,
}: {
  text: string;
  forceExpand: boolean;
}) {
  const [open, setOpen] = useState(false);
  const long = text.length > LONG_CELL;
  const showFull = forceExpand || open || !long;
  const paragraphs = splitDisplayParagraphs(
    showFull ? text : `${text.slice(0, LONG_CELL).trimEnd()}…`,
  );
  return (
    <div className="care-plan-rec">
      {paragraphs.map((part, index) => <p key={`${index}-${part.slice(0, 24)}`}>{part}</p>)}
      {long && !forceExpand && (
        <button
          type="button"
          className="button care-plan-more-btn"
          aria-expanded={showFull}
          onClick={() => setOpen(value => !value)}
        >
          {showFull ? 'Show less' : 'Show more'}
        </button>
      )}
    </div>
  );
}

function FragmentGroup({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <>
      <tr className="care-plan-group-row">
        <th scope="colgroup" colSpan={4}>{label}</th>
      </tr>
      {children}
    </>
  );
}

export function CarePlanDraftTable({
  option,
  draft,
  evidenceTableId = 'care-plan-evidence',
}: {
  option: AiDraftOption;
  draft: AiDraftResponse;
  evidenceTableId?: string;
}) {
  const [needsOnly, setNeedsOnly] = useState(false);
  const [expandAll, setExpandAll] = useState(true);

  const sourceIndex = useMemo(() => {
    const map = new Map<string, number>();
    option.sources.forEach((source, index) => map.set(source.id, index + 1));
    return map;
  }, [option.sources]);

  const local = draft.generation_mode === 'guideline_only';
  const statusLabel = (row: DraftRow) => {
    if (row.status !== 'AI draft') return row.status;
    if (row.key === 'clinical_findings') return 'Recorded findings';
    return local || !option.personalization || !row.citationIds.length ? 'Template' : 'AI draft';
  };
  const rows = useMemo(
    () => buildDraftRows(option.plan, option.field_citations ?? {}, draft.policy?.text),
    [option.plan, option.field_citations, draft.policy?.text],
  );

  const visible = needsOnly
    ? rows.filter(row => row.status === 'Needs clinician input')
    : rows;

  const findingsRow = rows.find(row => row.key === 'clinical_findings');
  const parsed = parseClinicalFindings(
    findingsRow ? findingsRow.display : '',
    option.missing_information ?? [],
  );

  // safety_audit.effective_grade is max(doctor, ai, predicted) — not screening alone.
  const safetyGrade = draft.safety_audit.effective_grade;
  const screeningGradeRaw = option.available_context?.ai_grade;
  const screeningGrade = typeof screeningGradeRaw === 'number' ? screeningGradeRaw : null;
  const doctorGradeRaw = option.available_context?.doctor_grade;
  const doctorGrade = typeof doctorGradeRaw === 'number'
    ? doctorGradeRaw
    : 'Not yet confirmed';
  const needCount = needsInputCount(rows);

  const groups: Array<{ label: string; rows: DraftRow[] }> = [];
  for (const row of visible) {
    const last = groups[groups.length - 1];
    if (!last || last.label !== row.groupLabel) groups.push({ label: row.groupLabel, rows: [row] });
    else last.rows.push(row);
  }

  return (
    <div className="care-plan-draft">
      <div className="care-plan-summary-strip" role="region" aria-label="Draft summary">
        <div>
          <span className="micro">AI screening grade</span>
          <strong>{screeningGrade == null ? 'Not recorded' : screeningGrade}</strong>
        </div>
        <div>
          <span className="micro">Doctor grade</span>
          <strong>{doctorGrade}</strong>
        </div>
        <div>
          <span className="micro">Safety grade (higher of screening/doctor)</span>
          <strong>{safetyGrade == null ? 'Unknown' : safetyGrade}</strong>
        </div>
        <div>
          <span className="micro">Plan status</span>
          <strong>{local ? 'Local template' : 'AI draft'} · {option.safety_status}</strong>
        </div>
        <div>
          <span className="micro">Clinician input</span>
          <strong>{needCount} of {rows.length} sections need clinician input</strong>
        </div>
      </div>

      {findingsRow ? (
        <section className="care-plan-findings" aria-label="Clinical findings">
          <h3>Clinical findings</h3>
          <div className="care-plan-findings-grid">
            <div>
              <span className="micro">Findings</span>
              <p className="care-plan-findings-text">{parsed.findings || findingsRow.display}</p>
              {parsed.usedFallback ? (
                <p className="field-hint">Unexpected findings format — full text shown unchanged.</p>
              ) : null}
            </div>
            <div>
              <span className="micro">Missing or unverified</span>
              {parsed.missing.length ? (
                <ul className="care-plan-missing-list">
                  {parsed.missing.map(item => (
                    <li key={item}><span className="badge badge-pending">{item}</span></li>
                  ))}
                </ul>
              ) : (
                <p className="queue-subtitle">None listed for this option.</p>
              )}
            </div>
          </div>
        </section>
      ) : null}

      <div className="care-plan-toolbar">
        <label className="care-plan-filter">
          <input
            type="checkbox"
            checked={needsOnly}
            onChange={e => setNeedsOnly(e.target.checked)}
          />
          Needs clinician input only
        </label>
        <div className="care-plan-toolbar-actions">
          <button type="button" className="button" onClick={() => setExpandAll(true)}>Expand all</button>
          <button type="button" className="button" onClick={() => setExpandAll(false)}>Collapse all</button>
        </div>
      </div>

      <div className="admin-table-wrap care-plan-draft-wrap">
        <table className="admin-table care-plan-draft-table">
          <thead>
            <tr>
              <th scope="col">Section</th>
              <th scope="col">Recommendation</th>
              <th scope="col">Status</th>
              <th scope="col">Evidence</th>
            </tr>
          </thead>
          <tbody>
            {groups.map(group => (
              <FragmentGroup key={group.label} label={group.label}>
                {group.rows.map(row => (
                  <tr
                    key={row.key}
                    className={row.status === 'Needs clinician input' ? 'care-plan-row-needs' : undefined}
                  >
                    <th scope="row" className="care-plan-section-cell">{row.label}</th>
                    <td>
                      <RecommendationCell text={row.display} forceExpand={expandAll} />
                    </td>
                    <td>
                      <span className={statusBadgeClass(row.status)}>{statusLabel(row)}</span>
                    </td>
                    <td>{citationMarkers(row, sourceIndex, evidenceTableId)}</td>
                  </tr>
                ))}
              </FragmentGroup>
            ))}
            {!visible.length ? (
              <tr>
                <td colSpan={4}>
                  <p className="queue-subtitle" role="status">No sections match this filter.</p>
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      <div className="care-plan-card-list" aria-label="Care plan sections">
        {visible.map(row => (
          <article
            key={`card-${row.key}`}
            className={`care-plan-card${row.status === 'Needs clinician input' ? ' care-plan-row-needs' : ''}`}
          >
            <header>
              <span className="micro">{row.groupLabel}</span>
              <strong>{row.label}</strong>
              <span className={statusBadgeClass(row.status)}>{statusLabel(row)}</span>
            </header>
            <RecommendationCell text={row.display} forceExpand={expandAll} />
            <footer>{citationMarkers(row, sourceIndex, evidenceTableId)}</footer>
          </article>
        ))}
      </div>
    </div>
  );
}
