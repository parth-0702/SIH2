import {useState} from 'react';
import {api, type Case, type PatientAdherence as Adherence} from '../api';

export default function PatientAdherence({cases, role = 'doctor'}: {cases: Case[]; role?: 'doctor' | 'health_worker'}) {
  const [summary, setSummary] = useState<Adherence | null>(null);
  const [error, setError] = useState('');
  const linked = cases.filter(c => c.patient_id);
  return <section className="dash-section"><h1>Patient adherence</h1>
    <p>Patient entered observations from the last 7 days. These entries are separate from the doctor’s plan.</p>
    <label className="dash-label">Linked patient
      <select defaultValue="" onChange={async e => {
        setSummary(null); setError('');
        if (!e.target.value) return;
        try {setSummary(await (role === 'doctor' ? api.doc.patientSummary(e.target.value) : api.hw.patientSummary(e.target.value)));}
        catch (err) {setError(err instanceof Error ? err.message : 'Could not load summary');}
      }}><option value="">Choose a patient</option>{linked.map(c => <option key={c.id} value={c.patient_id}>{c.patient_name} · {c.id.slice(0, 8)}</option>)}</select>
    </label>
    {linked.length === 0 && <p>No linked patients in your case queue yet.</p>}
    {error && <p className="dash-error" role="alert">{error}</p>}
    {summary && <div>
      <p>Account: {summary.activation_state} · Last entry sync: {summary.last_sync_at ?? 'none'}</p>
      <p>Doctor grade: {summary.doctor_decision.final_grade ?? 'not recorded'} · Plan version: {summary.doctor_decision.plan_version ?? 'none'} · Follow up: {summary.doctor_decision.follow_up_date ?? 'not set'}</p>
      {Object.entries(summary.patient_entered_observations).map(([kind, rows]) => <section key={kind} className="dash-section">
        <h2>{kind} ({rows.length})</h2>
        {rows.length ? rows.map((row, i) => <p key={String(row.id ?? i)}>{String(row.recorded_at ?? '')} · {row.value != null ? String(row.value) : row.steps != null ? String(row.steps) : row.activity != null ? String(row.activity) : 'Entry recorded'}</p>) : <p>No entries in the last 7 days.</p>}
      </section>)}
    </div>}
  </section>;
}
