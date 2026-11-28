/* I32 packaged-browser checks. All mutations target the harness's disposable workspace. */
const {chromium,firefox}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{randomUUID}=require('node:crypto');
const [url,output,engine='chromium']=process.argv.slice(2),root=path.resolve(__dirname,'..');
const original=JSON.parse(fs.readFileSync(path.join(root,'artifacts/issue32-review/user-config/ecf295485c124a2c8a17a5ac0a215118.json'))).config;
(async()=>{
 const report={engine,passed:false,checks:[],requests:[],preparations:[],page_errors:[],owned_runs:[]};
 const browser=await(engine==='firefox'?firefox:chromium).launch({headless:true,...(engine==='firefox'?{}:{executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']})});
 let page;
 try{
  page=await browser.newPage({baseURL:url,viewport:{width:1440,height:1100}});page.on('pageerror',error=>report.page_errors.push(error.message));
  page.on('request',request=>{if(request.method()==='POST')report.requests.push({path:new URL(request.url()).pathname,body:request.postDataJSON()});});
  page.on('response',async response=>{if(response.url().endsWith('/api/config/prepare'))try{const body=await response.json();report.preparations.push({status:response.status(),artifact_id:body.artifact_id,resolved_seed:body.resolved?.seed,initialization_status:body.initialization_status,diagnostics:body.diagnostics,code:body.code});}catch{}});
  const until=async(fn,label,timeout=40000)=>{const end=Date.now()+timeout;while(Date.now()<end){const value=await fn();if(value)return value;await page.waitForTimeout(25);}throw Error('Timeout '+label);};
  const call=async(route,body)=>{const response=body===undefined?await page.request.get('/api'+route):await page.request.post('/api'+route,{data:body});assert(response.ok(),route+' '+await response.text());return response.json();};
  const capture=()=>page.evaluate(()=>window.__zombieInspection.configuration);
  const state=()=>page.evaluate(()=>window.__zombieInspection.app);
  const count=async()=> (await call('/runs')).length;
  const prepared=()=>until(async()=>{const c=await capture();return c.initialization?.phase==='ready'&&!c.start_disabled&&c.artifact_id?c:false;},'prepared state');
  const failed=()=>until(async()=>{const c=await capture();return c.initialization?.phase==='failed'&&c.issues.length?c:false;},'inline failure');
  const load=async config=>{
   if(!await page.getByRole('dialog').isVisible())await page.getByTestId('config-edit-new').click();
   await until(async()=>!(await page.getByTestId('config-validate').isDisabled()),'configuration ready');
   const details=page.getByText('Advanced configuration · JSON',{exact:true});
   if(!await page.getByLabel('Advanced configuration JSON').isVisible())await details.click();
   await page.getByTestId('config-import').setInputFiles({name:'i32-owned.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(config))});
   await until(async()=>{const c=await capture();return c.draft.seed===config.seed&&!c.start_disabled;},'import ready');
   await page.getByPlaceholder('Example: 42, 43, 44').fill('');
  };
  const close=async()=>{await page.getByRole('button',{name:'Close configuration',exact:true}).click();await page.getByRole('dialog').waitFor({state:'hidden'});};
  const settleRuns=async ids=>{
   for(const id of ids){
    assert((await call('/runs')).some(value=>value.id===id));
    await until(async()=>{const r=(await call('/runs')).find(value=>value.id===id);return r&&['completed','terminated','failed'].includes(r.status)&&r.resource_status.cleanup_complete;},'run cleanup '+id);
   }
  };
  const launch=async()=>{
   const before=new Set((await call('/runs')).map(row=>row.id));await page.getByTestId('config-launch').click();
   await page.getByRole('dialog').waitFor({state:'hidden',timeout:60000});
   const created=(await call('/runs')).filter(row=>!before.has(row.id));assert(created.length);report.owned_runs.push(...created.map(row=>row.id));await settleRuns(created.map(row=>row.id));return created;
  };
  const small=(seed=42)=>({scenario:`I32 ${engine} small`,seed,horizon:0.25,world:{length:100,width:100},population:{humans:2,zombies:1,infected:0,human_roles:{},zombie_roles:{}},placement:{sampler:'exact',allow_approximate:false,max_attempts:10000,max_point_attempts:10000},execution:{workers:1}});
  await page.goto(url);await page.getByTestId('run-chooser').waitFor();
  const initialCount=await count();
  await load(original);const originalDraft=await page.getByLabel('Advanced configuration JSON').inputValue();
  await page.getByTestId('config-validate').click();const bad=await failed();assert.equal(await count(),initialCount);assert.equal(await page.getByLabel('Advanced configuration JSON').inputValue(),originalDraft);assert.equal(bad.draft.placement.sampler,'exact');assert.match(await page.getByTestId('config-result').textContent(),/does not prove infeasibility/i);assert.equal(bad.issues[0].path,'placement');
  await page.screenshot({path:path.join(output,engine+'-reported-failure.png'),fullPage:true});report.checks.push('Actual 20×20/40-agent Validate reports exact budget exhaustion in editor; draft and run catalog unchanged');
  await close();await load(original);await page.getByTestId('config-launch').click();await failed();assert.equal(await count(),initialCount);assert(await page.getByRole('dialog').isVisible());report.checks.push('Direct Launch also prepares and fails before admission');
  // Genuine seed-dependent exact failures demonstrate all-seed preflight.
  await close();await load({...small(0),population:{humans:3,zombies:1,human_roles:{},zombie_roles:{}},placement:{sampler:'exact',allow_approximate:false,max_attempts:1,max_point_attempts:10000}});
  await page.getByPlaceholder('Example: 42, 43, 44').fill('0,1');await page.getByTestId('config-launch').click();await failed();assert.equal(await count(),initialCount);assert.match(await page.getByTestId('config-result').textContent(),/[Ss]eed 1/);report.checks.push('Real seed0 success followed by seed1 exhaustion admits no partial batch');
  await page.getByPlaceholder('Example: 42, 43, 44').fill('0,3');const batch=await launch();assert.equal(batch.length,2);assert.deepEqual(batch.map(row=>row.config.seed).sort((a,b)=>a-b),[0,3]);report.checks.push('All-success two-seed batch launches distinct runs from prepared inputs');
  await load(small());await page.getByTestId('config-validate').click();const validated=await prepared();const artifact=validated.artifact_id;
  await page.getByTestId('config-preview').click();const preview=await prepared();assert.equal(preview.artifact_id,artifact);assert(preview.preview);const expected=Object.values(preview.preview.state.agents).map(agent=>({id:agent.id,type:agent.type,role:agent.role,x:agent.x,y:agent.y}));
  const rows=await launch();assert.equal(rows.length,1);const run=rows[0];const request=report.requests.find(item=>item.path==='/api/runs'&&item.body.prepared_artifact_id===artifact);assert(request);
  const initial=await call(`/runs/${run.id}/view?time=0`);const actual=Object.values(initial.state.agents).map(agent=>({id:agent.id,type:agent.type,role:agent.role,x:agent.x,y:agent.y}));assert.deepEqual(actual,expected);const manifest=JSON.parse(fs.readFileSync(path.join(output,'workspace','runs',run.id,'manifest.json')));assert.equal(manifest.initialization_preparation?.reused_preview_id,artifact);report.artifact_reuse={run_id:run.id,artifact_id:artifact};report.checks.push('Validate→Preview→Launch reuses identical artifact, initial positions, roles and seed');
  await load(small(43));await page.getByTestId('config-preview').click();await prepared();await page.getByTestId('config-seed').fill('44');assert.equal((await capture()).artifact_id,'');await page.getByTestId('config-seed').blur();await page.getByTestId('config-validate').click();const changed=await prepared();assert.notEqual(changed.artifact_id,artifact);assert.match(await page.getByTestId('config-result').textContent(),/seed 44/);report.checks.push('Editing seed clears readiness and prepares the new seed');
  // Check both budget inputs and a narrow, readable failed-state layout.
  await page.getByTestId('config-placement.max_attempts').fill('');await page.getByTestId('config-placement.max_attempts').blur();assert.equal(await page.getByTestId('config-launch').isDisabled(),true);await page.getByTestId('config-placement.max_attempts').fill('10000');await page.getByTestId('config-placement.max_attempts').blur();assert.equal((await capture()).artifact_id,'');
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(output,engine+'-narrow-budgets.png'),fullPage:true});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);await page.setViewportSize({width:1440,height:1100});report.checks.push('Budget drafts validate without hidden defaults; narrow layout has no document overflow');await close();
  // Cancellation kills only disposable preparation work, including editor close.
  for(const via of ['cancel','close']){
   await load({...original,placement:{...original.placement,max_attempts:1000000000}});const before=await count();await page.getByTestId('config-preview').click();
   await until(async()=> (await call('/shutdown')).readers.active>0,'active preparation');
   if(via==='cancel'){await page.getByTestId('config-cancel-preparation').click();await until(async()=>!(await page.getByTestId('config-validate').isDisabled()),'cancelled editor ready');assert.match(await page.getByTestId('config-result').textContent(),/cancelled/i);assert.equal((await capture()).artifact_id,'');await close();}
   else await close();
   await until(async()=> (await call('/shutdown')).readers.active===0,'cancelled reader cleanup');assert.equal(await count(),before);report.checks.push(via+' during huge exact budget cancels reader and admits no simulation');
  }
  await load(small());assert.equal((await capture()).artifact_id,'');await close();
  // Exercise the reported geometry through ordinary coherent-resize controls.
  await load(original);for(const dimension of ['length','width']){await page.getByTestId('config-world.'+dimension).fill('200');await page.getByTestId('config-world.'+dimension).blur();}
  await page.getByTestId('config-horizon').fill('0.25');await page.getByTestId('config-horizon').blur();
  await page.getByTestId('config-preview').click();const larger=await prepared();assert.equal(Object.keys(larger.preview.state.agents).length,40);assert.equal(larger.draft.placement.minimum_separation,2);assert.equal(larger.draft.placement.cross_type_separation,15);assert.equal(larger.draft.placement.sampler,'exact');
  await page.screenshot({path:path.join(output,engine+'-exact-ready.png'),fullPage:true});const largerRun=(await launch())[0];report.checks.push('Ordinary resize to200m preserves40 agents and2m/15m spacing; exact prepared run starts');
  // A lost mutation response is reconciled using its original identity.
  await load(small(45));let lost=false;const startIndex=report.requests.length;
  await page.route('**/api/runs',async route=>{if(route.request().method()==='POST'&&!lost){lost=true;await route.fetch();await route.abort();}else await route.continue();});
  await launch();await page.unroute('**/api/runs');const creates=report.requests.slice(startIndex).filter(row=>row.path==='/api/runs');assert.equal(creates.length,1);report.checks.push('Lost create response resolves original receipt with exactly one create request');
  // Prolonged uncertainty blocks new admission; manual recovery reuses original body.
  await load(small(46));let outage=true,first=true;const unknownStart=report.requests.length,beforeUnknown=new Set((await call('/runs')).map(row=>row.id));
  await page.route('**/api/runs',async route=>{if(route.request().method()==='POST'&&first){first=false;await route.fetch();await route.abort();}else await route.continue();});
  await page.route('**/api/commands/**',async route=>{if(outage)await route.abort();else await route.continue();});
  await page.getByTestId('config-launch').click();await page.getByTestId('config-reconcile-launch').waitFor();assert.equal(await page.getByTestId('config-launch').isDisabled(),true);
  outage=false;await page.getByTestId('config-reconcile-launch').click();await page.getByRole('dialog').waitFor({state:'hidden'});await page.unroute('**/api/runs');await page.unroute('**/api/commands/**');
  const retried=report.requests.slice(unknownStart).filter(row=>row.path==='/api/runs');assert.equal(retried.length,2);assert.deepEqual(retried[0].body,retried[1].body);const unknownRuns=(await call('/runs')).filter(row=>!beforeUnknown.has(row.id));assert.equal(unknownRuns.length,1);report.owned_runs.push(unknownRuns[0].id);await settleRuns(unknownRuns.map(row=>row.id));report.checks.push('Unknown create locks admission; Check original launch reuses command/body and creates one run');
  assert.deepEqual(report.page_errors,[]);report.passed=true;
 }catch(error){report.error=error.stack;if(page)try{report.failure=await page.evaluate(()=>({configuration:window.__zombieInspection.configuration,app:{run_id:window.__zombieInspection.app.run_id}}));await page.screenshot({path:path.join(output,engine+'-failure.png'),fullPage:true});}catch{}throw error;}
 finally{fs.writeFileSync(path.join(output,engine+'.json'),JSON.stringify(report,null,2)+'\n');await browser.close();console.log(JSON.stringify({engine,passed:report.passed,checks:report.checks,error:report.error}));}
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
