import { useMemo, useState } from 'react';
import { api, ApiError, type TransferRequestSummary } from '../api';
import { GRADE_LABELS } from '../dash-utils';
import { REASON_LABELS } from './TransferCaseModal';

function formatExpiry(expiresAt: string): string {
  const end = new Date(expiresAt).getTime();
  if (!Number.isFinite(end)) return 'Expiry unknown';
  const ms = end - Date.now();
  if (ms <= 0) return 'Expired or expiring now';
  const mins = Math.floor(ms / 60000);
  if (mins < 60) return `${mins} min left`;
  const hours = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem ? `${hours}h ${rem}m left` : `${hours}h left`;
}

interface Props {
  incoming: TransferRequestSummary[];
  outgoing: TransferRequestSummary[];
  onChanged: () => void;
}

export default function TransferRequestsPanel({ incoming, outgoing, onChanged }: Props) {
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');
  const pendingIncoming = useMemo(
    () => incoming.filter((item) => item.status === 'pending'),
    [incoming],
  );
  const pendingOutgoing = useMemo(
    () => outgoing.filter((item) => item.status === 'pending'),
    [outgoing],
  );
  const recentOutgoing = useMemo(
    () => outgoing.filter((item) => item.status !== 'pending').slice(0, 5),
    [outgoing],
  );

  if (!pendingIncoming.length && !pendingOutgoing.length && !recentOutgoing.length) {
    return null;
  }

  const accept = async (id: string) => {
    setBusyId(id);
    setError('');
    try {
      await api.doc.acceptTransfer(id);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Accept failed');
    } finally {
      setBusyId('');
    }
  };

  const decline = async (id: string) => {
    const reason = window.prompt('Optional decline reason (max 300 characters):') ?? undefined;
    if (reason === undefined) return;
    setBusyId(id);
    setError('');
    try {
      await api.doc.declineTransfer(id, { decline_reason: reason.trim() || undefined });
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Decline failed');
    } finally {
      setBusyId('');
    }
  };

  const cancel = async (id: string) => {
    setBusyId(id);
    setError('');
    try {
      await api.doc.cancelTransfer(id);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Cancel failed');
    } finally {
      setBusyId('');
    }
  };

  return (
    <section className="transfer-panel" aria-label="Transfer requests">
      <div className="transfer-panel-header">
        <span className="queue-eyebrow">DOCTOR TRANSFERS</span>
        <h2>Incoming transfer requests</h2>
        <p className="queue-subtitle">Summary only until you accept. Images stay hidden until then.</p>
      </div>
      {error && <p className="dash-error" role="alert">{error}</p>}

      {pendingIncoming.length === 0 ? (
        <p className="transfer-empty">No pending incoming transfer requests.</p>
      ) : (
        <ul className="transfer-list">
          {pendingIncoming.map((item) => (
            <li key={item.id} className={`transfer-card${item.is_urgent ? ' is-urgent' : ''}`}>
              <div className="transfer-card-top">
                <strong>{item.patient_name}</strong>
                {item.is_urgent && <span className="badge badge-urgent">Urgent</span>}
                <span className="badge badge-forwarded">{formatExpiry(item.expires_at)}</span>
              </div>
              <div className="transfer-card-meta">
                <span>From {item.from_doctor_name}</span>
                <span>
                  AI screening grade {item.ai_grade ?? '—'}
                  {item.ai_grade != null ? ` · ${GRADE_LABELS[item.ai_grade] ?? ''}` : ''}
                </span>
                <span>{REASON_LABELS[item.reason_type] || item.reason_type}</span>
              </div>
              {item.note && <p className="transfer-note">{item.note}</p>}
              <div className="transfer-actions">
                <button type="button" className="button" disabled={busyId === item.id} onClick={() => decline(item.id)}>
                  Decline
                </button>
                <button type="button" className="button primary" disabled={busyId === item.id} onClick={() => accept(item.id)}>
                  {busyId === item.id ? 'Working…' : 'Accept'}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {pendingOutgoing.length > 0 && (
        <>
          <h3 className="transfer-subhead">Your outgoing requests</h3>
          <ul className="transfer-list">
            {pendingOutgoing.map((item) => (
              <li key={item.id} className="transfer-card">
                <div className="transfer-card-top">
                  <strong>{item.patient_name}</strong>
                  <span className="badge badge-pending">Pending with {item.to_doctor_name}</span>
                  <span className="badge badge-forwarded">{formatExpiry(item.expires_at)}</span>
                </div>
                <div className="transfer-actions">
                  <button type="button" className="button" disabled={busyId === item.id} onClick={() => cancel(item.id)}>
                    Cancel request
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}

      {recentOutgoing.length > 0 && (
        <>
          <h3 className="transfer-subhead">Recent transfer updates</h3>
          <ul className="transfer-list transfer-list-compact">
            {recentOutgoing.map((item) => (
              <li key={item.id} className="transfer-card">
                <div className="transfer-card-top">
                  <strong>{item.patient_name}</strong>
                  <span className={`badge badge-${item.status === 'accepted' ? 'reviewed' : item.status === 'declined' ? 'referred' : 'sim'}`}>
                    {item.status}
                  </span>
                </div>
                <div className="transfer-card-meta">
                  <span>To {item.to_doctor_name}</span>
                  {item.status === 'declined' && item.decline_reason && <span>{item.decline_reason}</span>}
                  {item.status === 'expired' && <span>Request expired — case remains with you</span>}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
