/* I30/I31 behavior regressions: delayed reads, immutable receipt retries, playback ownership. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),ts=require('../node_modules/typescript');
require.extensions['.ts']=(module,file)=>module._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText,file);
const {ExecutionSession}=require('../src/core/ExecutionSession.ts'),{RunCatalog}=require('../src/core/RunCatalog.ts'),{ReplaySession}=require('../src/core/ReplaySession.ts');
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const settle=async()=>{for(let i=0;i<20;i++)await Promise.resolve();};
(async()=>{
 const checks=[];
 for(const ending of ['held','failed','aborted']){
  const view=deferred(),summary=deferred(),calls=[],errors=[];let generation=1;
  const catalog=new RunCatalog(()=>summary.promise);catalog.setRows([{id:'a',generation:1,status:'running',frontier:{revision:'1'}}]);
  const execution=new ExecutionSession({identity:()=> 'a',run:()=>catalog.rows[0],starting:()=>false,live:()=>true,loadView:()=>view.promise,requested(){},applied(){},error:e=>errors.push(e)},catalog,async(url,body)=>{calls.push(body);return {status:'applied',run_status:body.operation==='terminate'?'terminated':'paused',generation:++generation,revision:'1',time:'0'};},()=>String(calls.length));
  await execution.execute('pause');await settle();assert.equal(execution.pending,false);assert.equal(execution.generations.current.a,2);
  if(ending!=='held'){view.reject(Object.assign(Error(ending),{name:ending==='aborted'?'AbortError':'Error'}));summary.reject(Error('catalog '+ending));await settle();assert.equal(execution.result.status,'applied');}
  await execution.execute('terminate');assert.equal(calls.length,2);assert.equal(calls[1].generation,2);assert.equal(execution.pending,false);
  if(ending==='held'){view.resolve();summary.resolve([]);}await settle();assert.equal(errors.filter(Boolean).length,0);checks.push('post-ack view/catalog '+ending);
 }
 {
  let offline=true,selected='a',generation=1;const calls=[],errors=[];const catalog=new RunCatalog(async()=>[{id:'a',generation:99,status:'paused'}]);catalog.setRows([{id:'a',generation:1,status:'running'}]);
  const execution=new ExecutionSession({identity:()=>selected,run:()=>catalog.rows[0],starting:()=>false,live:()=>false,loadView:async()=>{},requested(){},applied(){},error:e=>errors.push(e)},catalog,async(url,body)=>{calls.push(structuredClone(body));if(offline)throw Error('lost response');return {status:'applied',command_id:body.command_id,run_status:'paused',generation:++generation,revision:'1',time:'0'};},()=> 'retained-id');
  await execution.execute('pause');assert(execution.pending);assert.equal(execution.uncertain.body.command_id,'retained-id');await execution.execute('terminate');assert.equal(calls.length,1);
  offline=false;selected='b';await execution.retry();assert.deepEqual(calls[1],calls[0]);assert.equal(execution.generations.current.a,2);assert(!execution.pending);assert.equal(execution.result,undefined);checks.push('unknown outcome serializes, original identity/generation retained across run switch');
 }
 {
  const catalog=new RunCatalog(async()=>[{id:'a',generation:7,status:'paused'}]);catalog.setRows([{id:'a',generation:6,status:'running'}]);let sent;const execution=new ExecutionSession({identity:()=> 'a',run:()=>catalog.rows[0],starting:()=>false,live:()=>false,loadView:async()=>{},requested(){},applied(){},error(){}},catalog,async(url,body)=>{sent=body;return {status:'rejected',error:'stale'};});execution.generations.current.a=6;await execution.execute('pause');assert.equal(sent.generation,6);assert.equal(execution.generations.current.a,6);assert(!execution.pending);checks.push('stale-client rejection retains guarded generation until explicit refresh');
 }
 {
  let displayed='0',ended=0,active=0,max=0;const calls=[],desired=[];
  const replay=new ReplaySession(time=>{const d=deferred();calls.push({time,d});active++;max=Math.max(max,active);return d.promise.then(()=>{displayed=time;active--;});},()=>displayed,t=>desired.push(t),()=>ended++);
  replay.start();replay.tick('10',1);await settle();for(let i=0;i<9;i++)replay.tick('10',1);assert.equal(calls.length,1);assert.equal(replay.target,'5');
  calls[0].d.resolve();await settle();assert.equal(displayed,'1/2');assert.equal(calls.length,2);assert.equal(calls[1].time,'5');assert.equal(max,1);
  replay.tick('10',1);replay.pause();calls[1].d.resolve();await settle();assert.equal(displayed,'5');assert.equal(calls.length,2);assert(!replay.pending);
  replay.start();replay.tick('10',16);await settle();assert.equal(calls[2].time,'10');calls[2].d.resolve();await settle();assert.equal(ended,1);assert.equal(calls.length,3);checks.push('coalesced slow playback, one read, exact rational targets, pause finishes in-flight, terminal frontier');
 }
 {
  let displayed='0';const calls=[];const replay=new ReplaySession(time=>{const d=deferred();calls.push({time,d});return d.promise;},()=>displayed,()=>{},()=>{});
  replay.start();replay.tick('10',1);await settle();replay.tick('10',1);replay.invalidate();displayed='7';replay.start();replay.tick('10',1);await settle();assert.equal(calls[1].time,'15/2');calls[0].d.resolve();await settle();assert.equal(calls.length,2);calls[1].d.resolve();await settle();replay.dispose();checks.push('invalidated request cannot drain old queued demand into a new context');
 }
 {
  const catalog=new RunCatalog(async()=>[]);catalog.setRows([{id:'a',generation:1,status:'running'}]);
  const execution=new ExecutionSession({identity:()=> 'a',run:()=>catalog.rows[0],starting:()=>false,live:()=>false,loadView:async()=>{},requested(){},applied(){throw Error('presentation callback');},error(){}},catalog,async()=>({status:'applied',run_status:'paused',generation:2,revision:'1',time:'0'}));
  await execution.execute('pause');assert.equal(execution.pending,false);assert.equal(execution.uncertain,undefined);assert.equal(execution.result.status,'applied');assert.equal(execution.generations.current.a,2);checks.push('post-ack presentation failure cannot re-lock or reclassify mutation');
 }
 {
  const calls=[];const replay=new ReplaySession(async time=>calls.push(time),()=> '0',()=>{},()=>{});
  replay.start();replay.tick('10',1);replay.invalidate();await settle();assert.deepEqual(calls,[]);checks.push('invalidating before read microtask prevents obsolete request from aborting explicit seek');
 }
 {
  const {terminationNotice}=require('../src/runLifecycle.ts');
  assert.match(terminationNotice({status:'running',resource_status:{phase:'termination_requested',execution_phase:'waiting_for_model'}}),/model call to return safely/);
  assert.match(terminationNotice({status:'running',resource_status:{phase:'termination_requested',execution_phase:'publishing_checkpoint'}}),/already-started checkpoint safely/);
  assert.match(terminationNotice({status:'terminated',resource_status:{phase:'stopping',worker_active:true,cleanup_complete:false}}),/cleanup is still pending/);
  checks.push('Truthful model, checkpoint and cleanup phase messages');
 }
 console.log(JSON.stringify({passed:true,checks}));
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
