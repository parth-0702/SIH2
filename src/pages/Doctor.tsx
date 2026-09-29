import { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case } from '../api';
import { GRADE_LABELS, formatDate, statusBadge } from '../dash-utils';
import CaseResultCard from '../components/CaseResultCard';
import DoctorReviewPanel from '../components/DoctorReviewPanel';

export default function Doctor() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [cases, setCases] = useState<Case[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);
  const [reviewMode, setReviewMode] = useState(false);

  const refresh = () => {
    api.doc.cases()
      .then(data => { setCases(data.cases); setPendingCount(data.pending_count); setLoadError(''); })
      .catch(err => setLoadError(err instanceof Error ? err.message : 'Could not load cases'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); const t = setInterval(refresh, 15000); return () => clearInterval(t); }, []);

  const openCase = async (id: string) => {
    try {
      const c = await api.doc.caseDetail(id);
      setSelectedCase(c);
      setReviewMode(false);
    } catch (err) { setLoadError(err instanceof Error ? err.message : 'Could not open case'); }
  };

  const handleReviewed = (updated: Case) => {
    setSelectedCase(updated);
    setReviewMode(false);
    refresh();
  };

  const downloadPdf = async (caseId: string) => {
    const token = localStorage.getItem('netra_jwt');
    const res = await fetch(`/api/doc/cases/${caseId}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) { setLoadError('PDF download failed. Please sign in again or retry.'); return; }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `netra_report_${caseId.slice(0, 8)}.pdf`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  };

  const handleLogout = async () => { await logout(); navigate('/login'); };

  return (
    <div className="dash-root">
      {/* Sidebar */}
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand">
          <svg viewBox="0 0 32 24" aria-hidden="true">
            <path d="M2 12Q16-5 30 12Q16 29 2 12Z" />
            <circle cx="16" cy="12" r="5" />
          </svg>
          NETRA<span>SCREEN</span>
        </Link>
        <div className="dash-user">
          <div className="dash-user-avatar">{user?.name.replace('Dr. ', '')[0]}</div>
          <div>
            <strong>{user?.name}</strong>
            <small>{user?.place_name}</small>
          </div>
        </div>
        <div className="dash-pending-count">
          <span className="dash-pending-num">{pendingCount}</span>
          <span>cases pending review</span>
        </div>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">Screening support tool.<br />Not a diagnosis.<br />The doctor makes the final decision.</p>
          <button className="dash-logout" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>

      {/* Main content */}
      <main className="dash-main">
        <p className="dash-alert" role="note">PLACEHOLDER MODEL: grades and confidence are dummy values. Heatmaps are illustrations, not disease evidence.</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}
        <div className="dash-section">
          <div className="dash-section-header">
            <h1>Case Queue</h1>
            <span className="dash-count">Urgent cases first · {cases.length} total</span>
          </div>

          {loading && <p className="dash-loading">Loading queue…</p>}
          {!loading && cases.length === 0 && (
            <div className="dash-empty">
              <span>✓</span>
              <p>No cases assigned yet. Check back soon.</p>
            </div>
          )}

          <div className="case-grid">
            {cases.map(c => (
              <button
                key={c.id}
                className={`case-card ${c.urgent ? 'case-card-urgent' : ''} ${c.simulated ? 'case-card-sim' : ''}`}
                onClick={() => openCase(c.id)}
              >
                <div className="case-card-top">
                  <span className="case-card-name">{c.patient_name}</span>
                  {c.urgent ? <span className="badge badge-urgent">URGENT</span> : null}
                  {c.simulated ? <span className="badge badge-sim">SIMULATED</span> : null}
                </div>
                <div className="case-card-meta">
                  <span>{c.patient_place}</span>
                  <span>{formatDate(c.submitted_at)}</span>
                </div>
                <div className="case-card-bottom">
                  {c.ai_grade !== undefined && c.ai_grade !== null && (
                    <span className={`grade-chip grade-${c.ai_grade}`}>
                      Placeholder grade {c.ai_grade} — {GRADE_LABELS[c.ai_grade]}
                    </span>
                  )}
                  {c.ai_confidence !== undefined && (
                    <span className="conf-chip">
                      {(c.ai_confidence * 100).toFixed(0)}% dummy confidence
                    </span>
                  )}
                  {statusBadge(c.status)}
                </div>
                <div className="case-card-from">
                  From: {c.health_worker_name}
                </div>
              </button>
            ))}
          </div>
        </div>
      </main>

      {/* Case detail / review modal */}
      {selectedCase && !reviewMode && (
        <CaseResultCard
          c={selectedCase}
          role="doctor"
          onClose={() => setSelectedCase(null)}
          photoUrl={api.doc.imageUrl(selectedCase.id, 'photo')}
          heatmapUrl={api.doc.imageUrl(selectedCase.id, 'heatmap')}
          onReview={() => setReviewMode(true)}
          onPdf={() => downloadPdf(selectedCase.id)}
        />
      )}
      {selectedCase && reviewMode && (
        <DoctorReviewPanel
          c={selectedCase}
          onClose={() => setReviewMode(false)}
          onDone={handleReviewed}
        />
      )}
    </div>
  );
}
