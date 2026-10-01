export function CapacityExplainer() {
  return <div className="capacity-explainer">
    <div className="split">
      <div className="scene-copy"><span className="micro">WORKSPACE FEATURES</span>
        <h2>Every case.<br /><em>One clear workflow.</em></h2>
        <p>Manage image submission, case assignment, doctor review and reports in dedicated workspaces for health workers and doctors.</p>
      </div>
      <div className="capacity-pillars-grid">
        <article className="capacity-card"><h3>Patient intake</h3><p>Record patient details and consent, upload retinal images and receive image-quality feedback before submitting a case.</p></article>
        <article className="capacity-card"><h3>Case assignment</h3><p>Assign cases using health-centre locations and doctor workloads, with the assignment reason saved alongside the case.</p></article>
        <article className="capacity-card"><h3>Doctor review</h3><p>Assigned doctors record their assessment, add notes and mark cases as reviewed or referred. Pending cases stay visible until reviewed.</p></article>
        <article className="capacity-card"><h3>Reports & records</h3><p>Keep the submitted image, review decision and referral notes together, with a downloadable report for each case.</p></article>
      </div>
    </div>
    <div className="model-availability" role="note">
      <span className="model-status-label">MODEL STATUS · TRAINED RESEARCH MODEL</span>
      <p>The connected EfficientNet-B4 model produces checkpoint-derived screening grades and predicted-class Grad-CAM attention maps. It has research-dataset evaluation but no clinical validation. Every output requires doctor review and must not be treated as a diagnosis.</p>
    </div>
  </div>;
}
