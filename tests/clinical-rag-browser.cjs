/* NODE_PATH=<Playwright node_modules> node tests/clinical-rag-browser.cjs */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {spawn} = require('node:child_process');

(async () => {
  const base = 'http://127.0.0.1:5187';
  const python = fs.existsSync('services/backend/.rag/.venv/ready.flag')
    ? 'services/backend/.rag/.venv/Scripts/python.exe' : 'services/backend/.venv/Scripts/python.exe';
  const backend = spawn(path.resolve(process.env.MC2_PYTHON || python),
    ['tests/clinical_rag_browser_server.py'], {windowsHide: true, stdio: ['ignore', 'pipe', 'pipe']});
  let backendLog = '';
  backend.stdout.on('data', data => {backendLog = (backendLog + data.toString()).slice(-12000);});
  backend.stderr.on('data', data => {backendLog = (backendLog + data.toString()).slice(-12000);});
  const frontend = spawn(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', '5187', '--strictPort'],
    {env: {...process.env, VITE_API_TARGET: 'http://127.0.0.1:5107', VITE_API_BASE_URL: ''}, windowsHide: true, stdio: 'ignore'});
  let browser, page;
  const errors = [];
  const output = path.resolve('tmp/clinical-rag-browser');
  fs.mkdirSync(output, {recursive: true});
  const ready = async url => {
    for (let i = 0; i < 100; i++) {
      try { const response = await fetch(url); if(response.ok) return response; } catch {}
      await new Promise(resolve => setTimeout(resolve, 200));
    }
    throw Error(`Test server did not start: ${url}`);
  };
  try {
    const {token} = await (await ready('http://127.0.0.1:5107/__test/session')).json();
    await ready(base);
    browser = await chromium.launch({channel: process.env.MC2_BROWSER || 'msedge', headless: true});
    const context = await browser.newContext({viewport: {width: 1440, height: 1000}, reducedMotion: 'reduce'});
    await context.addInitScript(value => localStorage.setItem('netra_jwt', value), token);
    // Exercise the offline flow with system fonts, independent of Google Fonts availability.
    await context.route('https://fonts.googleapis.com/**', route => route.fulfill({contentType: 'text/css', body: ''}));
    page = await context.newPage();
    page.setDefaultTimeout(30000);
    page.setDefaultNavigationTimeout(30000);
    page.on('pageerror', err => errors.push(err.message));
    page.on('requestfailed', request => errors.push(`Network: ${request.url()} ${request.failure()?.errorText}`));
    await page.goto(base + '/doctor');
    await page.getByRole('button').filter({hasText: 'Synthetic RAG Patient'}).click();
    await page.getByRole('button', {name: 'Review Case ↗', exact: true}).click();
    await page.getByLabel('Your retinal grade').selectOption('3');
    await page.getByLabel('Clinical Note', {exact: true}).fill('Reviewed retinal findings');
    const patientDetails = page.getByText('Patient details for a more specific draft', {exact: false});
    await patientDetails.click();
    const bloodSugar = page.locator('input[name="glucose_mg_dl"]');
    await bloodSugar.fill('-5');
    assert.ok(await bloodSugar.evaluate(input => input.validity.rangeUnderflow));
    await page.getByRole('button', {name: 'Save Review', exact: false}).click();
    await page.locator('#review-glucose_mg_dl-error').waitFor();
    assert.ok(page.url().includes('review=1'));
    await bloodSugar.fill('124.5');
    assert.ok(await bloodSugar.evaluate(input => input.validity.valid));
    await page.getByText('Draft saved on this device.', {exact: true}).waitFor();
    await page.reload();
    await page.getByText('Draft restored.', {exact: true}).waitFor();
    assert.equal(await page.getByLabel('Your retinal grade').inputValue(), '3');
    assert.equal(await page.getByLabel('Clinical Note', {exact: true}).inputValue(), 'Reviewed retinal findings');
    await patientDetails.click();
    assert.equal(await bloodSugar.inputValue(), '124.5');
    await patientDetails.click();
    const exercises = page.getByRole('region', {name: 'Patient-specific exercise candidates'});
    await exercises.getByText('No exercise cleared', {exact:true}).waitFor();
    await exercises.scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'activity-pending.png')});
    await exercises.getByRole('button', {name:'Review safety checks'}).click();
    const checks = page.locator('#activity-checks');
    assert.equal(await checks.evaluate(el => el.open), true);
    assert.equal(await checks.locator('select').count(), 9);
    assert.equal(await page.getByRole('button', {name:'Mark all routine checks stable'}).count(), 0);
    assert.equal(await exercises.getByRole('checkbox', {name: 'Select Gentle walking', exact: true}).count(), 0);
    assert.equal(await page.getByLabel('Activity clearance').count(), 0);

    const assessments = {
      'Baseline activity': 'sedentary', 'Mobility': 'independent', 'Fall risk': 'assessed_low',
      'Foot health': 'assessed_no_ulcer', 'Cardiovascular status': 'assessed_stable',
      'Kidney status': 'assessed_stable', 'Blood pressure assessment': 'assessed_controlled',
      'Hypoglycemia risk': 'assessed_low', 'Retinal activity assessment': 'assessed_stable',
    };
    for (const [label, value] of Object.entries(assessments)) await checks.getByLabel(label, {exact: true}).selectOption(value);
    await page.getByText('Patient details for a more specific draft', {exact: false}).click();
    await page.getByLabel('Usual diet', {exact: true}).selectOption('vegan');
    await page.getByLabel('Foods the patient likes', {exact: true}).fill('Dal,');
    await page.getByLabel('Foods the patient avoids by choice', {exact: true}).fill('Potatoes,');
    await page.getByLabel('Current medicines', {exact: true}).fill('metformin, recorded second medicine');
    await page.getByLabel('Confirmed diagnosis', {exact: true}).fill('Type two diabetes');
    await exercises.getByRole('checkbox', {name: 'Select Gentle walking', exact: true}).check();
    assert.equal(await exercises.getByRole('checkbox', {name: 'Select Low-resistance stationary cycling', exact: true}).count(), 0);
    await page.getByRole('button', {name: 'Generate draft', exact: true}).click();
    const dialog = page.getByRole('dialog', {name: 'Review patient instructions'});
    await dialog.waitFor();
    assert.equal(await dialog.locator('.plan-picker button').count(), 0);
    assert.equal(await dialog.locator('.clinical-draft-option').count(), 1);
    await dialog.getByText('Retinal strain risk: CRITICAL', {exact: true}).waitFor();
    await dialog.getByRole('button', {name:'Show personalized wording'}).waitFor();
    await page.screenshot({path:path.join(output,'single-plan.png')});
    await dialog.getByRole('button', {name:'Show personalized wording'}).click();
    await dialog.getByText(/Gemini AI draft/).first().waitFor();
    assert.equal(await dialog.locator('.clinical-draft-option').count(), 1);
    await dialog.getByText('Choose:', {exact:true}).waitFor();
    await dialog.getByText('Sources & reasoning', {exact: false}).click();
    await dialog.getByText('All retrieved passages', {exact: false}).first().click();
    await page.screenshot({path: path.join(output, 'desktop-options.png'), fullPage: true});
    await dialog.getByRole('button', {name: 'Edit this plan'}).first().click();
    assert.equal(await dialog.count(), 0);
    assert.match(await page.getByLabel('Exercises to avoid', {exact: true}).inputValue(), /avoid heavy (?:weight)?lifting/i);
    assert.equal(await page.getByLabel('Activity clearance').count(), 0);
    assert.equal(await page.getByLabel('Patient-specific step goal', {exact: true}).count(), 0);
    await exercises.getByRole('checkbox', {name: 'Select Gentle walking', exact: true}).check();
    await page.getByLabel('Activity clearance', {exact:true}).waitFor();
    assert.ok((await page.locator('.activity-decision').innerText()).includes('walking'));
    await page.locator('#review-activity-section').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'activity-decision.png')});
    assert.equal(await page.getByLabel('Activity clearance', {exact: true}).inputValue(), 'none');
    await page.getByLabel('Activity clearance', {exact: true}).selectOption('approved');
    await exercises.getByRole('checkbox', {name: 'Select Gentle walking', exact: true}).uncheck();
    assert.equal(await page.getByLabel('Activity clearance').count(), 0);
    await exercises.getByRole('checkbox', {name: 'Select Gentle walking', exact: true}).check();
    await page.getByLabel('Activity clearance', {exact: true}).selectOption('approved');
    await page.getByLabel('Activity clearance', {exact:true}).selectOption('clear');
    assert.equal(await page.getByLabel('Activity clearance').count(), 0);
    await exercises.getByRole('checkbox', {name:'Select Gentle walking', exact:true}).check();
    await page.getByLabel('Activity clearance', {exact:true}).selectOption('approved');
    await page.getByText('Patient app settings', {exact: false}).first().click();
    const literacy = page.getByLabel('Show icon-led summaries in the patient app');
    const box = await literacy.boundingBox();
    assert.ok(box.width <= 24 && box.height <= 24, 'The profile checkbox must stay compact');
    await page.getByLabel('Food and drink', {exact: true}).fill('Doctor-edited food guidance.');
    assert.equal(await page.getByRole('button', {name: 'Save Review', exact: false}).isDisabled(), true);
    await page.getByText('Tick approval to save', {exact: true}).waitFor();
    await page.getByLabel('I reviewed and approve this edited care plan for the patient').check();
    await page.getByLabel('Food and drink', {exact: true}).fill('Doctor-edited food guidance. Final revision.');
    assert.equal(await page.getByLabel('I reviewed and approve this edited care plan for the patient').isChecked(), false);
    await page.getByLabel('I reviewed and approve this edited care plan for the patient').check();
    await page.route('**/api/doc/cases/*/review', route => route.fulfill({
      status: 500, json: {error: 'Temporary review failure'},
    }), {times: 1});
    await page.getByRole('button', {name: 'Save Review', exact: false}).click();
    await page.getByText('Temporary review failure', {exact: false}).waitFor();
    await page.reload();
    await page.getByText('Draft restored.', {exact: true}).waitFor();
    assert.equal(await page.getByLabel('Food and drink', {exact: true}).inputValue(), 'Doctor-edited food guidance. Final revision.');
    await page.getByLabel('I reviewed and approve this edited care plan for the patient').check();
    const reviewResponse = page.waitForResponse(r => r.url().endsWith('/review') && r.request().method() === 'POST', {timeout: 30000});
    await page.getByRole('button', {name: 'Save Review', exact: false}).click();
    const result = await reviewResponse;
    assert.equal(result.status(), 200, await result.text());
    const immediateRecord = page.getByRole('region', {name: 'Saved review and care plan'});
    await immediateRecord.getByText('Doctor-edited food guidance. Final revision.', {exact: true}).waitFor();
    assert.equal(await page.evaluate(async () => {
      const db = await new Promise((resolve, reject) => {
        const request = indexedDB.open('netra-offline-capture', 2);
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      try {
        return await new Promise((resolve, reject) => {
          const request = db.transaction('keys').objectStore('keys').getAllKeys();
          request.onsuccess = () => resolve(request.result.filter(key => String(key).includes(':review:')).length);
          request.onerror = () => reject(request.error);
        });
      } finally { db.close(); }
    }), 0);
    await immediateRecord.getByText('walking', {exact: true}).waitFor();
    await page.getByRole('button', {name: /^(Set|Edit) next appointment$/}).click();
    await page.getByLabel('Appointment date', {exact: true}).fill('2027-06-12');
    await page.getByLabel('Appointment notes for the patient').fill('Bring your eye report.');
    await page.getByRole('button', {name: 'Save appointment', exact: true}).click();
    await page.getByRole('region', {name: 'Next appointment'}).getByText('Bring your eye report.').waitFor();
    await page.reload();
    await page.getByRole('button', {name: 'Edit next appointment', exact: true}).click();
    assert.equal(await page.getByLabel('Appointment date', {exact: true}).inputValue(), '2027-06-12');
    assert.equal(await page.getByLabel('Appointment notes for the patient').inputValue(), 'Bring your eye report.');
    const headers = {Authorization: `Bearer ${token}`};
    const saved = await (await fetch('http://127.0.0.1:5107/api/doc/cases/rag-browser-case', {headers})).json();
    assert.equal(saved.care_plan.plan.nutrition_guidance, 'Doctor-edited food guidance. Final revision.');
    assert.deepEqual(saved.care_context.food_preferences, ['Dal']);
    assert.deepEqual(saved.care_context.avoided_foods, ['Potatoes']);
    assert.ok(saved.care_plan.suggestion.sources.length);
    assert.deepEqual(saved.care_plan.plan.approved_activities, ['walking']);
    assert.equal(saved.care_plan.exercise_assessment.foot_status, 'assessed_no_ulcer');
    assert.equal(saved.care_context.dietary_pattern, 'vegan');
    assert.deepEqual(saved.care_context.current_medications, ['metformin', 'recorded second medicine']);
    await page.goto(base + '/doctor');
    await page.getByRole('button').filter({hasText: 'Synthetic RAG Patient'}).click();
    await page.getByRole('region', {name: 'Saved review and care plan'}).getByText('Doctor-edited food guidance. Final revision.', {exact: true}).waitFor();
    await page.getByRole('button', {name: 'Update review and care plan', exact: true}).click();
    await page.getByLabel('Clinical Note', {exact: true}).fill('Updated clinical note for follow-up');
    await page.getByLabel('Food and drink', {exact: true}).fill('Updated nutrition after follow-up');
    const updateResponse = page.waitForResponse(r => r.url().endsWith('/review') && r.request().method() === 'POST');
    await page.getByRole('button', {name: 'Save Review', exact: false}).click();
    assert.equal((await updateResponse).status(), 200);
    const historyView = page.getByRole('region', {name: 'Saved review and care plan'});
    await historyView.getByText('Updated nutrition after follow-up', {exact: true}).waitFor();
    await historyView.getByLabel('View saved version').selectOption('1');
    await historyView.getByText('Doctor-edited food guidance. Final revision.', {exact: true}).waitFor();
    await historyView.getByText('Reviewed retinal findings', {exact: true}).waitFor();
    await historyView.getByText('Viewing an earlier saved version.', {exact: false}).waitFor();
    await page.screenshot({path: path.join(output, 'saved-review-history.png'), fullPage: true});
    await historyView.getByLabel('View saved version').selectOption('2');
    await historyView.getByText('Updated clinical note for follow-up', {exact: true}).waitFor();
    await page.getByRole('button', {name: 'Update review and care plan', exact: true}).click();
    await page.setViewportSize({width: 390, height: 844});
    await page.getByRole('button', {name: 'Generate draft', exact: true}).click();
    const mobileDialog = page.getByRole('dialog', {name: 'Review patient instructions'});
    await mobileDialog.waitFor();
    assert.equal(await mobileDialog.evaluate(el => el.scrollWidth > el.clientWidth + 1), false);
    await page.screenshot({path: path.join(output, 'mobile-options.png'), fullPage: true});
    await page.keyboard.press('Escape');
    await mobileDialog.waitFor({state: 'detached'});
    const mobileExercises = page.getByRole('region', {name: 'Patient-specific exercise candidates'});
    await mobileExercises.scrollIntoViewIfNeeded();
    assert.equal(await mobileExercises.evaluate(el => el.scrollWidth > el.clientWidth + 1), false);
    await page.screenshot({path: path.join(output, 'mobile-exercises.png'), fullPage: true});
    assert.deepEqual(errors, []);
    console.log('PASS: cited drafts, exercise picker, approval, immediate saved review, reopen, version history with original notes, desktop/mobile layout; no browser errors.');
    console.log('Screenshots:', output);
  } catch (err) {
    console.error(backendLog);
    await page?.screenshot({path: path.join(output, 'failure.png'), fullPage: true}).catch(() => {});
    throw err;
  } finally {
    await browser?.close();
    backend.kill(); frontend.kill();
  }
})().catch(err => {console.error(err); process.exitCode = 1;});
