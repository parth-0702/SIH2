export function RuralNetwork() {


  return (
    <div className="rural-content">
      <div className="split">
        <div>
          <span className="micro">CASE ROUTING CONCEPT</span>
          <h2>From a centre<br />to a <em>doctor.</em></h2>
        </div>
        <p>
          The prototype assigns cases using stored centre locations and pending doctor queues. The diagram illustrates the intended workflow.
        </p>
      </div>

      <div className="network-map" role="img" aria-label="Conceptual network connecting six rural health centres to central screening and clinician review">
        <svg viewBox="0 0 1100 320">
          <defs>
            <radialGradient id="networkGlow">
              <stop stopColor="#4c94bf" stopOpacity=".2" />
              <stop offset="1" stopColor="#4c94bf" stopOpacity="0" />
            </radialGradient>
          </defs>
          <ellipse cx="550" cy="160" rx="260" ry="150" fill="url(#networkGlow)" />
          {[[100, 80], [240, 250], [340, 60], [760, 70], [880, 250], [1020, 120]].map(([x, y], i) => (
            <g key={x}>
              <path className="network-line" d={`M${x},${y} Q550,${y} 550,160`} style={{ animationDelay: `${i * -0.5}s` }} />
              <circle cx={x} cy={y} r="5" />
              <circle cx={x} cy={y} r="16" className="node-ring" />
              <text x={x} y={y + 36} textAnchor="middle">PHC 0{i + 1}</text>
            </g>
          ))}
          <circle cx="550" cy="160" r="53" className="network-core" />
          <circle cx="550" cy="160" r="66" className="node-ring" />
          <text x="550" y="157" textAnchor="middle" className="network-brand">NETRA SCREEN</text>
          <text x="550" y="177" textAnchor="middle">DISTRICT HUB</text>
        </svg>
      </div>

      <div className="care-path">
        {['Patient', 'Health centre', 'Retinal photo', 'Placeholder output', 'Case record', 'Doctor', 'Referral'].map((t, i) => (
          <span key={t}>
            <small>0{i + 1}</small>
            {t}
            {i < 6 && <b>→</b>}
          </span>
        ))}
      </div>

      <small className="safety-note">Conceptual diagram only. It does not represent connected hospitals or a deployed service.</small>
    </div>
  );
}
