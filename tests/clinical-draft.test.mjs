import test from 'node:test';
import assert from 'node:assert/strict';
import { clinicalDraftFields } from '../src/clinical-draft.ts';
import { initialExerciseAssessment, toggleExercise } from '../src/exercise-context.ts';

test('applying a draft clears old targets and never puts citation objects in patient fields', () => {
  const result = clinicalDraftFields({clinical_findings: 'Review independently',
    approved_activities: [], sources: [{id: 'evidence'}], config: {exercise: {enabled: true}}});
  assert.equal(result.step_goal, '');
  assert.equal(result.prescription, '');
  assert.equal(result.approved_activities, '');
  assert.equal(result.clinical_findings, 'Review independently');
  assert.equal('sources' in result, false);
  assert.equal('config' in result, false);
});

test('structured activities enter editable form as a comma-separated value', () => {
  const result = clinicalDraftFields({approved_activities: ['walking', 'chair stand'], step_goal: 1200});
  assert.equal(result.approved_activities, 'walking, chair stand');
  assert.equal(result.step_goal, '1200');
});

test('exercise assessment defaults are unknown and toggles preserve other selections', () => {
  const assessment = initialExerciseAssessment({fall_risk: 'high'});
  assert.equal(assessment.fall_risk, 'high');
  assert.equal(assessment.foot_status, 'unknown');
  assert.equal(toggleExercise('walking', 'seated exercise', true), 'walking, seated exercise');
  assert.equal(toggleExercise('walking', 'walking', true), 'walking');
  assert.equal(toggleExercise('walking, seated exercise', 'walking', false), 'seated exercise');
});
