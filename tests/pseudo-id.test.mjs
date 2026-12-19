import test from 'node:test';
import assert from 'node:assert/strict';
import { generatePseudoId, isValidPseudoId, PSEUDO_ID_PATTERN } from '../src/utils/pseudoId.ts';

test('generatePseudoId creates valid Crockford Base32 codes matching backend regex', () => {
  for (let i = 0; i < 100; i++) {
    const id = generatePseudoId();
    assert.match(id, /^NS-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/);
    assert.match(id, PSEUDO_ID_PATTERN);
    assert.equal(isValidPseudoId(id), true);
  }
});

test('generatePseudoId produces unique non-sequential codes', () => {
  const seen = new Set();
  for (let i = 0; i < 500; i++) {
    seen.add(generatePseudoId());
  }
  assert.equal(seen.size, 500);
});

test('generatePseudoId sanitizes custom prefixes and rejects invalid codes', () => {
  const id = generatePseudoId('phc-01!');
  assert.match(id, /^PHC01-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/);
  assert.equal(isValidPseudoId(''), false);
  assert.equal(isValidPseudoId('ab'), false);
  assert.equal(isValidPseudoId('bad id with spaces'), false);
  assert.equal(isValidPseudoId('PHC-015'), true);
});
