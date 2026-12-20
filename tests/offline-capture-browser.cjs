const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {createServer, preview} = require('vite');
const {writeFileSync} = require('node:fs');

async function readOfflineStorage(page, writeLegacy = false) {
  return page.evaluate(async writeLegacy => {
    const db = await new Promise((resolve, reject) => {
      const request = indexedDB.open('netra-offline-capture', 2);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(['captures', 'keys'], writeLegacy ? 'readwrite' : 'readonly');
        const store = tx.objectStore('captures');
        const capture = store.getAll();
        const key = tx.objectStore('keys').get('capture-v2');
        capture.onsuccess = () => {
          if (!writeLegacy) return;
          const [row] = capture.result;
          const original = row.photos.right.original;
          store.put({
            id: row.id, owner: row.owner, createdAt: row.createdAt,
            form: {screening_patient_id: 'PHC-015', patient_name: 'Demo Patient', patient_mobile: '1234567890',
              patient_place: 'Rajkot', patient_age: '55', diabetes_duration: '8', place_token: '',
              consent: true, patient_email: '', email_consent: false},
            capture: {mode: 'right', reason: 'Single eye for demo', override: '', confirmed: true,
              right: {file: new File([original], 'Demo Patient OD.png', {type: original.type}), qualityIssues: []}},
          });
        };
        tx.onabort = () => reject(tx.error);
        tx.oncomplete = () => {
          const [row] = capture.result;
          resolve(row ? {
            fields: Object.keys(row).sort(), version: row.version,
            nonExtractableKey: key.result?.extractable === false,
            anonymousPhoto: row.photos?.right.original instanceof Blob && !(row.photos.right.original instanceof File),
            ciphertext: row.payload ? Array.from(new Uint8Array(row.payload)) : [],
          } : null);
        };
      });
    } finally { db.close(); }
  }, writeLegacy);
}

async function auditCaptureWithLighthouse(url, port) {
  const {snapshot} = require('lighthouse');
  const {connect} = require('puppeteer-core');
  const chrome = await connect({browserURL: `http://127.0.0.1:${port}`});
  try {
    const pages = await Promise.all(chrome.browserContexts().map(context => context.pages()));
    const page = pages.flat().find(candidate => candidate.url() === url);
    assert.ok(page, 'Lighthouse could not locate the authenticated capture page');
    const {lhr} = await snapshot(page, {flags: {onlyCategories: ['accessibility'], logLevel: 'error'}});
    writeFileSync('tmp/phase2-lighthouse.json', JSON.stringify(lhr));
    const score = Math.round(lhr.categories.accessibility.score * 100);
    console.log(`360px Lighthouse capture accessibility: ${score}/100`);
    assert.ok(score >= 90);
  } finally {
    await chrome.disconnect();
  }
}

async function main() {
  const options = {host: '127.0.0.1', port: Number(process.env.NETRA_TEST_PORT || 5187), strictPort: true};
  const origin = `http://${options.host}:${options.port}`;
  const dev = process.env.NETRA_TEST_DEV === '1';
  const server = dev ? await createServer({server: options}) : await preview({preview: options});
  if (dev) await server.listen();
  let browser;
  let page;
  const debugPort = Number(process.env.NETRA_LIGHTHOUSE_PORT || 0);
  try {
    browser = await chromium.launch({
      channel: process.env.NETRA_TEST_BROWSER || 'msedge', headless: true,
      args: debugPort ? [`--remote-debugging-port=${debugPort}`] : [],
    });
    const context = await browser.newContext({viewport: {width: 360, height: 800}, reducedMotion: 'reduce'});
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
    await page.addInitScript(() => {
      window.spokenAlerts = [];
      window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
      speechSynthesis.getVoices = () => ['en-IN', 'hi-IN', 'te-IN'].map(lang => ({lang}));
      const BrowserAudio = window.Audio;
      window.Audio = function () { return window.lastAudio = new BrowserAudio(); };
      speechSynthesis.speak = alert => window.spokenAlerts.push({lang: alert.lang, text: alert.text});
    });
    const uploads = [];
    let finishRetry;
    const retryResponse = new Promise(resolve => { finishRetry = resolve; });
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
        await retryResponse;
        return route.fulfill({json: {id: 'synced-case'}});
      }
      return route.fulfill({json: []});
    });
    const url = origin + '/health-worker';
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    const guide = page.getByRole('dialog', {name: 'Quick onboarding guide'});
    await guide.getByText('Step 1 of 5').waitFor();
    for (let step = 2; step <= 5; step++) {
      await guide.getByRole('button', {name: 'Next step'}).click();
      await guide.getByText(`Step ${step} of 5`).waitFor();
    }
    await guide.getByRole('button', {name: 'Start screening'}).click();
    await page.getByRole('button', {name: 'Quick onboarding guide'}).click();
    await guide.getByText('Step 1 of 5').waitFor();
    await guide.getByRole('button', {name: 'Skip guide'}).click();
    if (debugPort) await auditCaptureWithLighthouse(url, debugPort);
    await page.getByRole('button', {name: 'Enable offline capture'}).click();
    await page.getByRole('button', {name: 'Download offline files'}).click();
    await page.getByRole('status').filter({hasText: 'Ready for offline capture.'}).waitFor();

    await context.setOffline(true);
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    await page.getByRole('heading', {name: 'New screening'}).waitFor();
    if (process.env.NETRA_CHECK_AXE === '1') {
      await page.addScriptTag({path: require.resolve('axe-core/axe.min.js')});
      const violations = await page.evaluate(async () => {
        const results = await window.axe.run({
          runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']},
        });
        return results.violations.map(({id, impact, nodes}) => ({id, impact, targets: nodes.map(node => node.target)}));
      });
      console.log('360px axe accessibility results:', JSON.stringify(violations));
      assert.deepEqual(violations.filter(item => item.impact === 'critical'), []);
    }
    await page.getByRole('textbox', {name: /Pseudonymous Patient ID/}).fill('PHC-015');
    await page.getByLabel('Patient Name').fill('Demo Patient');
    await page.getByLabel('Mobile Number').fill('1234567890');
    await page.getByLabel('Age *', {exact: true}).fill('55');
    await page.getByLabel('Diabetes Duration').fill('8');
    await page.getByLabel('Place / Village').fill('Rajkot');
    await page.getByLabel('Eyes captured').selectOption('right');
    await page.getByLabel('Why is the left eye missing?').fill('Single eye for demo');
    const file = page.locator('.eye-slot input[type=file]:not([capture])');
    assert.equal(await page.getByRole('button', {name: 'Open live camera'}).count(), 0);
    assert.equal(await page.locator('.eye-slot input[capture="environment"]').count(), 1);
    assert.equal(await file.count(), 1);
    await page.getByText('Take photo', {exact: true}).waitFor();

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
    for (const [label, language, locale] of [['తెలుగు', 'te', 'te-IN'], ['हिन्दी', 'hi', 'hi-IN']]) {
      await page.getByRole('button', {name: label}).click();
      assert.equal(await page.locator('html').getAttribute('lang'), language);
      await page.locator('.eye-slot .r5-listen-btn').click();
      assert.equal(await page.evaluate(() => window.spokenAlerts.at(-1).lang), locale);
      assert.ok(await page.evaluate(() => !/Too dark/.test(window.spokenAlerts.at(-1).text)));
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 360));
    }
    await page.getByRole('button', {name: 'English'}).click();
    await page.evaluate(() => { speechSynthesis.getVoices = () => []; });
    for (const [label, lang] of [['English', 'en'], ['తెలుగు', 'te'], ['हिन्दी', 'hi']]) {
      await page.getByRole('button', {name: label}).click();
      await page.locator('.eye-slot .r5-listen-btn').click();
      await page.waitForFunction(code => window.lastAudio?.currentTime > 0.1 &&
        window.lastAudio.src.includes('/alerts/' + code + '/'), lang);
    }
    assert.equal(await page.evaluate(async () => {
      const cache = await caches.open('netra-capture');
      const audio = new AudioContext();
      const alerts = (await cache.keys()).filter(key => key.url.includes('/alerts/'));
      for (const key of alerts) {
        const decoded = await audio.decodeAudioData(await (await cache.match(key)).arrayBuffer());
        if (decoded.duration < 0.5 || !decoded.getChannelData(0).some(value => Math.abs(value) > 0.05)) {
          throw Error('Silent or truncated alert ' + key.url);
        }
      }
      await audio.close();
      return alerts.length;
    }), 27);
    await page.getByRole('button', {name: 'English'}).click();
    await file.setInputFiles('docs/audit-assets/non_referable-original.png');
    await page.getByText(/Passes on-device focus/).waitFor();
    await page.getByLabel(/I confirm the patient/).check();
    await page.getByText('Draft saved on this device.', {exact: true}).waitFor();
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.getByText('Draft restored.', {exact: true}).waitFor();
    assert.equal(await page.getByLabel('Patient Name').inputValue(), 'Demo Patient');
    assert.equal(await page.getByLabel('Age *', {exact: true}).inputValue(), '55');
    assert.equal(await page.getByLabel('Eyes captured').inputValue(), 'right');
    assert.ok(await page.getByLabel(/I confirm the patient/).isChecked());
    await page.getByText(/Passes on-device focus/).waitFor();
    await page.getByRole('button', {name: 'Save for sync'}).click();
    await page.getByText('Pending sync', {exact: false}).waitFor();
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.getByRole('heading', {name: 'New screening'}).waitFor();
    assert.equal(await page.getByLabel('Patient Name').inputValue(), '');
    const syncButton = page.getByRole('button', {name: 'Sync now'});
    assert.ok(await syncButton.isDisabled());
    assert.equal(uploads.length, 0);
    const saved = await readOfflineStorage(page);
    assert.deepEqual(saved.fields, ['createdAt', 'id', 'nonce', 'owner', 'payload', 'photos', 'version']);
    assert.equal(saved.nonExtractableKey, true);
    assert.equal(saved.anonymousPhoto, true);
    assert.ok(!Buffer.from(saved.ciphertext).includes(Buffer.from('Demo Patient')));

    // Recreate the previous release's record format before reopening the capture page.
    await readOfflineStorage(page, true);
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.getByText('Pending sync', {exact: false}).waitFor();
    const migrated = await readOfflineStorage(page);
    assert.equal(migrated.version, 2);
    assert.deepEqual(migrated.fields, saved.fields);
    assert.equal(migrated.anonymousPhoto, true);
    assert.notDeepEqual(migrated.ciphertext, saved.ciphertext);
    await context.setOffline(false);
    await page.getByText('Upload will retry when the server is reachable.').waitFor();
    await page.emulateMedia({reducedMotion: 'no-preference'});
    try {
      await syncButton.click();
      const syncingButton = page.getByRole('button', {name: 'Syncing…'});
      await syncingButton.waitFor();
      assert.ok(await syncingButton.isDisabled());
      assert.equal(await syncingButton.locator('svg').evaluate(icon => getComputedStyle(icon).animationName), 'offline-capture-spin');
      await page.emulateMedia({reducedMotion: 'reduce'});
      assert.equal(await syncingButton.locator('svg').evaluate(icon => getComputedStyle(icon).animationName), 'none');
    } finally {
      finishRetry();
    }
    await page.getByText('1 capture synced.', {exact: true}).waitFor();
    assert.equal(await page.locator('.offline-capture-progress').count(), 0);
    assert.equal(await page.getByText('Pending sync', {exact: false}).count(), 0);
    assert.equal(uploads.length, 2);
    assert.equal(await readOfflineStorage(page), null);
    for (const upload of uploads) {
      assert.match(upload, /name="screening_patient_id"\r\n\r\nPHC-015/);
      assert.match(upload, /name="patient_name"\r\n\r\nDemo Patient/);
      assert.match(upload, /name="patient_age"\r\n\r\n55/);
      assert.match(upload, /name="diabetes_duration"\r\n\r\n8/);
      assert.match(upload, /name="place_token"\r\n\r\nsigned-place/);
      assert.match(upload, /name="right_photo"; filename="/);
    }
    const submissionId = upload => upload.match(/name="submission_id"\r\n\r\n([\w-]+)/)?.[1];
    assert.ok(submissionId(uploads[0]));
    assert.equal(submissionId(uploads[0]), submissionId(uploads[1]));
    const flagged = {id: 'synced-case', patient_name: 'Demo Patient', patient_place: 'Rajkot',
      patient_age: 55, status: 'Pending', submitted_at: new Date().toISOString(),
      ai_grade: 3, ai_confidence: .91, urgent: true, model_mode: 'trained', explanation_type: 'gradcam',
      uncertainty: {flagged: false, reasons: [], margin: .4, normalized_entropy: .3},
      events: [{event_type: 'doctor_assigned', created_at: new Date().toISOString(), detail: 'Doctor assigned'}]};
    await page.route('**/api/hw/cases**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/image')) return route.fulfill({path: 'docs/audit-assets/non_referable-original.png'});
      return route.fulfill({json: path.endsWith('/cases') ? [flagged] : flagged});
    });
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => { speechSynthesis.getVoices = () => []; });
    for (const [label, lang] of [['English', 'en'], ['తెలుగు', 'te'], ['हिन्दी', 'hi']]) {
      await page.getByRole('button', {name: label}).click();
      await page.locator('.case-card').first().click();
      const listen = page.locator('.r5-voice-alert .r5-listen-btn');
      await listen.click();
      await page.waitForFunction(code => window.lastAudio?.currentTime > 0.1 &&
        window.lastAudio.src.endsWith('/alerts/' + code + '/urgent.mp3'), lang);
      if (lang !== 'en') {
        assert.doesNotMatch(await page.locator('body').innerText(), /How certain is the model|Doctor assigned|Priority review/);
      }
      await page.keyboard.press('Escape');
      await listen.waitFor({state: 'detached'});
    }
    console.log('360px capture, native photo option, onboarding, three-language result and QC playback, 27 clips, encrypted queue migration and offline retry passed.');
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
