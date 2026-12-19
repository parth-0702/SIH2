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
  browser = await chromium.launch({channel:'msedge',headless:true});
  const page = await browser.newPage({viewport:{width:1440,height:1050},reducedMotion:'reduce'});
  page.setDefaultTimeout(12000);
  page.on('pageerror',e=>console.error(e.message));
  await page.addInitScript(t=>localStorage.setItem('netra_jwt',t),token);
  let chain = Promise.resolve();
  await page.route('**/*', async route=>{
    const url = new URL(route.request().url());
    if(url.origin!=='http://127.0.0.1:5189') return route.abort();
    if(url.pathname.startsWith('/api/')){
      chain = chain.then(async()=>{
        backend.stdin.write(JSON.stringify({url:url.pathname+url.search,auth:route.request().headers().authorization||''})+'\n');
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
  await page.getByRole('button',{name:'Show Grad-CAM overlay'}).click();
  await page.locator('.gradcam-ready .gradcam-layer').first().waitFor();
  await page.locator('.gradcam-ready').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(out,'case.png')});
  console.log('Verified priority queue, reliability chart and Grad-CAM in Edge');
})().catch(e=>{console.error(e.message);process.exitCode=1;}).finally(async()=>{
  if(browser)await browser.close();
  backend.stdin.end();
});
