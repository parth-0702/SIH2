const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('path');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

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

const apiPath = path.resolve(__dirname, '../src/api.ts');
require.cache[apiPath] = {
  id: apiPath,
  filename: apiPath,
  loaded: true,
  exports: {},
};

const {
  buildDraftRows,
  parseClinicalFindings,
  draftFieldStatus,
  humanFieldLabel,
} = require('../src/care-plan-draft.ts');
const { CarePlanDraftTable } = require('../src/components/CarePlanDraftTable.tsx');
const { CarePlanEvidenceTable } = require('../src/components/CarePlanEvidenceTable.tsx');
const { reviewSaveDisabledReason, isReviewSaveDisabled } = require('../src/review-save-reason.ts');
const { clearanceForSelectedActivities, hasUnavailableExerciseSelection } = require('../src/exercise-context.ts');

test('old exercise choices are flagged when current assessment withdraws permission', () => {
  const options = [
    {name: 'walking', selectable: true},
    {name: 'chair stand', selectable: false},
  ];
  assert.equal(hasUnavailableExerciseSelection('walking', options), false);
  assert.equal(hasUnavailableExerciseSelection('walking, chair stand', options), true);
  assert.equal(hasUnavailableExerciseSelection('seated exercise', options), true);
  assert.equal(hasUnavailableExerciseSelection('', options), false);
});

test('activity clearance is withdrawn when the last selected activity is removed', () => {
  assert.equal(clearanceForSelectedActivities('approved', ''), 'none');
  assert.equal(clearanceForSelectedActivities('limited', '  '), 'none');
  assert.equal(clearanceForSelectedActivities('approved', 'walking'), 'approved');
  assert.equal(clearanceForSelectedActivities('none', ''), 'none');
});

const samplePlan = {
  clinical_findings: 'Moderate NPDR findings. Missing or unverified: hba1c, blood pressure.',
  activity_clearance: 'none',
  activity_restrictions: 'Netra-Screen Grade 2–4 safety policy: no heavy weightlifting.',
  approved_activities: [],
  nutrition_guidance: 'Use the Diabetes Plate method.',
  glucose_instructions: 'Not specified',
  medication_schedule: 'None assigned',
  prescription: '',
  follow_up_interval: '3 months',
  referral_instructions: 'Not specified',
  precautions: 'Report new vision changes promptly.',
  custom_note: 'Extra field from API',
};

const sources = [
  {
    id: 'ada-moderate-retina-0-d2c917a71433',
    source_id: 'ada',
    title: 'Statement 2016',
    url: 'https://example.org/s2016',
    version_date: '2016-11',
    reviewed_at: '2026-10-15',
    section: 'Moderate versus severe retinopathy',
    excerpt: 'Avoid powerlifting and jumping when retinopathy is moderate or worse.',
    kind: 'guideline',
  },
  {
    id: 'ada-plate-0-f0a79d641128',
    source_id: 'ada',
    title: 'ADA Diabetes Plate — nutrition education',
    url: 'https://example.org/plate',
    version_date: '2026-05-14',
    reviewed_at: '2026-10-15',
    section: 'Diabetes Plate proportions and beverages',
    excerpt: 'Fill half the plate with non-starchy vegetables.',
    kind: 'guideline',
  },
];

const option = {
  id: 'opt-a',
  option_id: 'A',
  title: 'Conservative activity hold',
  emphasis: 'Prioritise retinal safety.',
  plan: samplePlan,
  sources,
  citation_ids: sources.map(s => s.id),
  field_citations: {
    activity_restrictions: [sources[0].id],
    nutrition_guidance: [sources[1].id],
  },
  available_context: { doctor_grade: 2 },
  missing_information: ['hba1c', 'blood_pressure'],
  safety_status: 'conservative',
};

const draft = {
  draft_id: 'draft-1',
  draft_only: true,
  options: [option],
  safety_audit: {
    contraindications_flagged: [],
    missing_vital_information: ['hba1c'],
    retinal_strain_risk_level: 'MODERATE',
    effective_grade: 2,
    grade_disagreement: false,
    notice: 'Draft only.',
  },
  collection_version: 'collection-abcdef0123456789',
  review_due: '2027-01-01',
  generation_mode: 'template_rag',
  retrieval_engine: 'local_passages',
  notice: 'Doctor review required.',
  policy: {
    id: 'local_policy',
    title: 'Netra-Screen conservative Grade 2–4 safety policy',
    kind: 'local_policy',
    text: 'Netra-Screen Grade 2–4 safety policy: no heavy weightlifting.',
  },
  exercise_recommendations: {
    age: null,
    effective_grade: 2,
    assessment: {},
    options: [],
    missing_information: [],
    hold_reasons: [],
    warnings: [],
    sources: [],
    notice: '',
    draft_only: true,
  },
};

test('buildDraftRows covers all eleven sections under expected group headers', () => {
  const rows = buildDraftRows(samplePlan, {}, draft.policy.text);
  const labels = rows.map(row => row.label);
  for (const expected of [
    'Clinical Findings', 'Activity Clearance', 'Activity Restrictions', 'Approved Activities',
    'Nutrition Guidance', 'Glucose Instructions', 'Medication Schedule', 'Prescription',
    'Follow Up Interval', 'Referral Instructions', 'Precautions',
  ]) {
    assert.ok(labels.includes(expected), `missing ${expected}`);
  }
  assert.equal(rows.find(r => r.key === 'clinical_findings')?.groupLabel, 'Clinical');
  assert.equal(rows.find(r => r.key === 'activity_restrictions')?.groupLabel, 'Activity');
  assert.equal(rows.find(r => r.key === 'nutrition_guidance')?.groupLabel, 'Nutrition & glucose');
  assert.equal(rows.find(r => r.key === 'prescription')?.groupLabel, 'Medication');
  assert.equal(rows.find(r => r.key === 'precautions')?.groupLabel, 'Follow-up & safety');
});

test('placeholder values receive Needs clinician input; safety policy text is detected', () => {
  assert.equal(draftFieldStatus('none'), 'Needs clinician input');
  assert.equal(draftFieldStatus('None assigned'), 'Needs clinician input');
  assert.equal(draftFieldStatus('Not specified'), 'Needs clinician input');
  assert.equal(draftFieldStatus([]), 'Needs clinician input');
  assert.equal(draftFieldStatus(''), 'Needs clinician input');
  assert.equal(
    draftFieldStatus(samplePlan.activity_restrictions, { policyText: draft.policy.text }),
    'Safety policy',
  );
  assert.equal(draftFieldStatus('Use the Diabetes Plate method.'), 'AI draft');
});

test('parseClinicalFindings splits findings and missing checklist; falls back on unexpected text', () => {
  const parsed = parseClinicalFindings(samplePlan.clinical_findings, ['hba1c', 'blood_pressure']);
  assert.match(parsed.findings, /Moderate NPDR/);
  assert.deepEqual(parsed.missing, ['hba1c', 'blood pressure']);
  assert.equal(parsed.usedFallback, false);

  const fallback = parseClinicalFindings('Unstructured blob without markers');
  assert.equal(fallback.findings, 'Unstructured blob without markers');
  assert.equal(fallback.usedFallback, true);
  assert.deepEqual(fallback.missing, []);
});

test('unknown extra fields land in Other without dropping text', () => {
  const rows = buildDraftRows(samplePlan);
  const extra = rows.find(row => row.key === 'custom_note');
  assert.ok(extra);
  assert.equal(extra.groupLabel, 'Other');
  assert.equal(extra.display, 'Extra field from API');
  assert.equal(humanFieldLabel('custom_note'), 'Custom Note');
});

test('CarePlanDraftTable renders group headers, badges, and citation markers matching evidence numbers', () => {
  const html = renderToStaticMarkup(
    React.createElement(CarePlanDraftTable, {
      option,
      draft,
      evidenceTableId: 'care-plan-evidence-opt-a',
    }),
  );
  assert.match(html, /Clinical/);
  assert.match(html, /Activity/);
  assert.match(html, /Nutrition &amp; glucose/);
  assert.match(html, /Medication/);
  assert.match(html, /Follow-up &amp; safety/);
  assert.match(html, /Other/);
  assert.match(html, /Needs clinician input/);
  assert.match(html, /AI draft/);
  assert.match(html, /Safety policy/);
  assert.match(html, /href="#care-plan-evidence-opt-a-row-1"/);
  assert.match(html, /href="#care-plan-evidence-opt-a-row-2"/);
  assert.match(html, /Template text, no citation/);
  assert.match(html, /\d+ of 12 sections need clinician input/);
});

test('CarePlanEvidenceTable numbers passages [1], [2] in display order', () => {
  const html = renderToStaticMarkup(
    React.createElement(CarePlanEvidenceTable, {
      sources,
      tableId: 'care-plan-evidence-opt-a',
    }),
  );
  assert.match(html, /id="care-plan-evidence-opt-a-row-1"/);
  assert.match(html, /id="care-plan-evidence-opt-a-row-2"/);
  assert.match(html, /\[1\]/);
  assert.match(html, /\[2\]/);
  assert.match(html, /Statement 2016/);
  assert.match(html, /ada-plate-0-f0a79d641128/);
});

test('review save disabled reason mirrors real gate conditions', () => {
  const base = { busy: false, generating: false, selectedOption: '', draftStale: false, approved: false };
  assert.equal(isReviewSaveDisabled(base), false);
  assert.equal(reviewSaveDisabledReason({ ...base, busy: true }), 'Saving in progress');
  assert.equal(reviewSaveDisabledReason({ ...base, generating: true }), 'Wait for draft generation to finish');
  assert.equal(
    reviewSaveDisabledReason({ ...base, selectedOption: 'opt-a', draftStale: true }),
    'Generate and apply a new draft — clinical context changed',
  );
  assert.equal(
    reviewSaveDisabledReason({ ...base, selectedOption: 'opt-a', approved: false }),
    'Tick approval to save',
  );
  assert.equal(isReviewSaveDisabled({ ...base, selectedOption: 'opt-a', approved: false }), true);
  assert.equal(isReviewSaveDisabled({ ...base, selectedOption: 'opt-a', approved: true }), false);
  assert.equal(reviewSaveDisabledReason({ ...base, selectedOption: 'opt-a', approved: true }), '');
});

test('numeric 0 with && renders stray 0; ternary fix does not', () => {
  const buggy = renderToStaticMarkup(React.createElement(React.Fragment, null, 0 && React.createElement('a', null, 'call')));
  assert.equal(buggy, '0');
  const fixed = renderToStaticMarkup(React.createElement(React.Fragment, null, 0 ? React.createElement('a', null, 'call') : null));
  assert.equal(fixed, '');
  const panelSource = fs.readFileSync(path.resolve(__dirname, '../src/components/DoctorReviewPanel.tsx'), 'utf8');
  assert.match(panelSource, /c\.urgent\s*\?/);
  assert.doesNotMatch(panelSource, /\{c\.urgent\s*&&/);
  const cardSource = fs.readFileSync(path.resolve(__dirname, '../src/components/CaseResultCard.tsx'), 'utf8');
  assert.match(cardSource, /role === 'doctor' && c\.urgent \?/);
  assert.doesNotMatch(cardSource, /role === 'doctor' && c\.urgent &&/);
});
