// Test the built UI against the authenticated Flask client, without external connections.
const {chromium} = require('playwright');
const {spawn} = require('node:child_process');
const path = require('node:path');
const {createInterface} = require('node:readline');
const fs = require('node:fs');
const out = path.resolve('tmp/mc2');
const backend = spawn(process.env.MC2_PYTHON || 'services/backend/.rag/.venv/Scripts/python.exe',
  ['-B','tests/mc2_demo.py','--browser'], {windowsHide:true, stdio:['pipe','pipe','inherit']});
const lines = createInterface({input:backend.stdout})[Symbol.asyncIterator]();
let browser;
(async()=>{
  const {token} = JSON.parse((await lines.next()).value);
  browser = await chromium.launch({channel:process.env.MC2_BROWSER || 'msedge',headless:true});
  const page = await browser.newPage({viewport:{width:1440,height:1050},reducedMotion:'reduce'});
  page.setDefaultTimeout(12000);
  page.on('pageerror',e=>console.error(e.message));
  await page.addInitScript(t=>localStorage.setItem('netra_jwt',t),token);
  let chain = Promise.resolve(), failAI, aiCalls = 0;
  await page.route('**/*', async route=>{
    const url = new URL(route.request().url());
    if(url.origin!=='http://127.0.0.1:5189') return route.abort();
    if(url.pathname.startsWith('/api/')){
      if(url.pathname.endsWith('/generate-ai-draft') && !url.searchParams.has('source')){
        aiCalls++;
        await new Promise(resolve => {failAI=resolve});
        return route.fulfill({status:503,json:{error:'Simulated timeout'}});
      }
      chain = chain.then(async()=>{
        backend.stdin.write(JSON.stringify({body:route.request().postDataJSON(),url:url.pathname+url.search,auth:route.request().headers().authorization||''})+'\n');
        const response=JSON.parse((await lines.next()).value);
        if(response.status>=400) console.error(url.pathname,response.status);
        await route.fulfill({...response,body:Buffer.from(response.body,'base64')});
      });
      return chain;
    }
    const file=path.resolve('dist', url.pathname==='/doctor'?'index.html':url.pathname.slice(1));
    if(!file.startsWith(path.resolve('dist')+path.sep)||!fs.existsSync(file))return route.abort();
    return route.fulfill({path:file});
  });
  await page.goto('http://127.0.0.1:5189/doctor');
  const card = page.getByRole('button').filter({hasText:'MC2 Demo'}).first();
  await card.waitFor();
  await page.getByText(/Uncertain prediction/).first().waitFor();
  await page.screenshot({path:path.join(out,'queue.png')});
  await page.getByRole('button',{name:'Model reliability'}).click();
  const dialog=page.getByRole('dialog');
  await dialog.locator('img').evaluate(img=>img.decode());
  await dialog.screenshot({path:path.join(out,'reliability.png')});
  await dialog.getByRole('button',{name:'Close'}).click();
  await card.click();
  const panel = page.locator('dialog.case-detail > .modal-card');
  await panel.locator('.modal-img').first().evaluate(img=>img.decode());
  for (const [width,height] of [[1167,832],[360,800],[1440,1050]]) {
    await page.setViewportSize({width,height});
    await panel.evaluate(el=>{el.scrollTop=0;});
    const bounds=await panel.boundingBox();
    if(!bounds || Math.abs(bounds.x+bounds.width/2-width/2)>2 || Math.abs(bounds.y+bounds.height/2-height/2)>2)
      throw Error('Case detail is off center at '+width+': '+JSON.stringify(bounds));
    if(await panel.evaluate(el=>el.scrollWidth>el.clientWidth+1)) throw Error('Case overflows at '+width);
    const center = await panel.evaluate(el=>el.getBoundingClientRect().left+el.clientLeft+el.clientWidth/2);
    for(const selector of ['.modal-img','.case-photo-actions','.result-grade-block','.case-timeline','.modal-actions']){
      const box=await panel.locator(selector).first().boundingBox();
      if(!box || Math.abs(box.x+box.width/2-center)>2) throw Error(selector+' off center at '+width);
    }
    const action=await panel.locator('.case-photo-actions a').boundingBox();
    if(!action || action.height>85) throw Error('Retinal view action stretched at '+width);
    await page.screenshot({path:path.join(out,'case-detail-'+width+'.png')});
    await panel.evaluate(el=>{el.scrollTop=el.scrollHeight;});
    await page.screenshot({path:path.join(out,'case-history-'+width+'.png')});
    await panel.evaluate(el=>{el.scrollTop=0;});
    console.log('Centered case detail',width,height,'button height',action.height);
  }
  await page.getByRole('button',{name:'Show Grad-CAM overlay'}).click();
  await page.locator('.gradcam-ready .gradcam-layer').first().waitFor();
  const aligned = await panel.locator('.gradcam-ready').first().evaluate(stack=>{
    const photo=stack.querySelector('.gradcam-base'), overlay=stack.querySelector('.gradcam-layer');
    const a=photo.getBoundingClientRect(), b=overlay.getBoundingClientRect();
    return Math.abs(a.width*photo.naturalHeight/photo.naturalWidth-a.height)<1 &&
      ['x','y','width','height'].every(key=>Math.abs(a[key]-b[key])<1) &&
      getComputedStyle(overlay).objectFit==='fill';
  });
  if(!aligned) throw Error('Grad-CAM and photo bounds differ');
  await page.locator('.gradcam-ready').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(out,'case.png')});
  if(process.argv.includes('--draft')){
    await page.getByRole('button',{name:/Review Case/i}).first().click();
    const generate = page.getByRole('button',{name:'Generate draft',exact:true});
    await generate.scrollIntoViewIfNeeded();
    const start = Date.now();
    await generate.click();
    const use = page.getByRole('button',{name:'Edit this plan'}).first();
    await use.waitFor({timeout:5000});
    console.log('Local options visible with AI still pending in',Date.now()-start,'ms');
    await page.getByText(/AI personalization is running/).waitFor();
    if(!failAI) throw Error('Missing AI request');
    failAI();
    await page.getByText(/No verified AI draft/).waitFor();
    const answers = page.locator('.clinical-draft-answers').first();
    const evidence = page.locator('.clinical-draft-evidence');
    if(await evidence.locator('a').first().isVisible()) throw Error('Evidence should start closed');
    if(await page.locator('.clinical-draft-option').count() !== 1) throw Error('Expected one plan');
    await answers.getByText('Choose:',{exact:true}).waitFor();
    await answers.getByText('Limit:',{exact:true}).waitFor();
    if(await page.locator('.clinical-draft-dialog').evaluate(el=>el.scrollWidth>el.clientWidth+1)) throw Error('Draft overflow');
    await evidence.locator('summary').first().click();
    await evidence.getByText(/retinal model result and doctor grade/i).waitFor();
    const source = evidence.getByRole('link',{name:/ADA Diabetes Plate/}).first();
    if(!(await source.getAttribute('href')).startsWith('https://diabetesfoodhub.org/')) throw Error('Missing plate reference');
    await evidence.locator('summary').first().click();
    const labels = await answers.locator('dt').allTextContents();
    const values = await answers.locator('dd').evaluateAll(rows=>rows.map(row=>row.textContent.trim()));
    if(labels.length!==5 || values.length!==5 || values.some(v=>!v)) throw Error('Incomplete draft preview');
    await answers.scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,'draft-offline.png')});
    await use.click();
    await page.getByText(/Applied local guideline template/).waitFor();
    await page.getByText('Draft sources and doctor edits').click();
    await page.getByRole('link',{name:/ADA Diabetes Plate/}).first().waitFor();
    for(const [i,label] of labels.entries()){
      const field = page.getByLabel(label,{exact:true});
      await field.waitFor();
      if(await field.inputValue()!==values[i]) throw Error('Draft mismatch in '+label);
    }
    console.log('All five preview answers match their editable fields');
    await page.getByRole('checkbox',{name:/Use local guidelines without AI/}).check();
    await generate.click();
    await use.waitFor();
    if(aiCalls!==1) throw Error('Local button contacted AI');
    console.log('Verified draft application after 503 and local-only generation');
  }
  console.log('Verified priority queue, reliability chart and Grad-CAM in browser');
})().catch(e=>{console.error(e.message);process.exitCode=1;}).finally(async()=>{
  if(browser)await browser.close();
  backend.stdin.end();
});
