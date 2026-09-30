const steps = [
  {
    label: 'AT THE HEALTH CENTRE', title: 'A health worker submits the case',
    description: 'The patient’s details, consent and retinal photo are recorded at a primary health centre.',
    outcome: 'A case is created', icon: 'centre',
  },
  {
    label: 'IN NETRA-SCREEN', title: 'The system assigns a doctor',
    description: 'It checks the centre’s location and how many cases each doctor has waiting for review.',
    outcome: 'One doctor is assigned', icon: 'routing',
  },
  {
    label: 'WITH THE DOCTOR', title: 'The doctor reviews and records a decision',
    description: 'The assigned doctor reviews the case, adds notes and records a review or referral decision.',
    outcome: 'The health worker can view the report', icon: 'review',
  },
];

function RouteIcon({ kind }: { kind: string }) {
  return <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {kind === 'centre' ? <>
      <path d="M6 27V9h20v18M3 27h26M12 27v-7h8v7M13 5h6v8h-6z"/>
      <path d="M16 5v8M12 9h8"/>
    </> : kind === 'routing' ? <>
      <circle cx="7" cy="16" r="3"/><circle cx="25" cy="7" r="3"/><circle cx="25" cy="25" r="3"/>
      <path d="M10 16h5a4 4 0 0 0 4-4V7h3M15 16a4 4 0 0 1 4 4v5h3"/>
    </> : <>
      <rect x="7" y="5" width="19" height="24" rx="3"/><path d="M12 5V3h9v5h-9V5M12 16l3 3 6-7M12 24h9"/>
    </>}
  </svg>;
}

export function RuralNetwork() {
  return <div className="routing-explainer" aria-labelledby="routing-heading">
    <div className="routing-intro">
      <div><span className="micro">HOW A CASE REACHES A DOCTOR</span>
        <h2 id="routing-heading">From your health centre<br />to an <em>assigned doctor.</em></h2>
      </div>
      <p>After a health worker submits a screening, Netra-Screen assigns it to a doctor for review. Here is what happens next.</p>
    </div>
    <ol className="routing-steps" aria-label="Case assignment and review">
      {steps.map((step, index)=><li className="routing-step" key={step.icon}>
        <div className="routing-step-top"><span className="routing-icon"><RouteIcon kind={step.icon}/></span><span className="routing-number">0{index+1}</span></div>
        <span className="routing-step-label">{step.label}</span>
        <h3>{step.title}</h3><p>{step.description}</p>
        <div className="routing-outcome"><span aria-hidden="true">✓</span>{step.outcome}</div>
        {index < steps.length-1 && <span className="routing-connector" aria-hidden="true">→</span>}
      </li>)}
    </ol>
    <div className="routing-rules">
      <div className="routing-rules-title"><span className="micro">THE ASSIGNMENT RULE</span><h3>Which doctor gets the case?</h3></div>
      <div className="routing-rule"><span className="routing-rule-number">1</span><div><strong>Start with nearby doctors</strong><p>The system uses the health centre’s saved location and looks for the nearest doctor whose queue is below the configured limit.</p></div></div>
      <div className="routing-rule"><span className="routing-rule-number">2</span><div><strong>If every queue has reached the limit</strong><p>The case goes to the doctor with the fewest pending cases. It still needs a doctor’s review.</p></div></div>
    </div>
    <p className="routing-footnote">This diagram explains case assignment. It does not indicate that hospitals are connected to a live service.</p>
  </div>;
}
