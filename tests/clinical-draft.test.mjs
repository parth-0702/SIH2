import test from 'node:test';
import assert from 'node:assert/strict';
import { applyClinicalDraft, careContextPayload, careRequestError, clinicalDraftFields } from '../src/clinical-draft.ts';

test('care requests omit metadata and empty exclusions but retain explicit restrictions', () => {
  const context = {food_preferences: ['Dal'], food_allergies: ['Milk'], recent_vitals: {glucose_mg_dl: 104}};
  assert.deepEqual(careContextPayload({...context, unexpected: 1, avoided_foods: []}), context);
  const restricted = {...context, avoided_foods: ['Potatoes']};
  assert.deepEqual(careContextPayload({...restricted, unexpected: 1}), restricted);
  assert.match(careRequestError(new Error('HTTP 400: Invalid patient care context'), ''), /Restart the backend/);
});
import { initialExerciseAssessment, toggleExercise } from '../src/exercise-context.ts';

test('a new draft preserves doctor orders and resets activity clearance', () => {
  const orders = {follow_up_date:'2027-01-04', follow_up_interval:'doctor interval',
    prescription:'doctor order', medication_schedule:'doctor schedule', referral_instructions:'doctor referral'};
  const result = applyClinicalDraft({...orders, activity_clearance:'approved', step_goal:'123'},
    {clinical_findings:'Recorded findings', activity_clearance:'none', referral_instructions:'template'});
  for (const [key, value] of Object.entries(orders)) assert.equal(result[key], value);
  assert.equal(result.activity_clearance, 'none');
  assert.equal(result.step_goal, '');
  assert.equal(result.clinical_findings, 'Recorded findings');
});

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
