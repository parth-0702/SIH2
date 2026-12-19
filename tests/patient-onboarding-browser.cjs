// Isolated browser checks: synthetic invitation only, no real mail or patient data.
const { chromium } = require('playwright');
const { spawn, spawnSync } = require('node:child_process');
const path = require('node:path');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const root = path.resolve(__dirname, '..');
const preview = spawn(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', '5197', '--strictPort'], { cwd: root, stdio: 'ignore' });

(async () => {
  let browser;
  try {
    for (let n = 0; n < 40; n++) {
      try { if ((await fetch('http://127.0.0.1:5197')).ok) break; } catch {}
      await new Promise(resolve => setTimeout(resolve, 250));
    }
    browser = await chromium.launch({ channel: process.env.NETRA_TEST_BROWSER || 'msedge', headless: true });
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const patientPosts = [];
    await page.route('**/api/**', route => {
      if (route.request().method() === 'POST') patientPosts.push(route.request().url());
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"download_url":""}' });
    });
    await page.goto('http://127.0.0.1:5197/patient/start#action=activation&token=demo-token-not-valid');
    await page.getByRole('heading', { name: 'Welcome to your patient app.' }).waitFor();
    assert.equal(await page.getByRole('link', { name: 'Open Netra-Screen' }).getAttribute('href'), 'netrascreen://patient/activation?token=demo-token-not-valid');
    assert.equal(new URL(page.url()).hash, '');
    await page.getByText('App did not open?', { exact: true }).click();
    await page.getByRole('button', { name: 'Copy activation token' }).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    fs.mkdirSync(path.join(root, 'test-results'), { recursive: true });
    await page.screenshot({ path: path.join(root, 'test-results/patient-onboarding-mobile.png'), fullPage: true });
    await page.goto('http://127.0.0.1:5197/patient/start#action=claim&token=demo-token-not-valid');
    await page.getByRole('heading', { name: 'Link your new screening.' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Copy activation token' }).count(), 0);
    await page.goto('http://127.0.0.1:5197/patient/start#action=reset&token=demo-token-not-valid');
    await page.getByRole('heading', { name: 'Get back to your care.' }).waitFor();
    await page.goto('http://127.0.0.1:5197/patient/start#action=activation&token=invalid');
    await page.getByText('This guide alone cannot create an account.', { exact: false }).waitFor();
    assert.equal(await page.getByRole('link', { name: 'Open Netra-Screen' }).count(), 0);
    assert.deepEqual(patientPosts, []);
    assert.deepEqual(errors, []);
    const rendered = spawnSync(path.join(root, 'services/backend/.venv/Scripts/python.exe'), ['-c', 'import sys,json; sys.path.insert(0,"services/backend"); from patient_mail import build_patient_mail; print(json.dumps(build_patient_mail("demo-token-not-valid","activation")[2]))'], { cwd: root, env: { ...process.env, LOG_LEVEL: 'ERROR', PYTHONIOENCODING: 'utf-8' }, encoding: 'utf8' });
    assert.equal(rendered.status, 0, rendered.stderr);
    await page.setContent(JSON.parse(rendered.stdout));
    assert.equal(await page.getByRole('link', { name: 'Activate my account' }).count(), 1);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: path.join(root, 'test-results/patient-invitation-email-mobile.png'), fullPage: true });
    console.log('PASS: onboarding activation/claim/reset, invalid link, mobile layout, private fragment, no token consumption, email rendering.');
  } finally {
    if (browser) await browser.close();
    preview.kill();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
