import { useState } from 'react';
import { api, type SimulationResult } from '../api';
import { GRADE_LABELS } from '../dash-utils';
import { LogoLoader } from './LogoLoader';

export default function SimulationPanel({ onChange }: { onChange: () => void }) {
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [running, setRunning] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [error, setError] = useState('');

  const run = async () => {
    setRunning(true); setError(''); setResult(null);
    try {
      const res = await api.simulate();
      setResult(res); onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Simulation failed');
    } finally {
      setRunning(false);
    }
  };

  const clear = async () => {
    setClearing(true); setError('');
    try {
      await api.simulateClear(); onChange();
      setResult(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Clear failed');
    } finally {
      setClearing(false);
    }
  };

  const maxAssigned = result ? Math.max(...result.distribution.map(d => d.assigned)) : 1;

  return (
    <div className="dash-section">
      {running && <LogoLoader fullscreen label="Simulating patient routing…" />}
      {clearing && <LogoLoader fullscreen label="Clearing simulated cases…" />}
      <div className="dash-section-header">
        <h1>SIMULATED routing cases</h1>
        <span className="dash-count">Real routing logic · 100 fake patients</span>
      </div>

      <div className="sim-info">
        <p>
          This generates <strong>100 randomly located simulated patients</strong> and runs them through
          the same Haversine routing algorithm used for real cases. Doctors are assigned by proximity,
          with overflow spillover when a queue reaches the configured pending-case threshold. If all queues are full, the smallest queue is used. These cases enter doctor queues and are marked SIMULATED. Grades and confidence are random; no photos or quality checks are involved.
        </p>
        <div className="sim-actions">
          <button id="sim-run-btn" className="button primary" onClick={run} disabled={running || clearing}>
            {running ? '⏳ Running simulation…' : '▶ Simulate 100 Patients'}
          </button>
          <button id="sim-clear-btn" className="button" onClick={clear} disabled={clearing || running}>
            {clearing ? 'Clearing…' : '🗑 Clear Simulated Data'}
          </button>
        </div>
        {error && <p className="dash-error">{error}</p>}
      </div>

      {result && (
        <div className="sim-results">
          <div className="sim-summary-row">
            <div className="sim-stat">
              <strong>{result.total}</strong><span>total cases</span>
            </div>
            <div className="sim-stat">
              <strong>{result.overflow_count}</strong><span>overflow events</span>
            </div>
            <div className="sim-stat">
              <strong>{result.distribution.reduce((a, d) => Math.max(a, d.assigned), 0)}</strong>
              <span>largest assignment count in this run</span>
            </div>
          </div>

          <h3 className="sim-section-title">Distribution by Doctor</h3>
          <div className="sim-bars">
            {result.distribution.map(d => (
              <div key={d.doctor_id} className="sim-bar-row">
                <div className="sim-bar-label">
                  <strong>{d.doctor_name}</strong>
                  <small>{d.place_name}</small>
                </div>
                <div className="sim-bar-track">
                  <div
                    className={`sim-bar-fill ${d.assigned >= result.overflow_threshold ? 'sim-bar-overflow' : ''}`}
                    style={{ width: `${(d.assigned / maxAssigned) * 100}%` }}
                  />
                </div>
                <span className="sim-bar-num">{d.assigned}</span>
              </div>
            ))}
          </div>

          <h3 className="sim-section-title">Grade Distribution</h3>
          <div className="sim-grade-table">
            <table>
              <thead>
                <tr>
                  <th>Grade</th><th>Label</th><th>Count</th>
                </tr>
              </thead>
              <tbody>
                {[0,1,2,3,4].map(g => {
                  const count = (result.results as { grade: number }[]).filter(r => r.grade === g).length;
                  return (
                    <tr key={g}>
                      <td>Grade {g}</td>
                      <td>{GRADE_LABELS[g]}</td>
                      <td><strong>{count}</strong></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <details><summary>Routing decisions for this run</summary>{result.results.map(r => <p key={r.case_id}><strong>SIMULATED · {r.case_id.slice(0, 8)}</strong>: {r.routing_note}</p>)}</details>
          <p className="sim-note">
            All simulated cases are marked clearly. Use "Clear Simulated Data" to remove them.
          </p>
        </div>
      )}
    </div>
  );
}
