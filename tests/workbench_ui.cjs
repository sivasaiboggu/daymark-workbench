// Optional browser regression. Requires Playwright and its Chromium, not a cloud model.
// Run from anywhere: node tests/workbench_ui.cjs
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {mkdtempSync, rmSync, writeFileSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join, resolve} = require('node:path');
const {once} = require('node:events');
const {createInterface} = require('node:readline');

const root = resolve(__dirname,'..');
const python = process.env.DAYMARK_TEST_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const folder = mkdtempSync(join(tmpdir(),'daymark-browser-'));
const fixtures = [];
// A paused worker makes the running/cancel race deterministic. This is still the real queue,
// HTTP handler and SQLite store. The ordinary server below separately computes a real result.
const fixture = `
import sys, time, threading
from pathlib import Path
from server import Workbench, Models, ThreadingHTTPServer, handler
from typed_runner import desktop
mode=sys.argv[2]
live=mode=='live'
data=Path(sys.argv[1]);data.mkdir()
models=Models(probe=lambda url: {"models":[]})
app=Workbench(data/"workbench.sqlite3",models=models)
if live:
    def run():
        while True:
            app.tick()
            app.queue.run_one()
            time.sleep(.1)
    threading.Thread(target=run,daemon=True).start()
elif mode=='heartbeat':
    desktop.runtime=lambda:None
    clock=data/"clock"
    clock.write_text("1001")
    app.queue.clock=lambda:int(clock.read_text())
    # Presence comes from the actual queue table. Advance the fixture's clock to simulate
    # detecting a new heartbeat and then losing it, without needing another host or Xvfb.
    with app.queue._db() as db:
        db.execute("INSERT INTO runner_presence(role,seen) VALUES('private_editor',1002)")
elif mode=='stage':
    q=app.queue
    stage=data/"stage"
    stage.write_text("hold")
    i=app.state()["bots"][0]["id"]
    def stages():
        lease=None
        while True:
            wanted=stage.read_text()
            if wanted=="running" and lease is None:
                lease=q._claim()
            if wanted=="done" and lease is not None:
                q._finish(lease[0],lease[1],"Fixture output from real queue transition.")
                lease=None
            time.sleep(.035)
    threading.Thread(target=stages,daemon=True).start()
else:
    q=app.queue
    clock=[int(time.time())]
    q.clock=lambda:clock[0]
    i=app.state()["bots"][0]["id"]
    j=q.submit(i,"digest","Running keyboard cancellation fixture.","browser-running-01")
    q.decide(i,j["id"],"approve")
    lease=q._claim()
    original=q.decide
    def decide(owner,key,decision):
        result=original(owner,key,decision)
        if key==j["id"] and decision=="cancel":
            assert q._finish(lease[0],lease[1],"late result was accepted") is None
        return result
    q.decide=decide
http=ThreadingHTTPServer(("127.0.0.1",0),handler(app))
print(http.server_port,flush=True);http.serve_forever()
`;
async function start(label){
 const env=Object.fromEntries(Object.entries(process.env).filter(([k])=> !k.startsWith('DAYMARK_')&&!k.startsWith('OPENAI_')&&!k.startsWith('OLLAMA_')));
 const p=spawn(python,['-B','-u','-c',fixture,join(folder,label),label],{cwd:root,env,stdio:['ignore','pipe','inherit']});fixtures.push(p);
 const lines=createInterface({input:p.stdout});
 const port=await Promise.race([once(lines,'line').then(([x])=>x),once(p,'exit').then(([code])=>{throw Error('Daymark test fixture exited: '+code);})]);
 return 'http://127.0.0.1:'+Number(port);
}
async function clean(p){if(p.exitCode!==null||p.signalCode!==null)return;const done=once(p,'exit');p.kill();await done;}
async function browserPass(browser,origin){
 const page=await browser.newPage({viewport:{width:1440,height:900}}),faults=[],calls=[];
 page.on('pageerror',e=>faults.push(e.message));
 await page.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin!==origin){faults.push('Unexpected request to '+u.origin);return r.abort();}calls.push([r.request().method(),u.pathname]);return r.continue();});
 await page.goto(origin);
 await page.locator('#agent option').first().waitFor({state:'attached'});
 const go=async v=>{await page.locator('nav a[href="#'+v+'"]').click();await page.locator('#view-'+v).waitFor({state:'visible'});};
 const submit=async id=>{const done=page.waitForResponse(r=>r.request().method()==='POST');await page.locator('#'+id+' button').click();assert.equal((await done).status(),200);await page.waitForFunction(()=>!document.querySelector('#send').disabled);};
 const fresh=async()=>{const done=page.waitForResponse(r=>r.url().endsWith('/api/state'));await page.locator('#refresh').click();await done;await page.waitForFunction(()=>document.querySelector('#sysmsg').textContent==='Workspace refreshed.');};
 assert.equal(await page.locator('#provider').inputValue(),'ollama');
 assert.equal(await page.locator('#provider option[value=openai]').evaluate(e=>e.disabled),true, await page.locator('#sysmsg').innerText());
 const desk=page.locator('#desk-roster');
 await desk.getByRole('button',{name:'Draft desk'}).click();
 assert.match(await page.locator('#agent-role').innerText(),/Refine writing/);
 await page.getByRole('button',{name:'Use Worksheet'}).click();
 assert.equal(await page.locator('#provider').inputValue(),'worksheet');
 assert.equal(await page.evaluate(()=>document.activeElement.id),'prompt');
 assert.ok(!calls.some(([m])=>m==='POST'),'Worksheet selector must not send text');
 await page.locator('#prompt').fill('List the fixes to check before Friday.');await submit('chat-form');
 assert.match(await page.locator('#thread').innerText(),/Local worksheet/);
 assert.equal(await page.locator('#thread-count').innerText(),'2 messages');
 await go('review');await page.locator('#action-title').fill('Release checklist');await page.locator('#action-body').fill('Check install and recovery on Friday.');await submit('action-form');
 await page.locator('#action-title').fill('Keep the second choice yours');await page.locator('#action-body').fill('Do not decide this proposal while clearing a different one.');await submit('action-form');
 await go('chat');assert.equal(await page.locator('#review-total').innerText(),'2');
 await go('review');
 const first=page.locator('#queue .list-row').filter({hasText:'Release checklist'});
 await first.getByRole('button',{name:'Approve',exact:true}).focus();
 await page.keyboard.press('Enter');
 await page.waitForFunction(()=>document.activeElement.tagName==='H3'&&document.activeElement.textContent==='Keep the second choice yours');
 await page.keyboard.press('Enter');
 assert.equal(await page.locator('#queue .list-row').count(),1,'Enter on the next heading must not approve its proposal');
 const second=page.locator('#queue .list-row').filter({hasText:'Keep the second choice yours'});
 await second.getByRole('button',{name:'Reject',exact:true}).focus();
 await page.keyboard.press('Enter');await page.waitForFunction(()=>document.activeElement.id==='review-landmark');
 assert.match(await page.locator('#queue').innerText(),/Nothing needs approval/);
 await go('notes');assert.match(await page.locator('#notes-list').innerText(),/Check install and recovery/);
 await go('tasks');await page.locator('#job-text').fill('Please check the signed release checklist.');await submit('job-form');
 await page.locator('#job-filter').selectOption('closed');assert.match(await page.locator('#job-list').innerText(),/No matching tasks/);
 await page.locator('#job-filter').selectOption('pending');
 const pending=page.locator('#job-list .list-row').first(),approve=pending.getByRole('button',{name:'Approve task'});
 assert.match(await pending.locator('.job-state').textContent(),/Needs approval/);
 await pending.locator('summary').click();await approve.focus();
 // Refresh via the periodic timer, without clicking away from the approval control.
 const stateRequest=page.waitForResponse(r=>r.url().endsWith('/api/state'),{timeout:12500});await stateRequest;
 await page.waitForFunction(()=>document.activeElement.textContent==='Approve task');
 assert.ok(await pending.locator('.trace').evaluate(d=>d.open),'Trace survives polling');
 await page.keyboard.press('Enter');await page.waitForFunction(()=>document.activeElement.id==='job-filter');
 assert.match(await page.locator('#job-list').innerText(),/No matching tasks/);
 await page.locator('#job-filter').selectOption('all');await fresh();await page.locator('.job-output').waitFor({timeout:15000});assert.match(await page.locator('.job-output').innerText(),/checklist/i);
 assert.ok(await pending.locator('.trace').evaluate(d=>d.open),'Task history stays open after the pending filter removes the approved job');
 await go('routines');await page.locator('#routine-title').fill('Friday review');await page.locator('#routine-body').fill('Review launch notes.');await submit('routine-form');
 await page.locator('#routine-list').getByRole('button',{name:'Pause'}).click();await page.locator('#routine-list').getByRole('button',{name:'Resume'}).waitFor();
 await go('log');assert.match(await page.locator('#event-list').innerText(),/Paused/);
 await go('settings');assert.ok(!calls.some(([,p])=>p==='/api/providers/check'));
 await page.locator('#check-local').click();await page.waitForFunction(()=>document.querySelector('#check-local-status').textContent.includes('Model missing'));assert.deepEqual(calls.filter(([,p])=>p==='/api/providers/check'),[['GET','/api/providers/check']]);
 await page.emulateMedia({reducedMotion:'reduce'});
 for(const width of [390,320]){
  await page.setViewportSize({width,height:800});
  for(const section of ['chat','review','tasks','notes','routines','log','team','settings']){
   await go(section);assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),section+' overflows at '+width);
   assert.equal(await page.locator('.plot-path').evaluate(e=>getComputedStyle(e).animationName),'none');
  }
 }
 assert.deepEqual(faults,[]);await page.close();
}
async function connectionPass(browser,origin){
 const page=await browser.newPage({viewport:{width:390,height:850}}),calls=[];
 page.on('request',req=>calls.push([req.method(),new URL(req.url()).pathname]));
 await page.goto(origin);
 await page.locator('#local-setup-link').click();
 await page.waitForFunction(()=>document.activeElement.id==='setup-model');
 assert.ok(!calls.some(([,p])=>p==='/api/providers/check'),'Navigation must not probe a model');
 await page.locator('#check-local').click();
 await page.waitForFunction(()=>document.querySelector('#check-local-status').textContent.includes('Model missing'));
 assert.deepEqual(calls.filter(([,p])=>p==='/api/providers/check'),[['GET','/api/providers/check']]);
 await page.locator('nav a[href="#tasks"]').click();
 await page.getByText('Not detected',{exact:true}).filter({visible:true}).waitFor();
 assert.equal(await page.locator('#job-kind option[value="desktop-list"]').evaluate(e=>e.disabled),true);
 await page.getByRole('link',{name:'Editor setup'}).click();
 await page.waitForFunction(()=>document.activeElement.id==='setup-editor');
 // Update the fixture clock atomically while the app is serving status checks.
 const tick=time=>{const fs=require('node:fs'),file=join(folder,'heartbeat','clock');writeFileSync(file+'.next',time);fs.renameSync(file+'.next',file);};
 tick('1002');await page.getByRole('button',{name:'Refresh worker status'}).click();
 await page.getByText('Detected at last check',{exact:true}).filter({visible:true}).waitFor();
 await page.getByRole('link',{name:'Back to task board'}).click();
 await page.locator('#job-kind').selectOption('desktop-list');
 await page.locator('#job-text').fill('Keep the typed draft even if the worker leaves.');
 assert.ok(await page.locator('#prepare-task').isEnabled());
 tick('1018');
 await page.getByText('Not detected',{exact:true}).filter({visible:true}).waitFor({timeout:13000});
 assert.ok(await page.locator('#prepare-task').isDisabled());
 assert.match(await page.locator('#private-display-info').innerText(),/Your text is still here/);
 assert.equal(await page.locator('#job-text').inputValue(),'Keep the typed draft even if the worker leaves.');
 await page.locator('#job-form').evaluate(f=>f.requestSubmit());
 await page.locator('#job-kind').selectOption('digest');
 assert.ok(await page.locator('#prepare-task').isEnabled());
 assert.equal(calls.filter(([m])=>m==='POST').length,0,'An unavailable editor must not submit or spend');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.close();
}
async function taskMotionPass(browser,origin){
 const page=await browser.newPage({viewport:{width:1440,height:900}});
 await page.addInitScript(()=>{
  window.taskMarkAnimations=[];
  const original=Element.prototype.animate;
  Element.prototype.animate=function(...args){
   const badge=this.closest('.job-state');
   if(badge)window.taskMarkAnimations.push(badge.dataset.state);
   return original.apply(this,args);
  };
 });
 await page.goto(origin+'/#tasks');
 await page.locator('#agent option').first().waitFor({state:'attached'});
 const log=()=>page.evaluate(()=>window.taskMarkAnimations.slice());
 let source;
 const status=label=>page.locator('#job-list .list-row').filter({hasText:source}).locator('.job-state').filter({hasText:label});
 const refresh=async()=>{
  const response=page.waitForResponse(r=>r.url().endsWith('/api/state'));
  await page.locator('#refresh').evaluate(b=>b.click());await response;
  await page.waitForFunction(()=>document.querySelector('#sysmsg').textContent==='Workspace refreshed.');
 };
 const until=async(label)=>{
   for(let attempt=0;attempt<7;attempt++){
    if(await status(label).isVisible())return;
    await refresh();
   }
   await status(label).waitFor();
 };
 const stage=next=>{
  const path=join(folder,'stage','stage');writeFileSync(path+'.next',next);require('node:fs').renameSync(path+'.next',path);
 };
 const create=async text=>{
  source=text;
  await page.locator('#job-text').fill(text);
  await page.locator('#prepare-task').click();
  await status('Needs approval').waitFor();
 };
 await create('Motion test: queued, running and complete.');
 assert.deepEqual(await log(),[]);
 await page.getByRole('button',{name:'Approve task'}).click();
 await status('Queued').waitFor();
 await page.waitForFunction(()=>window.taskMarkAnimations.join(',')==='queued');
 const current=page.locator('#job-list .list-row').filter({hasText:source});
 await current.locator('summary').click();
 const previousSummary=await current.locator('summary').innerText();
 stage('running');await until('Running');
 await page.waitForFunction(()=>window.taskMarkAnimations.join(',')==='queued,running');
 assert.notEqual(await current.locator('summary').innerText(),previousSummary);
 assert.ok(await current.locator('summary').evaluate(s=>document.activeElement===s),'Focus stays on history when its queue event count changes');
 assert.ok(await current.locator('.trace').evaluate(d=>d.open));
 assert.equal(await page.locator('#job-announcements').textContent(),'Prepare a brief: Running.');
 await refresh();assert.deepEqual(await log(),['queued','running'],'Unchanged refresh must not repeat motion');
 await page.locator('#job-filter').selectOption('closed');
 assert.equal(await page.locator('.job-state').count(),0);
 await page.locator('#job-filter').selectOption('all');
 await status('Running').waitFor();
 assert.deepEqual(await log(),['queued','running'],'Returning a filtered row must not repeat motion');
 stage('done');await until('Complete');
 await page.waitForFunction(()=>window.taskMarkAnimations.join(',')==='queued,running,done');
 assert.equal(await page.locator('#job-announcements').textContent(),'Prepare a brief: Complete.');
 assert.ok(await page.locator('.job-state svg').getAttribute('aria-hidden')==='true');
 assert.match(await page.locator('.job-output').innerText(),/Fixture output/);
 await page.setViewportSize({width:390,height:850});await page.emulateMedia({reducedMotion:'reduce'});
 stage('hold');
 await create('Phone setup with reduced motion.');
 await page.getByRole('button',{name:'Approve task'}).click();
 await status('Queued').waitFor();
 stage('running');await until('Running');
 stage('done');
 await until('Complete');
 assert.equal(await page.locator('.job-state[data-state="done"]').count(),2);
 const phone=page.locator('#job-list .list-row').filter({hasText:source});
 await phone.locator('summary').click();
 await page.locator('#job-filter').selectOption('pending');
 await page.locator('#job-filter').selectOption('closed');
 assert.ok(await phone.locator('.trace').evaluate(d=>d.open),'Task history reopens after filtering at phone width with reduced motion');
 assert.deepEqual(await log(),['queued','running','done'],'Reduced motion must retain states without animation');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.close();
}
async function cancelPass(browser,origin){
 const page=await browser.newPage({viewport:{width:320,height:800},reducedMotion:'reduce'});await page.goto(origin+'/#tasks');
 const row=page.locator('#job-list .list-row').filter({hasText:'Running keyboard cancellation fixture.'});await row.waitFor();
 const cancel=row.getByRole('button',{name:'Cancel task'});await cancel.focus();await page.keyboard.press('Enter');
 await page.waitForFunction(()=>document.querySelector('#job-list .job-state')?.textContent==='Cancelled');
 await page.waitForFunction(()=>document.activeElement.matches('#job-list [data-record] h3'));
 assert.equal(await row.locator('.job-output').count(),0);assert.ok(!(await row.innerText()).includes('late result'));await page.close();
}
(async()=>{
 let browser;
 try{const server=await start('live'),paused=await start('paused'),heartbeat=await start('heartbeat'),stages=await start('stage');
 browser=await chromium.launch(process.env.DAYMARK_TEST_BROWSER?{executablePath:process.env.DAYMARK_TEST_BROWSER}:{});
 await browserPass(browser,server);await cancelPass(browser,paused);await connectionPass(browser,heartbeat);await taskMotionPass(browser,stages);
 console.log('Passed: local desk, Worksheet, proposals, task approval/result, focus after decisions/refresh, persistent task history, running cancellation, routines, setup, worker heartbeat expiry, one-shot task motion and responsive routes.');
 }finally{await browser?.close();await Promise.all(fixtures.map(clean));rmSync(folder,{recursive:true,force:true});}
})().catch(err=>{console.error(err);process.exitCode=1});
