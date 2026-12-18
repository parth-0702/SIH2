const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {createServer, preview} = require('vite');

async function main() {
  const options = {host: '127.0.0.1', port: Number(process.env.NETRA_TEST_PORT || 5187), strictPort: true};
  const origin = `http://${options.host}:${options.port}`;
  const dev = process.env.NETRA_TEST_DEV === '1';
  const server = dev ? await createServer({server: options}) : await preview({preview: options});
  if (dev) await server.listen();
  let browser;
  let page;
  try {
    browser = await chromium.launch({channel: process.env.NETRA_TEST_BROWSER || 'msedge', headless: true});
    const context = await browser.newContext();
    page = await context.newPage();
    page.on('pageerror', error => console.error(error.message));
    page.on('requestfailed', request => {
      if (request.url().startsWith(origin)) console.error(request.url(), request.failure()?.errorText);
    });
    page.setDefaultTimeout(dev ? 120000 : 30000);
    await context.route('https://fonts.googleapis.com/**', route => route.abort());
    const claims = Buffer.from(JSON.stringify({sub: '1', role: 'health_worker',
      exp: Math.floor(Date.now() / 1000) + 3600})).toString('base64url');
    await page.addInitScript(token => localStorage.setItem('netra_jwt', token), `header.${claims}.signature`);
    const uploads = [];
    await context.route('**/api/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/me')) {
        return route.fulfill({json: {role: 'health_worker', name: 'Demo worker', id: 1}});
      }
      if (path.endsWith('/geocode')) {
        return route.fulfill({json: {results: [{display_name: 'Rajkot, Gujarat, India', token: 'signed-place'}]}});
      }
      if (path.endsWith('/submit')) {
        uploads.push(route.request().postDataBuffer().toString('latin1'));
        if (uploads.length === 1) return route.fulfill({status: 503, json: {error: 'Temporarily unavailable'}});
        return route.fulfill({json: {id: 'synced-case'}});
      }
      return route.fulfill({json: []});
    });
    const url = origin + '/health-worker';
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    await page.getByRole('button', {name: 'Enable offline capture'}).click();
    await page.getByRole('button', {name: 'Download offline files'}).click();
    await page.getByRole('status').filter({hasText: 'Ready for offline capture.'}).waitFor();

    await context.setOffline(true);
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    await page.getByRole('heading', {name: 'New screening'}).waitFor();
    await page.getByLabel('Pseudonymous Patient ID').fill('PHC-015');
    await page.getByLabel('Patient Name').fill('Demo Patient');
    await page.getByLabel('Mobile Number').fill('1234567890');
    await page.getByLabel('Age *', {exact: true}).fill('55');
    await page.getByLabel('Diabetes Duration').fill('8');
    await page.getByLabel('Place / Village').fill('Rajkot');
    await page.getByLabel('Eyes captured').selectOption('right');
    await page.getByLabel('Why is the left eye missing?').fill('Single eye for demo');
    const file = page.locator('.eye-slot input[type=file]:not([capture])');

    const darkPhoto = await page.evaluate(() => {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 256;
      const ctx = canvas.getContext('2d');
      ctx.fillRect(0, 0, 256, 256);
      return canvas.toDataURL().split(',')[1];
    });
    await file.setInputFiles({name: 'dark.png', mimeType: 'image/png', buffer: Buffer.from(darkPhoto, 'base64')});
    await page.getByText(/Too dark/).waitFor();
    await page.getByText(/Too blurry/).waitFor();
    await page.getByText(/Too little of the retinal field/).waitFor();
    await file.setInputFiles('docs/audit-assets/non_referable-original.png');
    await page.getByText(/Passes on-device focus/).waitFor();
    await page.getByLabel(/I verified the patient/).check();
    await page.getByLabel(/I confirm the patient/).check();
    await page.getByRole('button', {name: 'Save for sync'}).click();
    await page.getByText('Pending sync', {exact: false}).waitFor();
    assert.equal(uploads.length, 0);

    await page.reload({waitUntil: 'domcontentloaded'});
    await page.getByText('Pending sync', {exact: false}).waitFor();
    await context.setOffline(false);
    await page.getByText('Upload will retry when the server is reachable.').waitFor();
    await page.getByRole('button', {name: 'Sync now'}).click();
    await page.getByText('1 capture synced.', {exact: true}).waitFor();
    assert.equal(await page.getByText('Pending sync', {exact: false}).count(), 0);
    assert.equal(uploads.length, 2);
    for (const upload of uploads) {
      assert.match(upload, /name="screening_patient_id"\r\n\r\nPHC-015/);
      assert.match(upload, /name="patient_age"\r\n\r\n55/);
      assert.match(upload, /name="diabetes_duration"\r\n\r\n8/);
      assert.match(upload, /name="place_token"\r\n\r\nsigned-place/);
      assert.match(upload, /name="right_photo"; filename="/);
    }
    const submissionId = upload => upload.match(/name="submission_id"\r\n\r\n([\w-]+)/)?.[1];
    assert.ok(submissionId(uploads[0]));
    assert.equal(submissionId(uploads[0]), submissionId(uploads[1]));
    console.log('Offline setup, retake guidance, durable queue, reconnect and retry passed.');
  } catch (error) {
    if (page) console.error(await page.evaluate(async () => ({
      text: document.body.innerText, url: location.href, online: navigator.onLine,
      scripts: [...document.scripts].map(script => script.src),
      controlled: Boolean(navigator.serviceWorker.controller),
      cache: (await (await caches.open('netra-capture')).keys()).map(request => request.url),
    })).catch(() => page.url()));
    throw error;
  } finally {
    await browser?.close();
    if (dev) await server.close();
    else server.httpServer.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
