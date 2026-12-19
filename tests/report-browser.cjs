// The server authorization matrix runs separately in public_report_pending_test.py.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {preview} = require('vite');

async function main() {
  const server = await preview({preview: {host: '127.0.0.1', port: 5191, strictPort: true}});
  let browser;
  try {
    browser = await chromium.launch({channel: process.env.NETRA_TEST_BROWSER || 'msedge'});
    const page = await browser.newPage({viewport: {width: 360, height: 800}});
    page.setDefaultTimeout(15000);
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    const token = require('node:crypto').randomUUID();
    await page.route('**/api/**', async route => {
      const request = route.request();
      const url = new URL(request.url());
      assert.ok(!url.href.includes(token));
      if (url.pathname === '/api/v1/patient/login') return route.fulfill({json: {token}});
      if (!url.pathname.startsWith('/api/public/report/') ||
          request.headers().authorization !== 'Bearer ' + token) {
        return route.fulfill({status: 401, json: {error: 'Sign in'}});
      }
      if (url.pathname.endsWith('/image')) return route.fulfill({
        path: 'docs/audit-assets/non_referable-original.png', contentType: 'image/png',
      });
      if (url.pathname.endsWith('/pdf')) return route.fulfill({body: '%PDF-1.4', contentType: 'application/pdf'});
      return route.fulfill({json: {report_id: 'SAMPLE', status: 'Reviewed', patient_name: 'Sample',
        has_photo: true, has_heatmap: true, ai_grade: 2, doctor_grade: 2, class_probabilities: {}}});
    });
    const url = 'http://127.0.0.1:5191/report/sample';
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    const email = page.locator('input[name=email]');
    await email.waitFor();
    assert.equal(await page.locator('.scan-report-page').count(), 0);
    await email.fill('sample@example.invalid');
    await page.locator('input[type=password]').fill(require('node:crypto').randomUUID());
    await page.locator('form button').click();
    await page.locator('.scan-report-page img').nth(1).waitFor();
    assert.equal(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]).includes('sample@example.invalid')), false);
    assert.equal(await page.evaluate(key => JSON.stringify([localStorage, sessionStorage]).includes(key), token), false);
    const download = page.waitForEvent('download');
    await page.locator('.scan-primary-action').click();
    assert.equal((await download).suggestedFilename(), 'netra-report.pdf');
    await page.reload({waitUntil: 'domcontentloaded'});
    await email.waitFor();
    assert.deepEqual(errors, []);
    console.log('Protected report sign-in, image, overlay, PDF and reload passed.');
  } finally {
    await browser?.close();
    server.httpServer.close();
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
