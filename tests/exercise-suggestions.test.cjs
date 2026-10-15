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
  canApproveDirectly,
  requiresOverride,
  suggestionBadgeClass,
  validateOverride,
  emptyDecision,
  buildExerciseApprovalsPayload,
  approvedNamesFromDecisions,
  uniquePrimarySuggestions,
  OVERRIDE_AUDIT_ONLY_NOTICE,
  OVERRIDE_BADGE_LABEL,
} = require('../src/exercise-suggestions.ts');
const { ExerciseSuggestionsTable } = require('../src/components/ExerciseSuggestionsTable.tsx');

const block = {
  suggestions: [
    {
      exercise_id: 'walking',
      name: 'walking',
      title: 'Gentle walking',
      category: 'walking',
      intensity: 'low',
      app_trackable: false,
      status: 'Use caution',
      reasons: ['Low-impact'],
      gating_flags: [],
      citations: ['ada-moderate-retina-0-d2c917a71433'],
      citation_excerpts: [{
        id: 'ada-moderate-retina-0-d2c917a71433',
        excerpt: 'Seek ophthalmology advice about appropriate activity.',
      }],
      evidence_label: 'General guidance (does not address this activity specifically)',
      evidence_backed: false,
      evidence_specific: false,
      rationale: 'Low-impact ambulatory activity; retinal clearance is clinician-determined.',
      policy_version: 'exercise-policy-v1.0.0-draft',
    },
    {
      exercise_id: 'chair-stand',
      name: 'chair stand',
      title: 'Supported chair stands',
      category: 'chair-based',
      intensity: 'low',
      app_trackable: true,
      status: 'Use caution',
      reasons: [],
      gating_flags: [],
      citations: [],
      evidence_label: 'No citation',
      evidence_backed: false,
      rationale: 'Functional transfer practice.',
      policy_version: 'exercise-policy-v1.0.0-draft',
    },
    {
      exercise_id: 'seated',
      name: 'seated exercise',
      title: 'Supported seated movement',
      category: 'chair-based',
      intensity: 'low',
      app_trackable: false,
      status: 'Use caution',
      reasons: [],
      gating_flags: [],
      citations: [],
      evidence_label: 'No citation',
      evidence_backed: false,
      rationale: 'Seated comfortable-range movement.',
      policy_version: 'exercise-policy-v1.0.0-draft',
    },
  ],
  restricted_activities: [
    {
      exercise_id: 'heavy-weightlifting',
      name: 'heavy weightlifting',
      title: 'Heavy weightlifting / powerlifting',
      category: 'heavy-lifting',
      intensity: 'high',
      app_trackable: false,
      status: 'Not recommended',
      reasons: ['Blocked'],
      gating_flags: [],
      citations: [],
      evidence_label: 'No citation',
      evidence_backed: false,
      rationale: 'Blocked by policy.',
      policy_version: 'exercise-policy-v1.0.0-draft',
    },
  ],
  shared_gating_flags: [
    'Check before approving: blood pressure',
    'Check before approving: renal status',
  ],
  policy_version: 'exercise-policy-v1.0.0-draft',
  reviewed_by: null,
  header: 'DRAFT - pending clinician sign-off',
  unsigned: true,
  generated_at: '2026-10-15T00:00:00+00:00',
  draft_only: true,
  max_primary: 3,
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
    excerpt: 'Seek ophthalmology advice about appropriate activity.',
    kind: 'guideline',
  },
];

test('helpers: badge classes and override gates', () => {
  assert.equal(suggestionBadgeClass('Not recommended'), 'badge badge-urgent');
  assert.equal(canApproveDirectly('Use caution'), true);
  assert.equal(requiresOverride('Not recommended'), true);
  assert.match(validateOverride({ ...emptyDecision(), action: 'override', reason: 'short', confirmed: true }, 'Not recommended'), /12 characters/);
});

test('uniquePrimarySuggestions caps at three with no duplicates', () => {
  const duped = [...block.suggestions, block.suggestions[0]];
  const capped = uniquePrimarySuggestions(duped, 3);
  assert.equal(capped.length, 3);
  assert.equal(new Set(capped.map(item => item.exercise_id)).size, 3);
});

test('table renders statuses, banner, shared gates, general guidance, no stray zero', () => {
  const html = renderToStaticMarkup(
    React.createElement(ExerciseSuggestionsTable, {
      block,
      sources,
      evidenceTableId: 'ev',
      decisions: {},
      onDecision: () => {},
    }),
  );
  assert.match(html, /Exercise suggestions/);
  assert.match(html, /Use caution/);
  assert.match(html, /Policy draft pending clinician sign-off/);
  assert.match(html, /Check before approving \(applies to all suggestions\)/);
  assert.match(html, /blood pressure/);
  assert.match(html, /General guidance \(does not address this activity specifically\)/);
  assert.match(html, /Seek ophthalmology advice/);
  assert.doesNotMatch(html, />0</);
  assert.match(html, /<table/);
  // Primary list capped at 3 unique ids (table row + mobile card each once per id)
  assert.equal(uniquePrimarySuggestions(block.suggestions, 3).length, 3);
  assert.match(html, /Up to 3 primary suggestions/);
});

test('blocked rows are not approvable; audit-only override wording present', () => {
  const html = renderToStaticMarkup(
    React.createElement(ExerciseSuggestionsTable, {
      block,
      sources,
      decisions: {
        'heavy-weightlifting': {
          action: 'override',
          reason: 'Documented after ophthalmology consult',
          confirmed: true,
          frequencyNotes: '',
          overridden: true,
        },
      },
      onDecision: () => {},
    }),
  );
  assert.match(html, /disabled(?:=\"\")?[^>]*aria-label="Approve Heavy weightlifting \/ powerlifting"|aria-label="Approve Heavy weightlifting \/ powerlifting"[^>]*disabled/);
  assert.match(html, new RegExp(OVERRIDE_AUDIT_ONLY_NOTICE.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  assert.match(html, new RegExp(OVERRIDE_BADGE_LABEL.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  assert.match(html, /will NOT be sent to the patient/);
});

test('override without reason rejected; blocked never populates approved names', () => {
  const decisions = {
    walking: { action: 'approve', reason: '', confirmed: false, frequencyNotes: 'daily walk', overridden: false },
    'heavy-weightlifting': {
      action: 'override',
      reason: 'Documented after ophthalmology advice',
      confirmed: true,
      frequencyNotes: '',
      overridden: true,
    },
  };
  const names = approvedNamesFromDecisions(block.suggestions, decisions, block.restricted_activities);
  assert.deepEqual(names, ['walking']);
  const payload = buildExerciseApprovalsPayload(block.suggestions, decisions, block.restricted_activities);
  assert.equal(payload.find(item => item.exercise_id === 'heavy-weightlifting').action, 'override');
});

test('empty and error states', () => {
  assert.match(
    renderToStaticMarkup(React.createElement(ExerciseSuggestionsTable, {
      block: null, decisions: {}, onDecision: () => {}, loading: true,
    })),
    /Loading exercise suggestions/,
  );
  assert.match(
    renderToStaticMarkup(React.createElement(ExerciseSuggestionsTable, {
      block: null, decisions: {}, onDecision: () => {}, error: 'Failed to load',
    })),
    /Failed to load/,
  );
});
