export function ProcessExplainer() {
  const steps = [
    ['Image submission', 'A health worker records patient details and consent, then uploads a JPEG or PNG image.'],
    ['Image quality checks', 'OpenCV checks blur, brightness, and circular field coverage on the server. Failed checks request a retake. These heuristics do not establish that an image is a retina or clinically gradeable.'],
    ['Placeholder output', 'The prototype generates a dummy grade, dummy confidence, and illustrative heatmap. No trained classifier or lesion detector is running.'],
    ['Doctor assignment', 'Haversine distance and pending queue counts determine the assigned doctor. The routing reason is saved with the case.'],
    ['Review and report', 'The assigned doctor can confirm or change the grade, add notes, and mark the case Reviewed or Referred. A demonstration PDF is available for each case.'],
  ];
  return <div className="process-explainer"><div className="split">
    <div className="scene-copy"><span className="micro">SCREENING WORKFLOW PROTOTYPE</span><h2>From image<br />to doctor <em>review.</em></h2><p>A demonstration of case handling for health workers and doctors. Screening support tool. Not a diagnosis. The doctor makes the final decision.</p></div>
    <div className="process-steps-list">{steps.map(([title, desc], i) => <article key={title} className="process-step-card"><span className="process-step-badge">{i + 1}</span><h3 className="process-step-title">{title}</h3><p className="process-step-desc">{desc}</p></article>)}</div>
  </div></div>;
}
