import gradeLabels from '../../shared/dr-grades.json' with { type: 'json' };
export const grades = gradeLabels;
export type Quality = { focus: number; illumination: number; field: number; score: number; status: 'adequate' | 'borderline' | 'ungradeable'; feedback: string[] };
export type StructureResult = { status: 'available' | 'not_installed' | 'error'; masks?: Record<string, string>; message?: string; modelVersion?: string };
export type Prediction = { grade: number; probabilities: number[]; source: 'simulation' | 'model'; attention?: string; calibrated: boolean; referableProbability?: number; gradeName?: string; modelVersion?: string; imageQuality?: { status: string; focus: number; illumination: number; field: number }; vessels?: StructureResult; lesions?: StructureResult; landmarks?: { status: string; message?: string; opticDisc?: { x: number; y: number }; fovea?: { x: number; y: number }; opticDiscMask?: string }; reviewReasons?: string[]; inferenceImage?: 'original'; processingStatus?: string };
export type Review = { decision: 'approved' | 'reassess'; grade: number; notes: string; reviewer: string; at: string; seconds: number };
export type ScreeningCase = { id: string; patient: string; eye: 'OD' | 'OS'; centre: string; created: string; image: string; enhanced?: string; sampleGrade?: number; quality?: Quality; prediction?: Prediction; review?: Review; reviewDraft?: { grade: number; notes: string; reviewer: string }; audit: string[] };
export const workflowSteps = ['Capture', 'Analyze', 'Explain', 'Review', 'Report'];
export const workflowHashes = ['screening', 'analysis', 'explainability', 'review', 'report'];
export function lastAvailableStep(c?: ScreeningCase) {
  if (!c?.quality || c.quality.status === 'ungradeable') return 0;
  if (!c.prediction) return 1;
  return c.review?.decision === 'approved' ? 4 : 3;
}
export function resumeStep(c?: ScreeningCase) {
  const last = lastAvailableStep(c);
  return last === 3 && !c?.review ? 2 : last;
}
export function simulatedPrediction(grade: number): Prediction {
  const probabilities = [0, 1, 2, 3, 4].map(g => g === grade ? .88 : Math.abs(g - grade) === 1 ? .04 : .02);
  const sum = probabilities.reduce((a, b) => a + b, 0);
  return { grade, probabilities: probabilities.map(p => p / sum), source: 'simulation', calibrated: false };
}
export type Scenario = { centres: number; arrivals: number; bandwidth: number; imageMB: number; processing: number; workers: number; doctors: number; reviewSeconds: number; hours: number; days: number };
export const defaultScenario: Scenario = { centres: 24, arrivals: 40, bandwidth: 2, imageMB: 3, processing: 4.2, workers: 1, doctors: 4, reviewSeconds: 30, hours: 8, days: 250 };
export function simulate(s: Scenario) {
  const demand = s.centres * s.arrivals;
  const stages = [demand, Math.floor(s.bandwidth * 1e6 * s.hours * 3600 / (s.imageMB * 8e6)), Math.floor(s.workers * s.hours * 3600 / s.processing), Math.floor(s.doctors * s.hours * 3600 / s.reviewSeconds)];
  const completed = Math.min(...stages);
  return { demand, stages, completed, backlog: demand - completed, annual: completed * s.days, bottleneck: ['Acquisition', 'Bandwidth', 'Processing', 'Clinical review'][stages.indexOf(completed)], hourly: Array.from({ length: s.hours }, (_, i) => ({ hour: i + 1, acquired: Math.round(demand * (i + 1) / s.hours), reviewed: Math.round(completed * (i + 1) / s.hours) })) };
}
export function validationMetrics(rows: { truth: number; predicted: number; confidence?: number }[]) {
  const matrix = Array.from({ length: 5 }, () => Array(5).fill(0) as number[]);
  let tp = 0, tn = 0, fp = 0, fn = 0;
  for (const r of rows) { matrix[r.truth][r.predicted]++; if (r.truth >= 2) { if (r.predicted >= 2) tp++; else fn++; } else { if (r.predicted >= 2) fp++; else tn++; } }
  const bins = Array.from({ length: 10 }, () => ({ count: 0, confidence: 0, correct: 0 }));
  for (const r of rows) if (r.confidence !== undefined) { const b = bins[Math.min(9, Math.floor(r.confidence * 10))]; b.count++; b.confidence += r.confidence; b.correct += +(r.truth === r.predicted); }
  const n = bins.reduce((a, b) => a + b.count, 0);
  const ece = n ? bins.reduce((a, b) => a + (b.count ? Math.abs(b.correct / b.count - b.confidence / b.count) * b.count / n : 0), 0) : null;
  return { matrix, tp, tn, fp, fn, sensitivity: tp + fn ? tp / (tp + fn) : null, specificity: tn + fp ? tn / (tn + fp) : null, accuracy: rows.length ? rows.filter(r => r.truth === r.predicted).length / rows.length : null, ece };
}
export function parseValidation(text: string) {
  const lines = text.trim().split(/\r?\n/).filter(l => l.trim());
  const header = lines.shift()?.trim().toLowerCase().split(',').map(v => v.trim());
  if (!header || header[0] !== 'truth' || header[1] !== 'predicted') throw new Error('CSV must start with truth,predicted and optional confidence (0–1).');
  if (!lines.length) throw new Error('Add at least one labelled prediction.');
  return lines.map((line, i) => {
    const values = line.split(',').map(v => v.trim());
    const [truth, predicted, confidence] = values.map(Number);
    if (values.length < 2 || values.slice(0, 2).some(v => v === '') || ![truth, predicted].every(v => Number.isInteger(v) && v >= 0 && v <= 4)) throw new Error(`Row ${i + 2}: grades must be integers 0–4.`);
    if (values.length > 2 && (values[2] === '' || !Number.isFinite(confidence) || confidence < 0 || confidence > 1)) throw new Error(`Row ${i + 2}: confidence must be between 0 and 1.`);
    return { truth, predicted, confidence: values.length > 2 ? confidence : undefined };
  });
}
export function download(name: string, content: string, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([content], { type })); const a = document.createElement('a'); a.href = url; a.download = name; a.hidden = true; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 60000);
  window.dispatchEvent(new CustomEvent('retina-notice', { detail: `Download started: ${name}` }));
}
