/* Packaged browser workflows for control/read independence and bounded replay. */
const {chromium,firefox}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{randomUUID}=require('node:crypto');
const {openExactEditor}=require('./browser_exact_time.cjs');
const [url,output,engine='chromium']=process.argv.slice(2);
(async()=>{
 const report={passed:false,engine,checks:[],commands:[],errors:[]},releases=[];
 const browser=await(engine==='firefox'?firefox:chromium).launch({headless:true,...(engine==='firefox'?{}:{executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']})});
 let page;
 try{
  page=await browser.newPage({baseURL:url,viewport:{width:1440,height:1100}});page.on('pageerror',e=>report.errors.push(e.message));
  page.on('request',r=>{if(r.method()==='POST')report.commands.push({url:r.url(),body:r.postDataJSON()});});
  const numeric=value=>String(value).includes('/')?String(value).split('/').reduce((a,b)=>Number(a)/Number(b)):Number(value);
  const app=()=>page.evaluate(()=>window.__zombieInspection.app),until=async(fn,label,timeout=30000)=>{const end=Date.now()+timeout;while(Date.now()<end){const value=await fn();if(value)return value;await page.waitForTimeout(30);}throw Error('Timeout '+label);};
  const call=async(route,body)=>{const r=body===undefined?await page.request.get(route):await page.request.post(route,{data:body});assert(r.ok(),route+' '+await r.text());return r.json();};
  const selected=async id=>{await page.locator(`.sidebar button.run-card[data-run-id="${id}"]`).click();await until(async()=>{const a=await app();return a.run_id===id&&a.viewer_load.phase==='ready'&&!a.view_pending;},'selected '+id);};
  const seek=async time=>{await openExactEditor(page,'replay-exact-time',[]);await page.getByTestId('replay-exact-time').fill(time);await page.getByTestId('replay-seek').click();await until(async()=>{const a=await app();return a.mode==='replay'&&numeric(a.view.time)===numeric(time)&&!a.view_pending;},'seek '+time);};
  const create=async()=>{const c=await call('/api/runs',{config:{preset:'small',scenario:engine+' control independence',horizon:10000,population:{humans:2,zombies:1},execution:{workers:1}},command_id:randomUUID(),start:false});await until(async()=>{const rows=await call('/api/runs');return rows.find(r=>r.id===c.run_id&&r.status==='paused');},'started');await selected(c.run_id);await page.getByTestId('run-start').click();await until(async()=>{const a=await app();return a.command?.status==='applied'&&a.run.status==='running'&&!a.pending&&!a.view_pending;},'GUI start receipt');return c.run_id;};
  const terminated=async id=>until(async()=>{const rows=await call('/api/runs');return rows.find(r=>r.id===id&&r.status==='terminated'&&r.resource_status.cleanup_complete);},'terminate cleanup');
  await page.goto(url);await page.getByTestId('run-chooser').waitFor();
  report.assets=await page.locator('script[src]').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('src')));
  for(const mode of ['held','failed','aborted']){
   const id=await create(),pattern=`**/api/runs/${id}/view?**`;let release,ready=false,catalogReady=false;
   const held=new Promise(resolve=>release=resolve);releases.push(release);
   await page.route(pattern,async route=>{try{const response=await route.fetch();ready=true;await held;if(mode==='failed')await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected display failure'})});else if(mode==='aborted')await route.abort();else await route.fulfill({response});}catch{}});
   await page.route('**/api/runs',async route=>{try{const response=await route.fetch();catalogReady=true;await held;if(mode==='failed')await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected catalog failure'})});else if(mode==='aborted')await route.abort();else await route.fulfill({response});}catch{}});
   await page.getByTestId('run-pause').click();await until(async()=>{const a=await app();return a.command?.status==='applied'&&a.command?.run_status==='paused'&&!a.pending;},'pause acknowledged without view');await until(()=>ready&&catalogReady,'held view and catalog');
   assert.equal(await page.getByTestId('run-terminate').isDisabled(),false);
   if(mode!=='held'){release();await page.waitForTimeout(150);assert.equal((await app()).command.status,'applied');assert.equal(await page.getByTestId('run-terminate').isDisabled(),false);}
   if(mode==='held')await page.screenshot({path:path.join(output,engine+'-controls-ready-during-view.png'),fullPage:true});
   await page.getByTestId('run-terminate').click();await terminated(id);release();await page.unroute(pattern);await page.unroute('**/api/runs');report.checks.push('Terminate independent of '+mode+' post-ack view and catalog');
  }
  // A lost mutation response retains the same command and generation for retry.
  {
   const id=await create(),pattern=`**/api/runs/${id}/commands`;let lost=true,original;
   await page.route(pattern,async route=>{const body=route.request().postDataJSON();if(lost&&body.operation==='pause'){lost=false;original=body;await route.fetch();await route.abort();}else await route.continue();});
   await page.getByTestId('run-pause').click();await page.getByTestId('execution-reconcile').waitFor();assert.equal(await page.getByTestId('run-terminate').isDisabled(),true);
   await page.getByTestId('execution-reconcile').click();await until(async()=>{const a=await app();return a.command?.status==='applied'&&a.command.command_id===original.command_id&&!a.pending;},'original receipt reconciled');
   const retries=report.commands.filter(c=>c.body.command_id===original.command_id);assert.equal(retries.length,2);assert.deepEqual(retries[0].body,retries[1].body);
   await page.unroute(pattern);await page.getByTestId('run-terminate').click();await terminated(id);report.checks.push('Lost acknowledgement keeps immutable command identity and guard through retry');
  }
  // An external client advances the generation: rejection and explicit refresh remain required.
  {
   const id=await create();await call(`/api/runs/${id}/commands`,{operation:'pause',command_id:randomUUID()});
   await until(async()=>{const a=await app();return a.run.generation===2&&a.run.status==='paused';},'external generation visible');
   await page.getByTestId('run-pause').click();await page.getByTestId('command-refresh').waitFor();assert.equal((await app()).command.status,'rejected');
   await page.getByTestId('command-refresh').click();await page.getByTestId('run-pause').click();await until(async()=>{const a=await app();return a.command?.status==='applied'&&a.command.generation===3&&!a.pending;},'explicit stale control refresh');
   await page.getByTestId('run-terminate').click();await terminated(id);report.checks.push('Stale second-client command rejected; explicit Refresh controls recovers');
  }
  const commandCount=report.commands.length;
  await selected('replay-a');
  // A pending explicit seek owns the cursor; playback cannot start from the old view.
  {
   await seek('0');let ready=false,release;const held=new Promise(resolve=>release=resolve);releases.push(release);const pattern='**/api/runs/replay-a/view?**';
   await page.route(pattern,async route=>{try{const response=await route.fetch();ready=true;await held;await route.fulfill({response});}catch{}});
   await openExactEditor(page,'replay-exact-time',[]);await page.getByTestId('replay-exact-time').fill('6');await page.getByTestId('replay-seek').click();await until(()=>ready,'manual seek response held');
   assert.equal(await page.getByTestId('replay-pause').isDisabled(),true);await page.getByTestId('replay-pause').evaluate(button=>button.click());await page.waitForTimeout(600);assert.equal((await app()).view.time,'0');
   release();await until(async()=>{const a=await app();return a.view.time==='6'&&!a.view_pending;},'manual seek accepted');await page.unroute(pattern);
   await page.getByTestId('view-pacing').selectOption('1');await page.getByTestId('replay-pause').click();await until(async()=>numeric((await app()).view.time)>6,'replay starts from accepted manual cursor');await page.getByTestId('replay-pause').click();await until(async()=>!(await app()).view_pending,'replay pause settled');
   report.checks.push('Pending explicit seek blocks playback start; resumed playback starts at accepted cursor');
  }
  for(const delay of [0,900,2100]){
   await seek('0');await page.getByTestId('view-pacing').selectOption('4');
   let active=0,max=0,requests=0;const accepted=[],pattern='**/api/runs/replay-a/view?**';
   await page.route(pattern,async route=>{active++;max=Math.max(max,active);requests++;try{const response=await route.fetch();await new Promise(resolve=>setTimeout(resolve,delay));await route.fulfill({response});accepted.push(new URL(route.request().url()).searchParams.get('time'));}catch{}finally{active--;}});
   await page.getByTestId('replay-pause').click();await until(async()=>{const a=await app();return a.view.time!=='0';},'playback displayed with delay '+delay,15000);
   // Pausing retains one current response but discards any coalesced demand.
   await page.getByTestId('replay-pause').click();const sentAtPause=requests;
   await until(()=>active===0,'paused in-flight completion');await page.waitForTimeout(600);
   assert.equal(requests,sentAtPause);assert.equal(max,1);assert(accepted.length>=1);assert.equal((await app()).view_pending,false);
   const number=value=>value.includes('/')?value.split('/').reduce((a,b)=>Number(a)/Number(b)):Number(value);
   for(let i=1;i<accepted.length;i++)assert(number(accepted[i])>=number(accepted[i-1]));
   report.checks.push({playback_delay_ms:delay,requests,max_in_flight:max,accepted});await page.unroute(pattern);
  }
  // Explicit seek supersedes playback; releasing obsolete response cannot overwrite it.
  await seek('0');let release,heldReady=false;const held=new Promise(resolve=>release=resolve);releases.push(release);const pattern='**/api/runs/replay-a/view?**';let first=true;
  await page.route(pattern,async route=>{try{const response=await route.fetch();if(first){first=false;heldReady=true;await held;}await route.fulfill({response});}catch{}});
  await page.getByTestId('replay-pause').click();await until(()=>heldReady,'pending playback');await seek('7.25');release();await page.waitForTimeout(200);assert.equal((await app()).view.time,'29/4');await page.unroute(pattern);report.checks.push('Explicit seek invalidates obsolete playback and stops its queue');
  // Run change similarly owns the view and cannot receive the old response.
  let releaseOld,oldReady=false;const old=new Promise(resolve=>releaseOld=resolve);releases.push(releaseOld);
  await page.route(pattern,async route=>{try{const response=await route.fetch();oldReady=true;await old;await route.fulfill({response});}catch{}});
  await page.getByTestId('replay-pause').click();await until(()=>oldReady,'old run playback');await selected('replay-b');releaseOld();await page.waitForTimeout(200);assert.equal((await app()).view.run_id,'replay-b');await page.unroute(pattern);report.checks.push('Run switch discards obsolete playback response');
  assert.equal(report.commands.length,commandCount,'Playback must send no mutations');assert.deepEqual(report.errors,[]);report.passed=true;
 }catch(error){report.error=error.stack;if(page)try{report.failure=await page.evaluate(()=>{const a=window.__zombieInspection.app;return {run_id:a.run_id,status:a.run?.status,command:a.command,pending:a.pending,view_pending:a.view_pending,viewer_load:a.viewer_load};});await page.screenshot({path:path.join(output,engine+'-failure.png'),fullPage:true});}catch{}throw error;}
 finally{for(const release of releases)release();fs.writeFileSync(path.join(output,engine+'.json'),JSON.stringify(report,null,2)+'\n');await browser.close();console.log(JSON.stringify({passed:report.passed,engine,checks:report.checks,error:report.error}));}
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
