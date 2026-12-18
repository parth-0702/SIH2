const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

// Same TSX loader pattern as loading-states.test.cjs (no jsdom / Testing Library).
for (const extension of ['.tsx', '.ts']) {
  require.extensions[extension] = (module, filename) => {
    const compiled = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        jsx: ts.JsxEmit.ReactJSX,
        target: ts.ScriptTarget.ES2022,
        esModuleInterop: true,
      },
    });
    module._compile(compiled.outputText, filename);
  };
}

// Stub api.ts so importing PatientAdherence does not pull fetch helpers.
const apiPath = path.resolve(__dirname, '../src/api.ts');
require.cache[apiPath] = {
  id: apiPath,
  filename: apiPath,
  loaded: true,
  exports: {
    api: {
      doc: { patientSummary: async () => { throw new Error('not used in view tests'); } },
      hw: { patientSummary: async () => { throw new Error('not used in view tests'); } },
    },
  },
};

const { PatientAdherenceView } = require('../src/components/PatientAdherence.tsx');

const linkedCase = {
  id: 'case-abcd1234-ffff',
  patient_id: 'patient-1',
  patient_name: 'Test Patient',
  status: 'Reviewed',
};

const emptySummary = {
  patient_id: 'patient-1',
  case_id: 'case-abcd1234-ffff',
  activation_state: 'activated',
  last_sync_at: null,
  doctor_decision: {
    final_grade: 1,
    reviewed_at: '2026-10-10T00:00:00Z',
    plan_version: 1,
    follow_up_date: null,
  },
  patient_entered_observations: {
    exercise: [],
    glucose: [],
    hba1c: [],
    meal: [],
    steps: [],
    note: [],
  },
};

const filledSummary = {
  ...emptySummary,
  last_sync_at: '2026-10-15T03:09:47.341Z',
  doctor_decision: { ...emptySummary.doctor_decision, follow_up_date: '2026-11-01' },
  patient_entered_observations: {
    ...emptySummary.patient_entered_observations,
    exercise: [{ id: 'ex1', recorded_at: '2026-10-15T03:00:00Z', repetitions: 12, movement: 'blink' }],
    glucose: [{ id: 'gl1', recorded_at: '2026-10-14T08:00:00Z', value: 110, unit: 'mg/dL', context: 'fasting' }],
    hba1c: [],
  },
};

function render(overrides = {}) {
  return renderToStaticMarkup(React.createElement(PatientAdherenceView, {
    cases: [linkedCase],
    selectedPatient: 'patient-1',
    summary: null,
    error: '',
    loading: false,
    expandedKey: null,
    onSelectPatient() {},
    onToggleExpand() {},
    ...overrides,
  }));
}

test('empty metrics show banner and four No data cards', () => {
  const html = render({ summary: emptySummary });
  assert.match(html, /No patient entries in the last 7 days/);
  assert.match(html, /Follow-up · Not set/);
  const noData = html.match(/No data/g) || [];
  assert.equal(noData.length, 4);
  assert.match(html, /adherence-card-label">Exercise[\s\S]*?adherence-card-count">0/);
  assert.match(html, /adherence-card-label">Glucose[\s\S]*?adherence-card-count">0/);
  assert.match(html, /adherence-card-label">HbA1c[\s\S]*?adherence-card-count">0/);
  assert.doesNotMatch(html, /Has entries/);
  assert.doesNotMatch(html, /id="adherence-entries-panel"|class="[^"]*adherence-entries-panel/);
});

test('default render is collapsed; expandedKey renders full-width panel', () => {
  const collapsed = render({ summary: filledSummary, expandedKey: null });
  assert.match(collapsed, /View entries/);
  assert.equal((collapsed.match(/View entries/g) || []).length, 4);
  assert.match(collapsed, /aria-expanded="false"/);
  assert.doesNotMatch(collapsed, /id="adherence-entries-panel"/);
  assert.doesNotMatch(collapsed, /Hide entries|12 reps|110|mg\/dL/);
  assert.doesNotMatch(collapsed, /class="[^"]*adherence-entries-panel/);
  assert.match(collapsed, /adherence-card-label">Exercise[\s\S]*?Has entries[\s\S]*?adherence-card-count">1/);
  assert.match(collapsed, /adherence-card-label">Glucose[\s\S]*?Has entries[\s\S]*?adherence-card-count">1/);
  assert.match(collapsed, /adherence-card-label">HbA1c[\s\S]*?No data[\s\S]*?adherence-card-count">0/);
  assert.doesNotMatch(collapsed, /No patient entries in the last 7 days/);

  const expanded = render({ summary: filledSummary, expandedKey: 'exercise' });
  assert.match(expanded, /id="adherence-entries-panel"/);
  assert.match(expanded, /class="adherence-entries-panel"/);
  assert.match(expanded, /Exercise entries/);
  assert.match(expanded, /12 reps/);
  assert.match(expanded, /blink/);
  assert.match(expanded, /Hide entries/);
  assert.match(expanded, /aria-expanded="true"/);
  assert.doesNotMatch(expanded, /110/);

  const emptyPanel = render({ summary: filledSummary, expandedKey: 'hba1c' });
  assert.match(emptyPanel, /id="adherence-entries-panel"/);
  assert.match(emptyPanel, /No entries in the last 7 days\./);
});

test('synced steps populate the summary and show the source of each entry', () => {
  const summary = {
    ...emptySummary,
    patient_entered_observations: {
      ...emptySummary.patient_entered_observations,
      steps: [
        {id: 's1', count: 4250, source: 'health_connect', recorded_at: '2026-10-15T03:00:00Z'},
        {id: 's2', count: 0, source: 'manual', recorded_at: '2026-10-14T03:00:00Z'},
      ],
    },
  };
  const html = render({summary, expandedKey: 'steps'});
  assert.match(html, /adherence-card-label">Steps[\s\S]*?adherence-card-count">4,250/);
  assert.match(html, /Latest step count/);
  assert.match(html, /Steps entries/);
  assert.match(html, /<td>4,250<\/td><td>steps<\/td>[^<]*<td[^>]*>Health Connect/);
  assert.match(html, /<td>0<\/td><td>steps<\/td>[^<]*<td[^>]*>Manual entry/);
  assert.doesNotMatch(html, /No patient entries in the last 7 days/);
});

test('loading state shows visible status and hides metric cards', () => {
  const html = render({ loading: true, summary: filledSummary });
  assert.match(html, /Loading patient summary/);
  assert.match(html, /role="status"/);
  assert.doesNotMatch(html, /queue-metrics|Has entries|No data/);
});

test('error state shows the real error message', () => {
  const html = render({ error: 'Summary unavailable (503)', summary: null, loading: false });
  assert.match(html, /role="alert"/);
  assert.match(html, /Summary unavailable \(503\)/);
  assert.doesNotMatch(html, /queue-metrics|Loading patient summary/);
});
