/* Real live dense default-policy experiment, with bounded delayed WebSocket delivery. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{randomUUID,createHash}=require('node:crypto');
const [url,output,configPath]=process.argv.slice(2),config=JSON.parse(fs.readFileSync(configPath));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const report={passed:false,config_sha256:createHash('sha256').update(fs.readFileSync(configPath)).digest('hex'),scope:'Live default-policy dense scene with identical copied configuration in two owned runs. Shared-host observations; not a real-time guarantee or rendering FPS benchmark. Frame age is time since the last accepted scene, not an unavailable authoritative commit timestamp.',cases:[]};
 try{
  for(const delay of [0,1200]){
   const context=await browser.newContext({baseURL:url,viewport:{width:1440,height:1100}}),page=await context.newPage();
   const item={reader_delay_ms:delay,samples:[],errors:[]};report.cases.push(item);page.on('pageerror',error=>item.errors.push(error.message));
   await page.addInitScript(delay=>{
    const Native=window.WebSocket;window.__liveDiagnostic={pending:0,max_pending:0,frames:[]};
    window.WebSocket=class extends Native{
     constructor(...args){super(...args);const socket=this,diagnostic=window.__liveDiagnostic,send=socket.send;let wrapped;
      Object.defineProperty(socket,'onmessage',{configurable:true,set(handler){if(wrapped)socket.removeEventListener('message',wrapped);wrapped=event=>{const data=JSON.parse(event.data),row={sequence:data.sequence,revision:data.revision,time:data.time,received_at_ms:performance.now(),bytes:event.data.length};diagnostic.frames.push(row);diagnostic.pending++;diagnostic.max_pending=Math.max(diagnostic.max_pending,diagnostic.pending);const deliver=()=>{diagnostic.pending--;row.delivered_at_ms=performance.now();handler?.call(socket,event);};if(delay)setTimeout(deliver,delay);else deliver();};socket.addEventListener('message',wrapped);}});
      socket.send=function(value){try{const ack=JSON.parse(value).ack;const row=diagnostic.frames.findLast(frame=>frame.sequence===ack&&frame.ack_at_ms===undefined);if(row)row.ack_at_ms=performance.now();}catch{}return send.call(socket,value);};
     }
    };
   },delay);
   const call=async(route,body)=>{const r=body===undefined?await page.request.get(route):await page.request.post(route,{data:body});assert(r.ok(),route+' '+await r.text());return r.json();};
   const until=async(fn,label,timeout=90000)=>{const end=Date.now()+timeout;while(Date.now()<end){const result=await fn();if(result)return result;await page.waitForTimeout(100);}throw Error('Timeout '+label);};
   await page.goto(url);await page.getByTestId('run-chooser').waitFor();const created=await call('/api/runs',{config,start:false,command_id:randomUUID()});item.run_id=created.run_id;
   await until(async()=>{const rows=await call('/api/runs');return rows.find(r=>r.id===item.run_id&&r.status==='paused');},'dense initialized');
   await page.locator(`.sidebar button.run-card[data-run-id="${item.run_id}"]`).click();await page.waitForFunction(()=>{const a=window.__zombieInspection.app;return a.viewer_load.phase==='ready'&&!a.view_pending;});
   item.initial=await page.evaluate(()=>{const a=window.__zombieInspection.app,agents=Object.values(a.view.state.agents);return {world:a.view.state.world,population:agents.length,humans:agents.filter(x=>x.type==='Human').length,zombies:agents.filter(x=>x.type==='Zombie').length,models:[...new Set(agents.map(x=>x.model_assignment?.model_id))],worker_budget:a.run.frontier.worker_budget,semantic_fingerprint:a.run.config.fingerprint};});
   assert.equal(item.initial.population,200);assert.equal(item.initial.humans,100);assert.equal(item.initial.zombies,100);assert.equal(Number(item.initial.world.length),100);assert.equal(Number(item.initial.world.width),100);
   await page.getByTestId('run-start').click();await until(async()=>page.evaluate(()=>{const a=window.__zombieInspection.app;return a.command?.status==='applied'&&a.run.status==='running'&&!a.pending;}),'dense start receipt');
   const started=Date.now(),number=value=>String(value).includes('/')?String(value).split('/').reduce((a,b)=>Number(a)/Number(b)):Number(value);
   while(Date.now()-started<90000){
    const sample=await page.evaluate(()=>{const a=window.__zombieInspection.app,t=window.__zombieInspection.transport,at=performance.now(),last=t.application_trace.at(-1);return {at_ms:at,displayed_time:a.view?.time,displayed_revision:a.view?.revision,summary_time:a.run?.frontier?.time,summary_revision:a.run?.frontier?.revision,status:a.run?.status,age_since_scene_application_ms:last?at-last.at:null,application_count:t.application_trace.length,queue_depth:t.queue_depth,max_queue_depth:t.max_queue_depth,delayed_frames_pending:window.__liveDiagnostic.pending};});
    sample.elapsed_ms=Date.now()-started;item.samples.push(sample);
    if(sample.elapsed_ms>=20000&&number(sample.displayed_time)>=2&&new Set(item.samples.map(s=>s.displayed_revision)).size>=3)break;
    await page.waitForTimeout(250);
   }
   item.stream=await page.evaluate(()=>window.__liveDiagnostic);item.distinct_displayed_revisions=[...new Set(item.samples.map(s=>s.displayed_revision))];item.last=item.samples.at(-1);
   assert(number(item.last.displayed_time)>=2);assert(item.distinct_displayed_revisions.length>=3);assert(item.stream.frames.length>=2);assert(item.stream.max_pending<=1);assert(item.last.max_queue_depth<=1);assert.deepEqual(item.errors,[]);
   await page.screenshot({path:path.join(output,`live-delay-${delay}.png`),fullPage:true});
   const requestedAt=Date.now();await page.getByTestId('run-terminate').click();const terminal=await until(async()=>{const rows=await call('/api/runs');return rows.find(r=>r.id===item.run_id&&r.status==='terminated'&&r.resource_status.cleanup_complete);},'dense terminal cleanup');
   item.termination={elapsed_ms:Date.now()-requestedAt,status:terminal.status,cleanup_complete:terminal.resource_status.cleanup_complete,frontier:terminal.frontier};
   item.summary={wall_ms:item.last.elapsed_ms,displayed_time:item.last.displayed_time,displayed_revision:item.last.displayed_revision,distinct_revisions:item.distinct_displayed_revisions.length,frames:item.stream.frames.length,max_transport_queue:item.last.max_queue_depth,max_delayed_frames:item.stream.max_pending,max_scene_age_ms:Math.max(...item.samples.map(s=>s.age_since_scene_application_ms||0))};
   await context.close();console.log(JSON.stringify({delay,summary:item.summary,termination_ms:item.termination.elapsed_ms}));
  }
  report.passed=true;
 }catch(error){report.error=error.stack;throw error;}
 finally{fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2)+'\n');await browser.close();}
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
