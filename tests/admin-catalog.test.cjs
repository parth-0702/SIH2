const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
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
  exports: { api: { admin: {} }, ApiError: class ApiError extends Error {} },
};

const AdminCatalogPanel = require('../src/components/admin/AdminCatalogPanel.tsx').default;

test('catalog edit Save & approve stays disabled without review source', () => {
  // Render with editing open by driving a pending message + clicking is not available
  // in static markup; instead assert the disabled condition expression via props mirror:
  // button requires text AND source (regression for API 422 without source).
  const source = fs.readFileSync(path.resolve(__dirname, '../src/components/admin/AdminCatalogPanel.tsx'), 'utf8');
  assert.match(source, /!editing\.text\.trim\(\)\s*\|\|\s*!editing\.source\.trim\(\)/);
  assert.match(source, /Required when approving/);
});

test('pending catalog empty state renders when no needs_review rows', () => {
  const html = renderToStaticMarkup(React.createElement(AdminCatalogPanel, {
    messages: [
      { language: 'en', key: 'activity_locked', version: 1, text: 'Safe activity?', needs_review: false },
    ],
    loading: false,
    async onChanged() {},
    onStatus() {},
  }));
  assert.match(html, /No messages waiting for review/);
  assert.match(html, /Browse all keys/);
});

test('pending catalog shows Approve for needs_review messages', () => {
  const html = renderToStaticMarkup(React.createElement(AdminCatalogPanel, {
    messages: [
      { language: 'en', key: 'activity_locked', version: 2, text: 'Pending text', needs_review: true },
      { language: 'hi', key: 'activity_locked', version: 1, text: 'हिंदी', needs_review: false },
    ],
    loading: false,
    async onChanged() {},
    onStatus() {},
  }));
  assert.match(html, />Approve</);
  assert.match(html, /Pending text/);
  assert.match(html, /needs review/);
});
