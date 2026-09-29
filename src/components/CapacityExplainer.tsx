export function CapacityExplainer() {
  return <div className="capacity-explainer"><div className="split">
    <div className="scene-copy"><span className="micro">PROTOTYPE STATUS</span>
      <h2>What is built.<br /><em>What remains.</em></h2>
      <p>This prototype connects image submission, server-side quality checks, case routing, doctor review, and report downloads.</p>
    </div>
    <div className="capacity-pillars-grid">
      <article className="capacity-card"><h3>Placeholder model</h3><p>No trained model is connected. Grades and confidence values are dummy outputs for testing the workflow. The generated heatmap is an illustration, not evidence of disease.</p></article>
      <article className="capacity-card"><h3>Clinical evaluation not performed</h3><p>No sensitivity, specificity, accuracy, or clinical benefit has been established for this prototype.</p></article>
      <article className="capacity-card"><h3>Routing rules</h3><p>Cases use the health worker centre's stored location and doctor pending queues. When all queues reach the configured threshold, routing uses the smallest queue. This is not a guaranteed capacity limit.</p></article>
      <article className="capacity-card"><h3>Doctor review</h3><p>Assigned doctors can record a grade, note, and review or referral decision. Pending cases remain pending until a doctor acts.</p></article>
    </div>
  </div></div>;
}
