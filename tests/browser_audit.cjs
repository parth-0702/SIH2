/* Run with NODE_PATH pointing to a Playwright installation and the isolated API running. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn}=require('node:child_process');

(async () => {
  const runDir=path.resolve('tmp',`browser-audit-${Date.now()}`);
  fs.mkdirSync(runDir,{recursive:true});
  const backend=spawn(path.resolve('services/backend/.venv/Scripts/python.exe'),['services/backend/app.py'],{env:{...process.env,PORT:'5101',DB_PATH:path.join(runDir,'test.db'),UPLOAD_DIR:path.join(runDir,'uploads')},stdio:'ignore',windowsHide:true});
  const frontend=spawn(process.execPath,['node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5180','--strictPort'],{env:{...process.env,VITE_API_TARGET:'http://127.0.0.1:5101'},stdio:'ignore',windowsHide:true});
  const base='http://127.0.0.1:5180';
  async function ready(url) {for(let i=0;i<100;i++){try{await fetch(url);return;}catch{}await new Promise(r=>setTimeout(r,200));}throw Error('Server did not start: '+url);}
  await ready('http://127.0.0.1:5101/api/me'); await ready(base);
  const browser = await chromium.launch({channel:'msedge',headless:true});
  const errors=[];
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  const hw=await context.newPage(); hw.on('pageerror',e=>errors.push(e.message));
  const out=path.resolve('tmp/audit');
  fs.mkdirSync(out,{recursive:true});
  try {
    await hw.goto(base);
    await hw.getByRole('link',{name:'Login',exact:true}).waitFor();
    await hw.locator('.logo-loader-fullscreen').waitFor({state:'hidden'});
    assert.equal(await hw.getByRole('link',{name:'Open your workspace'}).count(),1,'Closing section opens the workspace');
    assert.doesNotMatch(await hw.locator('body').innerText(),/SIH|90%|85%|100%|latency|bandwidth|lossless|edge.first|clinical accountability/i);
    await hw.screenshot({path:path.join(out,'landing.png')});
    await hw.getByRole('link',{name:'Login',exact:true}).click();
    await hw.getByLabel('Username').fill('priya.hw');
    await hw.getByLabel('Password',{exact:true}).fill(process.env.DEMO_WORKER_PASSWORD);
    await hw.getByLabel('Role',{exact:true}).selectOption('doctor');
    await hw.getByRole('button',{name:'Sign in'}).click();
    await hw.getByRole('alert').filter({hasText:'Invalid credentials'}).waitFor();
    await hw.getByLabel('Role',{exact:true}).selectOption('health_worker');
    await hw.getByRole('button',{name:'Sign in'}).click();
    await hw.waitForURL('**/health-worker');
    await hw.goto(base+'/doctor');
    await hw.waitForURL('**/health-worker');
    await hw.getByRole('button',{name:'New Screening'}).first().click();
    await hw.getByLabel('Patient Name').fill('Browser Audit Patient');
    await hw.getByLabel('Mobile Number').fill('9876543210');
    await hw.getByLabel('Place / Village').fill('Hyderabad, Telangana');
    await hw.getByLabel('Age *',{exact:true}).fill('45');
    await hw.getByRole('button',{name:'Find village location'}).click();
    await hw.getByRole('group',{name:'Matching patient locations'}).getByRole('button').first().click();
    assert.equal(await hw.locator('#hw-submit-btn').isDisabled(),true);
    await hw.getByRole('checkbox').check();
    await hw.locator('input[type=file]').setInputFiles({name:'corrupt.png',mimeType:'image/png',buffer:Buffer.from('not an image')});
    await hw.locator('#hw-submit-btn').click();
    await hw.getByRole('alert').filter({hasText:'Invalid JPEG/PNG'}).waitFor();
    await hw.locator('input[type=file]').setInputFiles(path.join(out,'synthetic-quality-fixture.png'));
    const submit=hw.waitForResponse(r=>r.url().endsWith('/api/hw/submit')&&r.status()===201);
    await hw.locator('#hw-submit-btn').click();
    const c=await (await submit).json();
    await hw.getByRole('dialog').waitFor();
    assert.equal(await hw.getByRole('dialog').locator('img').count(),2);
    await hw.waitForFunction(()=>[...document.querySelectorAll('[role=dialog] img')].every(i=>i.complete&&i.naturalWidth>0));
    await hw.screenshot({path:path.join(out,'health-worker-result.png')});
    const pdfDownload=hw.waitForEvent('download');
    await hw.getByRole('button',{name:'Download PDF Report'}).click();
    await (await pdfDownload).saveAs(path.join(out,'browser-case.pdf'));
    assert.equal(fs.readFileSync(path.join(out,'browser-case.pdf')).subarray(0,4).toString(),'%PDF');
    await hw.getByRole('button',{name:'Close',exact:true}).click();
    assert.match(await hw.locator('body').innerText(),/Doctor notified in-app/);

    const docContext=await browser.newContext({viewport:{width:1440,height:1000}});
    const doc=await docContext.newPage();doc.on('pageerror',e=>errors.push(e.message));
    await doc.goto(base+'/login');
    await doc.getByLabel('Role',{exact:true}).selectOption('doctor');
    await doc.getByLabel('Username').fill('arjun.doc');
    await doc.getByLabel('Password',{exact:true}).fill(process.env.DEMO_DOCTOR_PASSWORD);
    await doc.getByRole('button',{name:'Sign in'}).click();
    await doc.waitForURL('**/doctor');
    await doc.goto(base+'/health-worker');await doc.waitForURL('**/doctor');
    await doc.getByRole('button').filter({hasText:'Browser Audit Patient'}).first().click();
    await doc.getByRole('button',{name:'Show placeholder heatmap'}).click();
    await doc.waitForFunction(()=>[...document.querySelectorAll('[role=dialog] img')].every(i=>i.complete&&i.naturalWidth>0));
    assert.equal(await doc.locator('a[href="tel:9876543210"]').count()>=1,true);
    await doc.getByText('Image quality info',{exact:true}).click();
    await doc.screenshot({path:path.join(out,'doctor-detail.png')});
    await doc.getByRole('button',{name:'Review Case'}).click();
    await doc.getByLabel('Doctor grade').selectOption('2');
    await doc.getByLabel('Clinical Note',{exact:true}).fill('Browser test override. Synthetic test image.');
    await doc.locator('#doc-submit-review').click();
    await doc.getByRole('dialog').getByText('Reviewed',{exact:true}).waitFor();
    await hw.getByRole('button').filter({hasText:'Browser Audit Patient'}).filter({hasText:'Reviewed'}).waitFor({timeout:22000});
    await doc.getByRole('button',{name:'Close',exact:true}).click();
    // A second case exercises the referral UI independently of the reviewed case.
    await hw.getByRole('button',{name:'New Screening'}).first().click();
    await hw.getByLabel('Patient Name').fill('Browser Referral Patient');
    await hw.getByLabel('Mobile Number').fill('9876543210');
    await hw.getByLabel('Place / Village').fill('Browser test centre');
    await hw.getByLabel('Age *',{exact:true}).fill('45');
    await hw.getByRole('checkbox').check();
    await hw.locator('input[type=file]').setInputFiles(path.join(out,'synthetic-quality-fixture.png'));
    await hw.locator('#hw-submit-btn').click();await hw.getByRole('dialog').waitFor();
    await hw.getByRole('button',{name:'Close',exact:true}).click();
    await doc.getByRole('button').filter({hasText:'Browser Referral Patient'}).waitFor({timeout:22000});
    await doc.getByRole('button').filter({hasText:'Browser Referral Patient'}).click();
    await doc.getByRole('button',{name:'Review Case'}).click();
    await doc.getByLabel('Refer Patient').check();
    await doc.getByLabel('Referral Note').fill('Synthetic referral test.');
    await doc.locator('#doc-submit-review').click();
    await doc.getByRole('dialog').getByText('Referred',{exact:true}).waitFor();
    await hw.getByRole('button').filter({hasText:'Browser Referral Patient'}).filter({hasText:'Referred'}).waitFor({timeout:22000});

    await hw.setViewportSize({width:390,height:844});
    await hw.screenshot({path:path.join(out,'mobile-cases.png'),fullPage:true});
    assert.equal(await hw.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'Mobile page overflow');
    await hw.getByRole('button',{name:'Sign out'}).click();await hw.waitForURL('**/login');
    await hw.goto(base+'/health-worker');await hw.waitForURL('**/login');
    assert.deepEqual(errors,[]);
    console.log('PASS: landing, role selection and guards, consent, invalid upload, submission, images, PDF download, doctor review, referral, live updates, simulation, clear after reload, mobile, logout.');
    fs.writeFileSync(path.join(out,'browser-results.json'),JSON.stringify({passed:true,caseId:c.id,errors},null,2));
  } catch (e) {
    for (const [i,ctx] of browser.contexts().entries()) for (const [j,page] of ctx.pages().entries()) {
      await page.screenshot({path:path.join(out,`failure-${i}-${j}.png`)}).catch(()=>{});
      console.log((await page.locator('body').innerText().catch(()=>'')).slice(-6000));
    }
    throw e;
  } finally { await browser.close();backend.kill();frontend.kill(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
