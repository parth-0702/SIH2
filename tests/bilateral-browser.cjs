const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {preview}=require('vite');
(async()=>{
 const {randomUUID}=require('node:crypto');
 process.env.DEMO_WORKER_PASSWORD=randomUUID();
 process.env.DEMO_DOCTOR_PASSWORD=randomUUID();
 process.env.DEMO_ADMIN_PASSWORD=process.env.NETRA_TEST_ADMIN_PASSWORD || randomUUID();
 process.env.VITE_API_BASE_URL='';
 process.env.VITE_API_TARGET='http://127.0.0.1:5001';
 process.env.ENVIRONMENT='development';
 process.env.MONGODB_URI='mongodb://127.0.0.1:27017/';
 process.env.PYTHON_DOTENV_DISABLED='1';
 const server=await preview({preview:{host:'127.0.0.1',port:5186,strictPort:true}});

 let browser;
 try{
 browser=await chromium.launch({channel:process.env.NETRA_TEST_BROWSER || 'msedge',headless:true});
 const page=await browser.newPage({viewport:{width:1200,height:900}});
 page.setDefaultTimeout(15000);
 const errors=[]; page.on('pageerror',err=>errors.push(err.message));
 await page.goto('http://127.0.0.1:5186/login',{waitUntil:'domcontentloaded'});
 const blocked=await page.request.get('http://127.0.0.1:5186/__netra/demo-accounts');
 assert.equal(blocked.status(),403);
 assert.equal(blocked.headers()['cache-control'],'no-store');
 const roles=page.locator('#login-role option');
 await page.locator('#login-role').waitFor();
 assert.deepEqual(await roles.evaluateAll(options=>options.map(option=>option.value)),['health_worker','doctor','admin']);
 await page.setViewportSize({width:360,height:800});
 const password=page.locator('#password');
 for(const [lang,show,hide] of [['తెలుగు','పాస్‌వర్డ్ చూపించు','పాస్‌వర్డ్ దాచు'],['हिन्दी','पासवर्ड दिखाएँ','पासवर्ड छिपाएँ'],['English','Show password','Hide password']]){
   await page.getByRole('button',{name:lang}).click();
   await page.getByRole('button',{name:show}).click();
   assert.equal(await password.getAttribute('type'),'text');
   await page.getByRole('button',{name:hide}).click();
   assert.equal(await password.getAttribute('type'),'password');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }
 await page.setViewportSize({width:1200,height:900});
 const demoEnabled=await page.locator('#demo-account-select').count() > 0;
 await page.goto('http://127.0.0.1:5186/admin',{waitUntil:'domcontentloaded'});
 await page.waitForURL('**/login?role=admin');
 assert.equal(await page.locator('#login-role').inputValue(),'admin');
 assert.equal(await page.locator('#username').inputValue(),demoEnabled?'demo.admin':'');
 assert.equal(await password.getAttribute('type'),'password');
 if (demoEnabled) await page.waitForFunction(()=>document.querySelector('#password').value.length>0);
 const adminPassword=await password.inputValue();
 assert.equal(Boolean(adminPassword),demoEnabled);
 await page.locator('#login-role').selectOption('health_worker');
 if (await page.locator('#demo-account-select').count()) {
   for (const [role, expected] of [['admin',process.env.DEMO_ADMIN_PASSWORD],['doctor',process.env.DEMO_DOCTOR_PASSWORD],['health_worker',process.env.DEMO_WORKER_PASSWORD]]) {
     await page.locator('#login-role').selectOption(role);
     for(const account of await page.locator('#demo-account-select option').evaluateAll(opts=>opts.map(o=>o.value).filter(Boolean))) {
       await page.locator('#demo-account-select').selectOption(account);
       assert.equal(await page.locator('#username').inputValue(),account);
       assert.ok(await password.inputValue() === expected, 'Incorrect autofill for '+account);
     }
   }
   await page.getByRole('button',{name:'Show password'}).click();
   await page.locator('#demo-account-select').selectOption('priya.hw');
   assert.equal(await password.getAttribute('type'),'password');
   await page.getByRole('button',{name:'Show password'}).click();
   await page.locator('#login-role').selectOption('admin');
   assert.equal(await password.getAttribute('type'),'password');
   assert.equal(await page.locator('#username').inputValue(),'demo.admin');
   assert.equal(await page.locator('#demo-account-select').inputValue(),'demo.admin');
   assert.ok(await password.inputValue() === adminPassword);
   if (process.env.NETRA_TEST_ADMIN_PASSWORD) {
     assert.ok(adminPassword === process.env.NETRA_TEST_ADMIN_PASSWORD);
   }
   await page.locator('#login-role').selectOption('health_worker');
   assert.equal(await page.locator('#username').inputValue(),'kishan.hw');
   assert.ok((await page.locator('#password').inputValue()).length > 0);
 }
 await page.addInitScript(()=>localStorage.setItem('netra_jwt','test'));
 let body;
 await page.route('**/api/**',r=>{
  const path=new URL(r.request().url()).pathname;
  if(path.endsWith('/submit')){
   body=r.request().postDataBuffer().toString('latin1');
   return r.fulfill({status:422,json:{eye:'left',error:'image_quality',message:'Retake left photograph',qc:{issue_codes:['blur']}}});
  }
  return r.fulfill({json:path.endsWith('/me')?{role:'health_worker',name:'Demo',place_name:'Test',id:1}:path.endsWith('/geocode')?{results:[{token:'test',display_name:'Test village'}]}:[]});
 });
 await page.goto('http://127.0.0.1:5186/health-worker',{waitUntil:'domcontentloaded'});
 await page.getByRole('button',{name:'Skip guide'}).click();
 await page.getByRole('button',{name:/New screening/i}).first().click();
 await page.getByLabel('Pseudonymous Patient ID').fill('PHC-001');
 await page.getByLabel('Patient Name').fill('Test');
 await page.getByLabel('Mobile Number').fill('1234567890');
 await page.getByLabel('Place / Village').fill('Test village');
 await page.getByLabel('Age *',{exact:true}).fill('40');
 await page.getByLabel('Diabetes Duration').fill('5');
 await page.getByRole('button',{name:/Find village location/i}).click();
 await page.getByRole('group',{name:/Select the matching location/i}).getByRole('button').first().click();
 const files=page.locator('.eye-slot input[type=file]:not([capture])');
 const right='docs/audit-assets/non_referable-original.png',left='docs/audit-assets/referable-original.png';
 await files.nth(0).setInputFiles(right);
 await page.locator('.eye-slot img').first().waitFor();
 await files.nth(1).setInputFiles(right);
 await page.getByText(/already in the other slot/).waitFor();
 await files.nth(1).setInputFiles(left);
 await page.locator('.eye-slot img').nth(1).waitFor();
 assert.equal(await page.getByLabel(/I verified the patient/).count(),0);
 await page.getByRole('button',{name:/Swap left/}).click();
 await page.getByRole('button',{name:/Swap left/}).click();
 await page.locator('.intake-confirmation input[type=checkbox]').check();
 await page.locator('#hw-submit-btn').click();
 await page.getByText('Retake left photograph',{exact:true}).waitFor();
 for(const field of ['right_photo','left_photo','capture_mode','eyes_confirmed'])assert.ok(body.includes('name="'+field+'"'));
 assert.equal(await page.locator('.eye-slot img').count(),2);
 await page.setViewportSize({width:390,height:840});

 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.setViewportSize({width:1280,height:950});
 const record={id:'paired',patient_name:'Test',patient_age:42,diabetes_duration:0,patient_place:'Demo',patient_mobile:'1234567890',
    status:'Pending',submitted_at:new Date().toISOString(),primary_eye:'left',capture_mode:'both',
    ai_grade:3,ai_confidence:.91,model_mode:'trained',explanation_type:'gradcam',
    eyes:{left:{ai_grade:3,ai_confidence:.91,urgent:true},right:{ai_grade:1,ai_confidence:.45,urgent:true,model_calibrated:true,raw_confidence:.85,
      uncertainty:{flagged:true,reasons:['low_score'],margin:.1,normalized_entropy:.76}}}};
 await page.route('**/api/**',r=>{
  const url=new URL(r.request().url());
  if(url.pathname.includes('exercise-options')) return r.fulfill({status:503,json:{error:'Offline test'}});
  if(url.pathname.endsWith('/image'))return r.fulfill({path:url.searchParams.get('eye')==='left'?left:right,contentType:'image/png'});
  return r.fulfill({json: url.pathname.endsWith('/me')?{role:'doctor',name:'Doctor',id:2}:
    url.pathname.endsWith('/paired')?record:url.pathname.endsWith('/cases')?{cases:[record],pending_count:1}:
    url.pathname.endsWith('/transfer-requests')?{incoming:[],outgoing:[]}:{}});
 });
 await page.goto('http://127.0.0.1:5186/doctor?case=paired',{waitUntil:'domcontentloaded'});
 const toggle=page.getByRole('button',{name:/Right eye .*AI 1/});
 await toggle.click();
 await page.getByText('0 yrs',{exact:true}).waitFor();
 assert.equal(await toggle.getAttribute('aria-pressed'),'true');
 await page.getByText('Uncertain prediction. Review independently.').waitFor();
 await page.getByText('How certain is the model?').click();
 await page.getByText(/IDRiD temperature scaling.*45.0%.*85.0%/).waitFor();
 assert.match(await page.locator('.retina-back, a[href*="/retina"]').first().getAttribute('href'),/eye=right/);
 await page.getByRole('button',{name:/Review Case/}).click();
 const selects=page.locator('.eye-review select');
 await selects.first().selectOption('2');
 await selects.last().selectOption('1');
 await page.getByText(/Overall grade.*2/).waitFor();
 assert.deepEqual(errors,[]); console.log('Bilateral browser checks passed');
 }finally{await browser?.close();server.httpServer.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
