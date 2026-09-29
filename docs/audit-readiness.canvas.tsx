import { useHostTheme, useState } from 'cursor/canvas';

const rows = [
 ['Data quality','PARTIALLY VERIFIED','APTOS 5,590 / IDRiD 516 / DRIVE 40 image paths discovered','Expert label audit and duplicate-content study absent'],
 ['Dataset diversity','PARTIALLY VERIFIED','APTOS clinics; Indian IDRiD; Dutch DRIVE','No device/demographic subgroup performance'],
 ['Model performance','PARTIALLY VERIFIED','Real checkpoint; historical n=749, sensitivity 69.81%','Repeated image-level development holdout; no clinical validation'],
 ['False-negative risk','VERIFIED','Historical 96/318 referable misses; fresh sample 3/15','Observed risk, not an acceptable deployment threshold'],
 ['False-positive behavior','PARTIALLY VERIFIED','Historical 57/431 non-referable false positives','No referral burden or clinical adjudication study'],
 ['Calibration','NOT VERIFIED','Fresh diagnostic sample ECE 0.1758, n=25','No independent calibration cohort; raw probabilities'],
 ['Image quality','PARTIALLY VERIFIED','Pixel measurements; controlled rejection tests pass','No expert-labelled gradability cohort; no natural rejection in bounded search'],
 ['Explainability','PARTIALLY VERIFIED','Four real API Grad-CAM outputs; background attention inspected','No causal, stability or clinician-usefulness validation'],
 ['Lesion analysis','PARTIALLY VERIFIED','Real model executes; saved Dice=0; four cases have empty masks','Empty masks cannot establish absence of disease'],
 ['Structure analysis','PARTIALLY VERIFIED','Stored vessel Dice=.2435, disc=.3695; real modules execute','Poor localization/segmentation; DRIVE FOV evaluation incomplete'],
 ['Human review','PARTIALLY VERIFIED','Separate AI/human grades and review-required state','No authenticated clinician or actual review in audit'],
 ['Privacy','NOT VERIFIED','Loopback default; explicit prototype notices','Images/IDs in localStorage and exports; no clinical access control'],
 ['Reliability','PARTIALLY VERIFIED','Build/tests pass; four API cases execute','No concurrent-load, cancellation or outage verification'],
 ['Reproducibility','PARTIALLY VERIFIED','Checkpoint hash; new seeds/config/split IDs recorded','Historical runs lack full lineage; legacy resume RNG absent'],
 ['Rural deployment','NOT VERIFIED','Local inference after assets installed','No portable-camera/field pilot or hardware power study'],
 ['Network resilience','NOT VERIFIED','Explicit request errors/timeouts','No durable queue, retries, idempotency or sync'],
 ['Scalability','PARTIALLY VERIFIED','Constant-rate capacity equations; warm serial API 2.63–3.54 s','No peak/load benchmark; images are not patients'],
 ['Monitoring','NOT VERIFIED','Basic health/file presence checks','No drift, subgroup, calibration or outcome monitoring'],
 ['External validation','BLOCKED','Messidor-2 folder empty; no external evaluation run','Requires independent labelled data and untouched protocol'],
 ['Clinical validation','BLOCKED','No prospective or clinician-utility study supplied','Engineering prototype; cannot establish clinical readiness'],
];

export default function Readiness() {
 const theme=useHostTheme(); const [filter,setFilter]=useState('ALL');
 return <main style={{background:theme.bg.editor,color:theme.text.primary,padding:24,fontFamily:'sans-serif',fontSize:14,lineHeight:1.5}}>
  <h1 style={{fontSize:24,marginBottom:8}}>Retinal screening: real-world readiness</h1>
  <p>29 September 2026 · Repository 5f7b666 plus audit fixes · No overall score</p>
  <section style={{borderLeft:`3px solid ${theme.accent.primary}`,paddingLeft:16,margin:'24px 0'}}>
   <h2 style={{fontSize:20}}>Working research pipeline; deployment evidence is insufficient</h2>
   <p>Historical evaluation missed 96 of 318 referable images and correctly graded none of 69 grade-4 images. Fresh real-image checks reproduced severity errors, empty lesion masks and orientation sensitivity.</p>
   <p style={{color:theme.text.secondary}}>VERIFIED means the stated evidence was checked. It does not mean the finding is favorable or the system is clinically safe.</p>
  </section>
  <label>Filter status <select value={filter} onChange={e=>setFilter(e.target.value)} style={{background:theme.bg.editor,color:theme.text.primary,border:`1px solid ${theme.stroke.primary}`,padding:8}}>{['ALL','VERIFIED','PARTIALLY VERIFIED','NOT VERIFIED','BLOCKED'].map(s=><option key={s}>{s}</option>)}</select></label>
  <div style={{overflowX:'auto',marginTop:20}}><table style={{borderCollapse:'collapse',width:'100%',textAlign:'left'}}>
   <caption style={{textAlign:'left',paddingBottom:12,color:theme.text.secondary}}>Evidence from local source inspection, stored evaluation sidecars, current tests and a selected 25-image APTOS audit. Historical metrics were not recomputed on all 749 images.</caption>
   <thead><tr>{['Area','Status','Evidence','Limitation'].map(c=><th key={c} style={{padding:10,borderBottom:`1px solid ${theme.stroke.primary}`}}>{c}</th>)}</tr></thead>
   <tbody>{rows.filter(r=>filter==='ALL'||r[1]===filter).map(r=><tr key={r[0]}>{r.map((cell,i)=><td key={i} style={{padding:10,verticalAlign:'top',borderBottom:`1px solid ${theme.stroke.tertiary}`,color:i===3?theme.text.secondary:theme.text.primary,fontWeight:i===0?600:400}}>{cell}</td>)}</tr>)}</tbody>
  </table></div>
  <h2 style={{fontSize:20,marginTop:28}}>Interpretation limits</h2>
  <p>No real clinician reviewed the evaluation cases. Natural ungradable data was not identified in the bounded search. No clinical confidence cutoff was invented, no model was retrained, and no checkpoint was replaced.</p>
  <p>Read docs/REAL_WORLD_AUDIT.md for the complete A–L report, source links, case IDs, fixes and next steps. Local case imagery/results are in git-ignored docs/audit-assets.</p>
 </main>;
}
