import test from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULT_FILTERS, filterCases, submittedTime, localDateKey } from '../src/case-filters.ts';
const make = (id, date, urgent=0, status='Pending') => ({
  id, submitted_at: date, urgent, status, patient_name:`Patient ${id}`, patient_place:'North centre', health_worker_name:'Priya Sharma',
});
const cases = [make('a','2026-09-28T10:00:00Z'),make('b','2026-09-29T10:00:00Z',1),make('c','2026-09-30T10:00:00Z',1,'Reviewed'),make('d','2026-09-30T12:00:00Z',0,'Referred')];
const ids = (filters={}) => filterCases(cases,{...DEFAULT_FILTERS,...filters}).map(c=>c.id);
test('priority ordering is deterministic and never mutates the source queue',()=>{
  assert.deepEqual(ids(),['c','b','d','a']);
  assert.deepEqual(cases.map(c=>c.id),['a','b','c','d']);
});
test('priority, status and search combine rather than replace each other',()=>{
  assert.deepEqual(ids({priority:'urgent',status:'Pending',query:' PRIYA '}),['b']);
  assert.deepEqual(ids({priority:'routine',status:'Referred'}),['d']);
  assert.deepEqual(ids({query:'patient A'}),['a']);
  assert.deepEqual(ids({query:'missing'}),[]);
});
test('oldest and newest sorting override urgency ordering',()=>{
  assert.deepEqual(ids({sort:'oldest'}),['a','b','c','d']);
  assert.deepEqual(ids({sort:'newest'}),['d','c','b','a']);
});
test('date filters include both calendar endpoints in the displayed local timezone',()=>{
  const from = localDateKey(submittedTime(cases[1].submitted_at));
  const to = localDateKey(submittedTime(cases[3].submitted_at));
  assert.deepEqual(ids({from,to,sort:'oldest'}),['b','c','d']);
  assert.deepEqual(ids({from:to,to:from}),[]);
});
test('a single selected day includes its first and last millisecond',()=>{
  const day = new Date(2026,8,30);
  const end = new Date(2026,8,30,23,59,59,999);
  const following = new Date(2026,9,1);
  const data = [make('first',day.toISOString()),make('last',end.toISOString()),make('next',following.toISOString())];
  assert.deepEqual(filterCases(data,{...DEFAULT_FILTERS,from:'2026-09-30',to:'2026-09-30',sort:'oldest'}).map(c=>c.id),['first','last']);
});
test('backend UTC timestamps and invalid dates are handled consistently',()=>{
  assert.equal(submittedTime('2026-09-30 22:00:00'),Date.parse('2026-09-30T22:00:00Z'));
  assert.equal(localDateKey(NaN),'');
  const data = [make('bad','invalid'),cases[0]];
  assert.deepEqual(filterCases(data,DEFAULT_FILTERS).map(c=>c.id),['a','bad']);
  assert.deepEqual(filterCases(data,{...DEFAULT_FILTERS,from:'2026-01-01'}).map(c=>c.id),['a']);
});
test('empty queues and resetting all filters return the expected results',()=>{
  assert.deepEqual(filterCases([],DEFAULT_FILTERS),[]);
  assert.equal(filterCases(cases,{...DEFAULT_FILTERS}).length,cases.length);
});
