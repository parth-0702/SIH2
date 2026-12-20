import { LogoLoader } from '../components/LogoLoader';
import DoctorProfile from '../components/DoctorProfile';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import { Brand } from '../components/Brand';
import { useState, useEffect, useRef } from 'react';
import { useNavigate, Link, NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, type TransferRequestSummary } from '../api';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import { ModelReliability } from '../components/ModelReliability';
import CaseResultCard from '../components/CaseResultCard';
import DoctorReviewPanel from '../components/DoctorReviewPanel';
import PatientAdherence from '../components/PatientAdherence';
import TransferCaseModal from '../components/TransferCaseModal';
import TransferRequestsPanel from '../components/TransferRequestsPanel';

export default function Doctor() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const isProfile = location.pathname === '/doctor/profile';
  const isAdherence = location.pathname === '/doctor/adherence';
  const [cases, setCases] = useState<Case[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [openingCase, setOpeningCase] = useState(false);
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);
  const [reviewNotice, setReviewNotice] = useState('');
  const reviewMode = new URLSearchParams(location.search).get('review') === '1';

  const [transferCase, setTransferCase] = useState<Case | null>(null);
  const [forwardAlert, setForwardAlert] = useState('');
  const [transferAlert, setTransferAlert] = useState('');
  const [outgoingStatus, setOutgoingStatus] = useState('');
  const [incoming, setIncoming] = useState<TransferRequestSummary[]>([]);
  const [outgoing, setOutgoing] = useState<TransferRequestSummary[]>([]);
  const seenCaseIdsRef = useRef<Set<string> | null>(null);
  const seenForwardStampRef = useRef<Map<string, string>>(new Map());
  const seenIncomingIdsRef = useRef<Set<string> | null>(null);

  const refreshTransfers = () =>
    api.doc.transferRequests()
      .then((data) => {
        const pendingIncoming = data.incoming.filter((item) => item.status === 'pending');
        const previous = seenIncomingIdsRef.current;
        if (previous !== null) {
          const arrived = pendingIncoming.filter((item) => !previous.has(item.id));
          if (arrived.length === 1) {
            const item = arrived[0];
            setTransferAlert(
              `New transfer request from ${item.from_doctor_name} for ${item.patient_name}`
              + (item.is_urgent ? ' (urgent).' : '.')
            );
          } else if (arrived.length > 1) {
            setTransferAlert(`${arrived.length} new transfer requests arrived.`);
          }
        }
        seenIncomingIdsRef.current = new Set(pendingIncoming.map((item) => item.id));

        const declinedOrExpired = data.outgoing.filter((item) =>
          item.status === 'declined' || item.status === 'expired'
        );
        if (declinedOrExpired.length) {
          const latest = declinedOrExpired[0];
          if (latest.status === 'declined') {
            setOutgoingStatus(
              `Transfer for ${latest.patient_name} was declined by ${latest.to_doctor_name}`
              + (latest.decline_reason ? `: ${latest.decline_reason}` : '.')
            );
          } else if (latest.status === 'expired') {
            setOutgoingStatus(
              `Transfer for ${latest.patient_name} expired. The case remains with you.`
            );
          }
        }
        setIncoming(data.incoming);
        setOutgoing(data.outgoing);
      })
      .catch(() => { /* queue refresh still primary */ });

  const refresh = () => {
    api.doc.cases()
      .then(data => {
        const previousIds = seenCaseIdsRef.current;
        const previousStamps = seenForwardStampRef.current;
        const arrived = data.cases.filter((c) => {
          if (!c.forwarded_at && !c.transferred_at) return false;
          const stamp = `${c.forwarded_at || ''}|${c.transferred_at || ''}|${c.forward_count ?? 0}`;
          if (previousIds === null) return false;
          if (!previousIds.has(c.id)) return true;
          return previousStamps.get(c.id) !== stamp;
        });
        if (arrived.length === 1) {
          const c = arrived[0];
          if (c.transferred_at) {
            setForwardAlert(
              `Transferred case received: ${c.patient_name} from ${c.transferred_from_doctor_name || 'another doctor'}.`
            );
          } else {
            const times = c.forward_count && c.forward_count > 1 ? ` (forwarded ${c.forward_count} times)` : '';
            const reason = c.forward_reason ? ` Reason: ${c.forward_reason}` : '';
            setForwardAlert(
              `New forwarded case: ${c.patient_name}${times}. From ${c.forwarded_by_name || c.health_worker_name || 'health worker'}.${reason}`
            );
          }
        } else if (arrived.length > 1) {
          setForwardAlert(`${arrived.length} new cases arrived in your queue.`);
        }
        seenCaseIdsRef.current = new Set(data.cases.map((c) => c.id));
        seenForwardStampRef.current = new Map(
          data.cases.map((c) => [c.id, `${c.forwarded_at || ''}|${c.transferred_at || ''}|${c.forward_count ?? 0}`])
        );
        setHasLoaded(true);
        setCases(data.cases);
        setPendingCount(data.pending_count);
        setLoadError('');
      })
      .catch(err => setLoadError(err instanceof Error ? err.message : 'Could not load cases'))
      .finally(() => setLoading(false));
    refreshTransfers();
  };

  useEffect(() => { refresh(); const t = setInterval(refresh, 15000); return () => clearInterval(t); }, []);

  const loadCase = async (id: string) => {
    setOpeningCase(true);
    try {
      const c = await api.doc.caseDetail(id);
      setSelectedCase(c);
    } catch (err) { setLoadError(err instanceof Error ? err.message : 'Could not open case'); }
    finally { setOpeningCase(false); }
  };

  const casePath = (id: string) => `/doctor?case=${encodeURIComponent(id)}`;
  const openCase = (id: string) => navigate(casePath(id));
  const closeReview = () => {
    if (selectedCase) navigate(casePath(selectedCase.id), {replace: true});
  };

  useEffect(() => {
    if (isProfile || isAdherence) return;
    const caseId = new URLSearchParams(location.search).get('case');
    if (!caseId) {
      setSelectedCase(null);
      return;
    }
    if (selectedCase?.id !== caseId) loadCase(caseId);
  }, [isProfile, isAdherence, location.search]);

  const handleReviewed = (updated: Case, message = '') => {
    setSelectedCase(updated);
    setReviewNotice(message);
    navigate(casePath(updated.id), {replace: true});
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
          <NavLink to="/doctor/adherence"><WorkspaceIcon name="patient" /> Patient adherence</NavLink>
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
      <main className="dash-main">
        <p className="dash-alert" role="note">AI screening support · Review model provenance and the original photograph. Record an independent clinical decision for every case.</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}
        {isProfile ? <DoctorProfile /> : isAdherence ? <PatientAdherence cases={cases} /> : <div className="dash-section">
        {forwardAlert && !isProfile && (
          <div className="dash-alert dash-alert-success forward-arrival-alert" role="status">
            <span>{forwardAlert}</span>
            <button type="button" className="button" onClick={() => setForwardAlert('')}>Dismiss</button>
          </div>
        )}
        {transferAlert && !isProfile && (
          <div className="dash-alert dash-alert-success forward-arrival-alert" role="status">
            <span>{transferAlert}</span>
            <button type="button" className="button" onClick={() => setTransferAlert('')}>Dismiss</button>
          </div>
        )}
        {outgoingStatus && !isProfile && (
          <div className="dash-alert forward-arrival-alert" role="status">
            <span>{outgoingStatus}</span>
            <button type="button" className="button" onClick={() => setOutgoingStatus('')}>Dismiss</button>
          </div>
        )}
          <div className="dash-section-header">
            <div><span className="queue-eyebrow">DOCTOR WORKSPACE</span><h1>Case Queue</h1><p className="queue-subtitle">A clear view of the patients who need your review.</p></div>
            <ModelReliability />
          </div>

          <TransferRequestsPanel
            incoming={incoming}
            outgoing={outgoing}
            onChanged={() => { refresh(); if (selectedCase) loadCase(selectedCase.id); }}
          />

          <ClinicalCaseQueue error={!hasLoaded ? loadError : ''} onRetry={() => { setLoading(true); refresh(); }} cases={cases} loading={loading} onOpen={openCase} />
        </div>}
      </main>

      {reviewNotice && <p className="dash-note" role="status">{reviewNotice}</p>}
      {/* Case detail / review modal */}
      {!isProfile && !isAdherence && selectedCase && !reviewMode && !transferCase && (
        <CaseResultCard
          key={selectedCase.id}
          c={selectedCase}
          role="doctor"
          onCaseUpdated={setSelectedCase}
          onClose={() => navigate('/doctor', { replace: true })}
          photoUrl={api.doc.imageUrl(selectedCase.id, 'photo')}
          heatmapUrl={api.doc.imageUrl(selectedCase.id, 'heatmap')}
          originalPhotoUrl={selectedCase.image_enhanced ? api.doc.imageUrl(selectedCase.id, 'original_photo') : undefined}
          onReview={() => navigate(`${casePath(selectedCase.id)}&review=1`, {replace: true})}
          onPdf={() => downloadPdf(selectedCase.id)}
          onTransfer={selectedCase.status === 'Pending' ? () => setTransferCase(selectedCase) : undefined}
          onCancelTransfer={
            selectedCase.open_transfer_request?.status === 'pending'
              ? async () => {
                  await api.doc.cancelTransfer(selectedCase.open_transfer_request!.id);
                  refresh();
                  loadCase(selectedCase.id);
                }
              : undefined
          }
        />
      )}
      {!isProfile && !isAdherence && user && selectedCase && reviewMode && !transferCase && (
        <DoctorReviewPanel
          c={selectedCase}
          owner={user.id}
          onClose={closeReview}
          onDone={handleReviewed}
          onTransfer={() => { closeReview(); setTransferCase(selectedCase); }}
          onCancelTransfer={
            selectedCase.open_transfer_request?.status === 'pending'
              ? async () => {
                  await api.doc.cancelTransfer(selectedCase.open_transfer_request!.id);
                  refresh();
                  loadCase(selectedCase.id);
                }
              : undefined
          }
        />
      )}
      {transferCase && (
        <TransferCaseModal
          caseItem={transferCase}
          onClose={() => setTransferCase(null)}
          onRequested={(request) => {
            setTransferCase(null);
            setOutgoingStatus(`Transfer pending to ${request.to_doctor_name}.`);
            refresh();
            if (selectedCase?.id === request.case_id) loadCase(request.case_id);
          }}
        />
      )}
    </div>
  );
}
