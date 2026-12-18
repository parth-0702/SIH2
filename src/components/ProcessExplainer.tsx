export function ProcessExplainer() {
  const steps = [
    ['Patient intake', 'A health worker records patient details and consent, then confirms which photo belongs to each eye.'],
    ['Image quality checks', 'The system checks image sharpness, brightness and field coverage. Failed checks request a retake; these checks do not establish diagnostic image quality.'],
    ['Model screening', 'The trained research model assigns a screening grade and generates a Grad-CAM attention map. These outputs support—but never replace—the doctor’s review.'],
    ['Doctor assignment', 'The case is assigned using the centre’s location and doctor workloads. The assignment reason is saved with the case.'],
    ['Review and report', 'The assigned doctor records a grade for each captured eye and adds notes, marks the case Reviewed or Referred, and makes a case report available for download.'],
  ];
  return <div className="process-explainer"><div className="split">
    <div className="scene-copy"><span className="micro">SCREENING & REFERRAL MANAGEMENT</span><h2>From image<br />to doctor <em>review.</em></h2><p>A shared workflow for health workers and doctors, from patient intake to a recorded review decision. The doctor makes the clinical decision.</p></div>
    <div className="process-steps-list">{steps.map(([title, desc], i) => <article key={title} className="process-step-card"><span className="process-step-badge">{i + 1}</span><h3 className="process-step-title">{title}</h3><p className="process-step-desc">{desc}</p></article>)}</div>
  </div></div>;
}
