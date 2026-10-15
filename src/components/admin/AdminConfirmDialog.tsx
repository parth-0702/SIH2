interface AdminConfirmDialogProps {
  title: string;
  body: string;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function AdminConfirmDialog({
  title, body, confirmLabel, busy, onConfirm, onCancel,
}: AdminConfirmDialogProps) {
  return (
    <div className="modal-overlay" role="presentation" onClick={onCancel}>
      <div
        className="modal-card admin-confirm-card"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="admin-confirm-title"
        aria-describedby="admin-confirm-body"
        onClick={e => e.stopPropagation()}
      >
        <div className="modal-header">
          <h2 id="admin-confirm-title" className="modal-title">{title}</h2>
          <button type="button" className="modal-close" onClick={onCancel} aria-label="Close">×</button>
        </div>
        <div className="modal-body" style={{ display: 'block' }}>
          <p id="admin-confirm-body" className="admin-confirm-copy">{body}</p>
          <div className="modal-actions">
            <button type="button" className="button" onClick={onCancel} disabled={busy}>Cancel</button>
            <button type="button" className="button primary" onClick={onConfirm} disabled={busy}>
              {busy ? 'Working…' : confirmLabel}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
