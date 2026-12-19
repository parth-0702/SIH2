// Run via scripts/verify.py --browser after npm run build.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { preview } = require('vite');

async function run() {
  assert.match(process.env.VITE_API_TARGET, /^http:\/\/127\.0\.0\.1:\d+$/);
  const server = await preview({preview: {host: '127.0.0.1', port: 5189, strictPort: true}});
  let browser;
  try {
    browser = await chromium.launch({channel: process.env.NETRA_TEST_BROWSER || 'msedge',
      args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']});
    const page = await browser.newPage({viewport: {width: 1280, height: 960}});
    page.setDefaultTimeout(15000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.route('https://**', r => r.abort());
    await page.addInitScript(token => localStorage.setItem('netra_jwt', token), process.env.TEST_DOCTOR);
    const initial = page.waitForResponse(r => r.url().endsWith('/api/doc/cases') && r.ok());
    await page.goto('http://127.0.0.1:5189/doctor');
    await initial;
    const started = performance.now();
    const upload = await page.request.post(process.env.VITE_API_TARGET + '/api/hw/submit', {
      headers: {Authorization: 'Bearer ' + process.env.TEST_WORKER},
      multipart: {patient_name: 'Synthetic Priority', patient_age: '50', diabetes_duration: '8',
        screening_patient_id: 'PHC-015', patient_mobile: '9876543210', consent: 'true',
        patient_place: 'Hyderabad Rural', place_token: process.env.TEST_PLACE,
        photo: {name: 'retina.png', mimeType: 'image/png',
          buffer: fs.readFileSync('docs/audit-assets/uncertain-original.png')}},
    });
    assert.equal(upload.status(), 201);
    const record = await upload.json();
    assert.ok(record.urgent);
    const button = name => page.getByRole('button', {name, exact: true});
    const row = page.getByRole('button').filter({hasText: 'Synthetic Priority'}).first();
    await row.waitFor({timeout: 60000});
    const queueSeconds = (performance.now() - started) / 1000;
    console.log('Urgent upload to visible queue row (seconds)', queueSeconds);
    assert.ok(queueSeconds < 60);
    await row.click();
    await button('Record visual walkthrough').click();
    await button('Start recording').click();
    await button('Stop & preview').waitFor();
    await page.waitForTimeout(3200); // Record several bursts of the synthetic microphone.
    await button('Stop & preview').click();
    await page.locator('.wt-align-photo').click({position: {x: 90, y: 117}});
    await button('Preview animated photo').click();
    await page.locator('.wt-pip-media video').waitFor();
    await button('Play').click();
    await page.waitForFunction(() => document.querySelector('video')?.currentTime > .5);
    await button('Pause').click();
    await button('1×').click();
    await page.locator('.wt-scrub').press('Home');
    await button('Play').click();
    await page.waitForFunction(() => document.querySelector('video')?.currentTime > 1.25);
    const drift = await page.evaluate(() => {
      const audio = document.querySelector('.wt-player audio');
      const video = document.querySelector('.wt-player video');
      if (video.paused || !video.muted || video.playbackRate !== 1.25) throw Error('Video stalled');
      return Math.abs(audio.currentTime - video.currentTime);
    });
    assert.ok(drift < .15);
    await button('Save for patient app').click();
    await page.getByText('Published patient walkthrough').waitFor();
    await page.locator('.wt-player video').waitFor();
    await page.getByText('Animated photo', {exact: true}).waitFor();
    await button('Play').click();
    await page.waitForFunction(() => document.querySelector('.wt-player video')?.currentTime > .5);
    assert.deepEqual(errors, []);
    console.log('Published local animation and playback passed. Sampled drift (seconds)', drift);
    fs.writeFileSync('tmp/doctor-browser.json', JSON.stringify({queueSeconds, drift}));
  } finally {
    await browser?.close();
    server.httpServer.close();
  }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
