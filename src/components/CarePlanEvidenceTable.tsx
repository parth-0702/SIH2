import { useState } from 'react';
import type { ClinicalEvidence } from '../api';

const LONG_PASSAGE = 420;

export function CarePlanEvidenceTable({
  sources,
  tableId = 'care-plan-evidence',
}: {
  sources: ClinicalEvidence[];
  tableId?: string;
}) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [copied, setCopied] = useState('');

  if (!sources.length) {
    return <p className="queue-subtitle" role="status">No cited passages for this option.</p>;
  }

  const copyId = async (id: string) => {
    try {
      await navigator.clipboard.writeText(id);
      setCopied(id);
      window.setTimeout(() => setCopied(current => (current === id ? '' : current)), 1500);
    } catch {
      setCopied('');
    }
  };

  return (
    <div className="admin-table-wrap care-plan-evidence-wrap">
      <table className="admin-table care-plan-evidence-table" id={tableId}>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Source</th>
            <th scope="col">Topic / section</th>
            <th scope="col">Published</th>
            <th scope="col">Checked</th>
            <th scope="col">Passage excerpt</th>
            <th scope="col">Passage ID</th>
          </tr>
        </thead>
        <tbody>
          {sources.map((source, index) => {
            const n = index + 1;
            const long = source.excerpt.length > LONG_PASSAGE;
            const open = expanded[source.id] ?? !long;
            const excerpt = open || !long
              ? source.excerpt
              : `${source.excerpt.slice(0, LONG_PASSAGE).trimEnd()}…`;
            return (
              <tr key={source.id} id={`${tableId}-row-${n}`} data-passage-id={source.id}>
                <td className="care-plan-cite-num">[{n}]</td>
                <td>
                  {source.url
                    ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
                    : source.title}
                </td>
                <td>{source.section || '—'}</td>
                <td className="care-plan-nowrap">{source.version_date || '—'}</td>
                <td className="care-plan-nowrap">{source.reviewed_at || '—'}</td>
                <td className="care-plan-excerpt">
                  <p>{excerpt}</p>
                  {long && (
                    <button
                      type="button"
                      className="button care-plan-more-btn"
                      aria-expanded={open}
                      onClick={() => setExpanded(current => ({ ...current, [source.id]: !open }))}
                    >
                      {open ? 'Show less' : 'Show full passage'}
                    </button>
                  )}
                </td>
                <td>
                  <div className="care-plan-id-cell">
                    <code>{source.id}</code>
                    <button
                      type="button"
                      className="button care-plan-more-btn"
                      onClick={() => { void copyId(source.id); }}
                    >
                      {copied === source.id ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
