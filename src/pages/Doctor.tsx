import { LogoLoader } from '../components/LogoLoader';
import DoctorProfile from '../components/DoctorProfile';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import { Brand } from '../components/Brand';
import { useState, useEffect, useRef } from 'react';
import { useNavigate, Link, NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case } from '../api';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import CaseResultCard from '../components/CaseResultCard';
import DoctorReviewPanel from '../components/DoctorReviewPanel';

export default function Doctor() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const isProfile = location.pathname === '/doctor/profile';
  const [cases, setCases] = useState<Case[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [openingCase, setOpeningCase] = useState(false);
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);
  const [reviewMode, setReviewMode] = useState(false);
  const [forwardAlert, setForwardAlert] = useState('');
  const seenCaseIdsRef = useRef<Set<string> | null>(null);
  const seenForwardStampRef = useRef<Map<string, string>>(new Map());

  const refresh = () => {
    api.doc.cases()
      .then(data => {
        const previousIds = seenCaseIdsRef.current;
        const previousStamps = seenForwardStampRef.current;
        const arrived = data.cases.filter((c) => {
          if (!c.forwarded_at) return false;
          const stamp = `${c.forwarded_at}|${c.forward_count ?? 0}`;
          if (previousIds === null) return false;
          if (!previousIds.has(c.id)) return true;
          return previousStamps.get(c.id) !== stamp;
        });
        if (arrived.length === 1) {
          const c = arrived[0];
          const times = c.forward_count && c.forward_count > 1 ? ` (forwarded ${c.forward_count} times)` : '';
          const reason = c.forward_reason ? ` Reason: ${c.forward_reason}` : '';
          setForwardAlert(
            `New forwarded case: ${c.patient_name}${times}. From ${c.forwarded_by_name || c.health_worker_name || 'health worker'}.${reason}`
          );
        } else if (arrived.length > 1) {
          setForwardAlert(`${arrived.length} new forwarded cases arrived in your queue.`);
        }
        seenCaseIdsRef.current = new Set(data.cases.map((c) => c.id));
        seenForwardStampRef.current = new Map(
          data.cases
            .filter((c) => c.forwarded_at)
            .map((c) => [c.id, `${c.forwarded_at}|${c.forward_count ?? 0}`])
        );
        setHasLoaded(true);
        setCases(data.cases);
        setPendingCount(data.pending_count);
        setLoadError('');
      })
      .catch(err => setLoadError(err instanceof Error ? err.message : 'Could not load cases'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); const t = setInterval(refresh, 8000); return () => clearInterval(t); }, []);

  const loadCase = async (id: string) => {
    setOpeningCase(true);
    try {
      const c = await api.doc.caseDetail(id);
      setSelectedCase(c);
      setReviewMode(false);
    } catch (err) { setLoadError(err instanceof Error ? err.message : 'Could not open case'); }
    finally { setOpeningCase(false); }
  };

  const openCase = (id: string) => navigate(`/doctor?case=${encodeURIComponent(id)}`);

  useEffect(() => {
    if (isProfile) return;
    const caseId = new URLSearchParams(location.search).get('case');
    if (!caseId) {
      setSelectedCase(null);
      setReviewMode(false);
      return;
    }
    if (selectedCase?.id !== caseId) loadCase(caseId);
  }, [isProfile, location.search]);

  const handleReviewed = (updated: Case) => {
    setSelectedCase(updated);
    setReviewMode(false);
    refresh();
  };

  const downloadPdf = async (caseId: string) => {
    setDownloadingReport(true);
    try {
      await api.doc.downloadPdf(caseId);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'PDF download failed. Please retry.');
    } finally {
      setDownloadingReport(false);
    }
  };

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    navigate('/login');
  };

  return (
    <div className="dash-root clinical-workspace">
      {/* Sidebar */}
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand">
          <Brand />
        </Link>
        <div className="dash-user">
          <div className="dash-user-avatar">{user?.name.replace('Dr. ', '')[0]}</div>
          <div>
            <strong>{user?.name}</strong>
            <small>{user?.place_name}</small>
          </div>
        </div>
        <nav className="dash-nav" aria-label="Doctor navigation">
          <NavLink to="/doctor" end><WorkspaceIcon name="cases" /> Case queue</NavLink>
          <NavLink to="/doctor/profile"><WorkspaceIcon name="patient" /> My profile</NavLink>
        </nav>
        <div className="dash-pending-count">
          <span className="dash-pending-num">{hasLoaded ? pendingCount : '—'}</span>
          <span>cases pending review</span>
        </div>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">Screening support tool.<br />Not a diagnosis.<br />The doctor makes the final decision.</p>
          <button className="dash-logout" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>

      {openingCase && <LogoLoader fullscreen label="Opening case details…" />}
      {downloadingReport && <LogoLoader fullscreen label="Preparing your PDF report…" />}
      {signingOut && <LogoLoader fullscreen label="Signing you out…" />}
      {/* Main content */}
      <main className="dash-main">
        <p className="dash-alert" role="note">AI screening support · Review model provenance and the original photograph. Record an independent clinical decision for every case.</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}
        {forwardAlert && !isProfile && (
          <div className="dash-alert dash-alert-success forward-arrival-alert" role="status">
            <span>{forwardAlert}</span>
            <button type="button" className="button" onClick={() => setForwardAlert('')}>Dismiss</button>
          </div>
        )}
        {isProfile ? <DoctorProfile /> : <div className="dash-section">
          <div className="dash-section-header">
            <div><span className="queue-eyebrow">DOCTOR WORKSPACE</span><h1>Case Queue</h1><p className="queue-subtitle">A clear view of the patients who need your review.</p></div>
            <span className="queue-role-tag">Clinical review</span>
          </div>

          <ClinicalCaseQueue error={!hasLoaded ? loadError : ''} onRetry={() => { setLoading(true); refresh(); }} cases={cases} loading={loading} onOpen={openCase} />
        </div>}
      </main>

      {/* Case detail / review modal */}
      {!isProfile && selectedCase && !reviewMode && (
        <CaseResultCard
          c={selectedCase}
          role="doctor"
          onClose={() => navigate('/doctor', { replace: true })}
          photoUrl={api.doc.imageUrl(selectedCase.id, 'photo')}
          heatmapUrl={api.doc.imageUrl(selectedCase.id, 'heatmap')}
          originalPhotoUrl={selectedCase.image_enhanced ? api.doc.imageUrl(selectedCase.id, 'original_photo') : undefined}
          onReview={() => setReviewMode(true)}
          onPdf={() => downloadPdf(selectedCase.id)}
        />
      )}
      {!isProfile && selectedCase && reviewMode && (
        <DoctorReviewPanel
          c={selectedCase}
          onClose={() => setReviewMode(false)}
          onDone={handleReviewed}
        />
      )}
    </div>
  );
}
