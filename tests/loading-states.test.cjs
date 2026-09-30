const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

// Render the actual components without a browser or a network connection.
for (const extension of ['.tsx', '.ts']) {
  require.extensions[extension] = (module, filename) => {
    const compiled = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022, esModuleInterop: true },
    });
    module._compile(compiled.outputText, filename);
  };
}
const Queue = require('../src/components/ClinicalCaseQueue.tsx').default;
const { LogoLoader } = require('../src/components/LogoLoader.tsx');
const patient = { id: 'case-123', patient_name: 'Patient visible only after fetch', patient_place: 'Centre',
  status: 'Pending', urgent: 1, submitted_at: '2026-09-30T12:00:00Z' };
const render = props => renderToStaticMarkup(React.createElement(Queue, { cases: [], loading: false, onOpen() {}, ...props }));

test('pending queue shows the logo without records, zero counts or empty claims', () => {
  const html = render({ loading: true, cases: [patient] });
  assert.match(html, /Fetching your cases/);
  assert.match(html, /aria-busy="true"/);
  assert.doesNotMatch(html, /Patient visible|queue-metrics|queue is clear|of 0 cases/);
});
test('failed initial fetch shows retry and never claims an empty database', () => {
  const html = render({ error: 'Connection unavailable', onRetry() {} });
  assert.match(html, /Connection unavailable/);
  assert.match(html, /Retry/);
  assert.doesNotMatch(html, /queue is clear|queue-metrics|logo-loader/);
});
test('successful responses distinguish empty from populated results', () => {
  assert.match(render({}), /Your queue is clear/);
  const html = render({ cases: [patient] });
  assert.match(html, /Patient visible only after fetch/);
  assert.match(html, /1 of 1 cases/);
  assert.doesNotMatch(html, /logo-loader/);
});
test('logo loading status has accessible text and no pretend progress percentage', () => {
  const html = renderToStaticMarkup(React.createElement(LogoLoader, { label: 'Fetching data…', fullscreen: true, dark: true }));
  assert.match(html, /role="status"/);
  assert.match(html, /Fetching data/);
  assert.match(html, /logo-loader-dark/);
  assert.doesNotMatch(html, /aria-valuenow|[0-9]+%/);
});
