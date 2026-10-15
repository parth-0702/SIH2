import { useMemo, useState } from 'react';
import { api, ApiError } from '../../api';
import AdminConfirmDialog from './AdminConfirmDialog';

export type CatalogMessage = {
  language: string;
  key: string;
  version: number;
  text: string;
  needs_review: boolean;
};

interface AdminCatalogPanelProps {
  messages: CatalogMessage[];
  loading: boolean;
  onChanged: () => Promise<void>;
  onStatus: (message: string) => void;
}

const LANGS = [
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'Hindi' },
  { code: 'gu', label: 'Gujarati' },
] as const;

export default function AdminCatalogPanel({ messages, loading, onChanged, onStatus }: AdminCatalogPanelProps) {
  const [filter, setFilter] = useState<'pending' | 'all'>('pending');
  const [editing, setEditing] = useState<{ language: string; key: string; text: string; source: string } | null>(null);
  const [approveTarget, setApproveTarget] = useState<{ language: string; key: string; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const byKey = useMemo(() => {
    const map = new Map<string, Partial<Record<string, CatalogMessage>>>();
    for (const row of messages) {
      const bucket = map.get(row.key) ?? {};
      const prev = bucket[row.language];
      if (!prev || row.version >= prev.version) bucket[row.language] = row;
      map.set(row.key, bucket);
    }
    return map;
  }, [messages]);

  const keys = useMemo(() => {
    const list = Array.from(byKey.keys()).sort();
    if (filter === 'all') return list;
    return list.filter(key => LANGS.some(lang => byKey.get(key)?.[lang.code]?.needs_review));
  }, [byKey, filter]);

  const pendingCount = useMemo(
    () => Array.from(byKey.keys()).filter(key => LANGS.some(lang => byKey.get(key)?.[lang.code]?.needs_review)).length,
    [byKey],
  );

  const approve = async (language: string, key: string, text: string) => {
    setBusy(true);
    onStatus('');
    try {
      await api.admin.saveMessage(language, key, {
        text,
        needs_review: false,
        source: 'Admin catalog review',
      });
      setApproveTarget(null);
      await onChanged();
      onStatus(`Approved ${language}/${key}.`);
    } catch (error) {
      onStatus(error instanceof Error ? error.message : 'Approve failed');
    } finally {
      setBusy(false);
    }
  };

  const saveEdit = async () => {
    if (!editing) return;
    setBusy(true);
    onStatus('');
    try {
      await api.admin.saveMessage(editing.language, editing.key, {
        text: editing.text,
        needs_review: false,
        source: editing.source.trim() || 'Admin catalog edit',
      });
      setEditing(null);
      await onChanged();
      onStatus(`Saved ${editing.language}/${editing.key}.`);
    } catch (error) {
      const fields = error instanceof ApiError
        ? (error.body as { fields?: Record<string, string[]> } | undefined)?.fields
        : undefined;
      onStatus(fields
        ? Object.entries(fields).map(([k, v]) => `${k}: ${v.join('; ')}`).join(' · ')
        : error instanceof Error ? error.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <div className="admin-skeleton" aria-busy="true" aria-label="Loading message catalog">
      <div className="admin-skeleton-row" /><div className="admin-skeleton-row" /><div className="admin-skeleton-row" />
    </div>;
  }

  return (
    <div>
      <div className="dash-section-header">
        <div>
          <span className="queue-eyebrow">ADMIN WORKSPACE</span>
          <h1>Message catalog</h1>
          <p className="queue-subtitle">Review localized patient messages before they appear in the app.</p>
        </div>
        <span className="queue-role-tag">{pendingCount} pending review</span>
      </div>

      <div className="admin-toolbar">
        <label>
          Show
          <select value={filter} onChange={e => setFilter(e.target.value as 'pending' | 'all')} aria-label="Filter catalog by review state">
            <option value="pending">Needs review</option>
            <option value="all">All keys</option>
          </select>
        </label>
      </div>

      {!keys.length ? (
        <div className="queue-empty" role="status">
          <span aria-hidden="true">✓</span>
          <h2>{filter === 'pending' ? 'No messages waiting for review' : 'No catalog messages yet'}</h2>
          <p>{filter === 'pending'
            ? 'Approved translations are available to patients. Switch to All keys to browse everything.'
            : 'Import the seed catalog, then return here to review translations.'}</p>
          {filter === 'pending' && (
            <button type="button" className="button" onClick={() => setFilter('all')}>Browse all keys</button>
          )}
        </div>
      ) : (
        <div className="admin-catalog-grid">
          {keys.map(key => {
            const bundle = byKey.get(key) ?? {};
            return (
              <article key={key} className="admin-catalog-card">
                <header>
                  <div>
                    <strong>{key}</strong>
                    <p className="queue-subtitle" style={{ margin: '4px 0 0' }}>
                      Latest versions · {LANGS.filter(l => bundle[l.code]?.needs_review).length
                        ? `${LANGS.filter(l => bundle[l.code]?.needs_review).map(l => l.code).join(', ')} need review`
                        : 'All reviewed'}
                    </p>
                  </div>
                </header>
                <div className="admin-lang-grid">
                  {LANGS.map(lang => {
                    const row = bundle[lang.code];
                    const indic = lang.code === 'hi' || lang.code === 'gu';
                    return (
                      <div key={lang.code} className="admin-lang-pane">
                        <span>{lang.label}{row?.needs_review ? ' · needs review' : row ? ' · approved' : ' · missing'}</span>
                        {row ? (
                          <p className={indic ? 'admin-indic' : undefined} lang={lang.code}>{row.text}</p>
                        ) : (
                          <p className="queue-subtitle">No {lang.label} text yet.</p>
                        )}
                        <div className="modal-actions" style={{ marginTop: 12 }}>
                          {row?.needs_review && (
                            <button
                              type="button"
                              className="button primary"
                              disabled={busy}
                              onClick={() => setApproveTarget({ language: lang.code, key, text: row.text })}
                            >
                              Approve
                            </button>
                          )}
                          <button
                            type="button"
                            className="button"
                            disabled={busy}
                            onClick={() => setEditing({
                              language: lang.code,
                              key,
                              text: row?.text ?? '',
                              source: '',
                            })}
                          >
                            Edit
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {editing && (
        <div className="modal-overlay" role="presentation" onClick={() => !busy && setEditing(null)}>
          <div
            className="modal-card admin-confirm-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="catalog-edit-title"
            onClick={e => e.stopPropagation()}
          >
            <div className="modal-header">
              <h2 id="catalog-edit-title" className="modal-title">Edit {editing.language}/{editing.key}</h2>
              <button type="button" className="modal-close" onClick={() => setEditing(null)} aria-label="Close">×</button>
            </div>
            <div className="modal-body" style={{ display: 'block' }}>
              <label className="dash-label">
                Message text
                <textarea
                  className={editing.language === 'hi' || editing.language === 'gu' ? 'admin-indic' : undefined}
                  lang={editing.language}
                  rows={5}
                  value={editing.text}
                  onChange={e => setEditing({ ...editing, text: e.target.value })}
                />
              </label>
              <label className="dash-label">
                Review source
                <input
                  value={editing.source}
                  onChange={e => setEditing({ ...editing, source: e.target.value })}
                  placeholder="e.g. Clinician review 2026-10"
                  aria-required="true"
                />
                <span className="field-hint">Required when approving — matches the API source field.</span>
              </label>
              <div className="modal-actions">
                <button type="button" className="button" onClick={() => setEditing(null)} disabled={busy}>Cancel</button>
                <button
                  type="button"
                  className="button primary"
                  onClick={saveEdit}
                  disabled={busy || !editing.text.trim() || !editing.source.trim()}
                  title={!editing.source.trim() ? 'Enter a review source before saving' : undefined}
                >
                  Save &amp; approve
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {approveTarget && (
        <AdminConfirmDialog
          title={`Approve ${approveTarget.language}/${approveTarget.key}?`}
          body="This marks the message as reviewed and available to patients. Confirm only if the translation is clinically appropriate."
          confirmLabel="Approve message"
          busy={busy}
          onConfirm={() => void approve(approveTarget.language, approveTarget.key, approveTarget.text)}
          onCancel={() => setApproveTarget(null)}
        />
      )}
    </div>
  );
}
