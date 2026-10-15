/**
 * Contract: HTTP responses must never be remapped to "Backend server is unavailable".
 * That phrase is reserved for transport failures (no HTTP response) and the Vite proxy
 * on('error') path.
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const apiSrc = fs.readFileSync(path.join(__dirname, '..', 'src', 'api.ts'), 'utf8');
const viteSrc = fs.readFileSync(path.join(__dirname, '..', 'vite.config.ts'), 'utf8');

function httpErrorMessage(status, body, requestUrl) {
  const server = typeof body.error === 'string' ? body.error
    : typeof body.message === 'string' ? body.message
    : '';
  if (server) return `HTTP ${status}: ${server}`;
  return `HTTP ${status}: Request failed (${requestUrl})`;
}

function networkFailureMessage(err, requestUrl) {
  const detail = err instanceof Error ? err.message : 'Network error';
  return `Backend server is unavailable (no response from ${requestUrl}). ${detail}`;
}

describe('api error mapping', () => {
  it('keeps HTTP 500 as HTTP status text, not unavailable', () => {
    const msg = httpErrorMessage(500, { error: 'The care service could not finish this request.' }, '/api/doc/cases/x/generate-ai-draft');
    assert.match(msg, /^HTTP 500:/);
    assert.doesNotMatch(msg, /Backend server is unavailable/);
  });

  it('keeps HTTP 503 proxy body text with status prefix', () => {
    const msg = httpErrorMessage(503, {
      error: 'Backend server is unavailable (no response from http://127.0.0.1:5001/api/doc/cases). ECONNREFUSED',
    }, '/api/x');
    assert.match(msg, /^HTTP 503:/);
    assert.match(msg, /ECONNREFUSED/);
  });

  it('uses unavailable only for genuine network failures', () => {
    const msg = networkFailureMessage(new TypeError('Failed to fetch'), '/api/doc/cases/x/generate-ai-draft');
    assert.match(msg, /^Backend server is unavailable \(no response from \/api\/doc\/cases\/x\/generate-ai-draft\)/);
    assert.match(msg, /Failed to fetch/);
  });

  it('api.ts exports the split helpers and does not map status>=500 to unavailable', () => {
    assert.match(apiSrc, /export function httpErrorMessage/);
    assert.match(apiSrc, /export function networkFailureMessage/);
    assert.doesNotMatch(apiSrc, /status\s*>=\s*500[\s\S]{0,80}unavailable/i);
    assert.doesNotMatch(apiSrc, /res\.status\s*>=\s*500[\s\S]{0,120}Backend server is unavailable/);
  });

  it('vite proxy unavailable message includes target URL and only runs on proxy error', () => {
    assert.match(viteSrc, /proxy\.on\('error'/);
    assert.match(viteSrc, /Backend server is unavailable \(no response from \$\{apiTarget\}\$\{path\}\)/);
  });
});
