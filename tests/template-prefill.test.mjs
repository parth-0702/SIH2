import test from 'node:test';
import assert from 'node:assert/strict';
import {applyTemplateDefaults, templatePlanDefaults} from '../src/template-prefill.ts';

test('template suggestions preserve doctor edits and existing plans', () => {
  const defaults = templatePlanDefaults({config: {exercise: {allowed_activities: ['walk']},
    monitoring: {steps_goal_default: 1000}, follow_up: {interval_days: 7}}});
  assert.equal(defaults.approved_activities, 'walk');
  const current = {approved_activities: 'chair rise', step_goal: '', follow_up_interval: ''};
  const next = applyTemplateDefaults(current, defaults, new Set(['approved_activities']), false);
  assert.equal(next.approved_activities, 'chair rise');
  assert.equal(next.step_goal, '1000');
  assert.deepEqual(applyTemplateDefaults(current, defaults, new Set(), true), current);
});
