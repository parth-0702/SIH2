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
    const reportPath = '/api/public/report/sample';
    await page.route('**/api/**', async route => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.pathname.startsWith('/api/public/report/')) {
        assert.ok(url.pathname === reportPath || url.pathname.startsWith(reportPath + '/'));
        assert.equal(request.headers().authorization, undefined);
        assert.equal(request.headers().cookie, undefined);
      } else {
        assert.notEqual(url.pathname, '/api/v1/patient/login');
        return route.fulfill({status: 401});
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
    await page.locator('.scan-report-page img').nth(1).waitFor();
    assert.equal(await page.locator('input[type=password]').count(), 0);
    const download = page.waitForEvent('download');
    await page.locator('.scan-primary-action').click();
    assert.equal((await download).suggestedFilename(), 'netra-report.pdf');
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.locator('.scan-report-page img').nth(1).waitFor();
    assert.deepEqual(errors, []);
    console.log('Direct QR report, image, overlay, PDF and reload without login passed.');
  } finally {
    await browser?.close();
    server.httpServer.close();
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
