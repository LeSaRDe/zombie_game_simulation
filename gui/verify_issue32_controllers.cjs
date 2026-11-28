/* I32 behavior contracts against the production controllers, with controlled transport races. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),ts=require(path.join(__dirname,'node_modules/typescript'));
require.extensions['.ts']=(module,file)=>module._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,esModuleInterop:true}}).outputText,file);
global.window={};global.crypto=require('node:crypto').webcrypto;
const {ConfigurationEditor}=require('./src/core/ConfigurationEditor.ts');
const {parseNumericText,configurationNumberRules}=require('./src/numericDraft.ts');
const {applyRoleEdits}=require('./src/roleAllocation.ts');
const report={checks:[],passed:false};
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
function fixture(overrides={}){
 const requests=[],callbacks=[],artifacts=new Map();let seq=0;
 const config={scenario:'controller-check',seed:42,world:{length:100,width:100},population:{humans:2,zombies:1},placement:{sampler:'exact',allow_approximate:false,max_attempts:10000,max_point_attempts:10000}};
 const defaultApi=async(route,body,signal)=>{
  if(route==='/config/validate')return {resolved:{seed:42,...structuredClone(body),fingerprint:'fixture'}};
  if(route==='/config/prepare'){
   let result=body.artifact_id&&artifacts.get(body.artifact_id);
   if(!result){result={resolved:structuredClone(body.config),artifact_id:`artifact-${++seq}`,initialization_status:'ready',diagnostics:{sampler:'exact',approximate:false,seed:body.config.seed}};artifacts.set(result.artifact_id,result);}
   return {...structuredClone(result),...(body.include_view?{view:{state:{seed:body.config.seed,agents:{}}}}:{})};
  }
  if(route==='/config/preparations/pin')return {pin_id:'owned-pin'};
  if(route==='/config/preparations/release')return {released:true};
  if(route==='/runs')return {run_id:`run-${body.config.seed}`,command_id:body.command_id,status:'accepted'};
  if(route.startsWith('/commands/'))return {status:'applied',generation:1,run_id:'recovered-run'};
  throw Error('Unexpected '+route);
 };
 const api=async(route,body,signal)=>{requests.push({route,body:structuredClone(body),signal});return overrides.api?overrides.api(route,body,signal,defaultApi):defaultApi(route,body,signal);};
 const editor=new ConfigurationEditor({onClose:()=>callbacks.push({kind:'close'}),onCreated:run=>callbacks.push({kind:'created',run}),onStartState:(run,pending,generation,uncertain)=>callbacks.push({kind:'start',run,pending,generation,uncertain}),onError:error=>callbacks.push({kind:'error',error})},api,{getItem:()=>null,setItem(){}});
 editor.setMetadata({presets:{small:config,baseline:config},models:{}});editor.setLoadingState({phase:'ready'});editor.replaceDraft(config);
 return {editor,requests,callbacks,artifacts,config};
}
async function test(name,operation){await operation();report.checks.push({name,passed:true});}
(async()=>{
 await test('Validate prepares a state; Preview and Launch reuse its artifact and seed',async()=>{
  const f=fixture();await f.editor.action('validate');assert.match(f.editor.result,/Ready to launch with seed 42/);const id=f.editor.artifactId;assert(id);assert(!f.requests.some(x=>x.route==='/runs'));
  await f.editor.action('preview');assert.equal(f.editor.artifactId,id);assert.equal(f.editor.preview.state.seed,42);
  await f.editor.action('start');const post=f.requests.find(x=>x.route==='/runs');assert.equal(post.body.prepared_artifact_id,id);assert.equal(post.body.config.seed,42);assert.equal(f.callbacks.filter(x=>x.kind==='close').length,1);assert(f.requests.some(x=>x.route.endsWith('/release')));
 });
 await test('Exact exhaustion keeps full draft and admits no simulation',async()=>{
  const f=fixture({api:async(route,body,signal,next)=>{if(route==='/config/prepare')throw Object.assign(Error('Exact placement exhausted 10000 attempts. This does not prove infeasibility.'),{code:'EXACT_PLACEMENT_EXHAUSTED',issues:[{path:'placement.max_attempts',code:'EXACT_PLACEMENT_EXHAUSTED'}],details:{attempts:10000}});return next(route,body,signal);}});
  const draft=f.editor.advanced;await f.editor.action('start');assert.equal(f.editor.advanced,draft);assert.equal(f.editor.initialization.phase,'failed');assert.equal(f.editor.initialization.diagnostics.attempts,10000);assert.match(f.editor.result,/does not prove infeasibility/);assert(!f.requests.some(x=>x.route==='/runs'));assert.equal(f.callbacks.length,0);assert(!f.editor.busy);
 });
 await test('All replicate seeds must prepare before any run is admitted',async()=>{
  const f=fixture({api:async(route,body,signal,next)=>{if(route==='/config/prepare'&&body.config.seed===43)throw Object.assign(Error('budget exhausted'),{code:'EXACT_PLACEMENT_EXHAUSTED'});return next(route,body,signal);}});f.editor.setBatchSeeds('42,43');await f.editor.action('start');assert.match(f.editor.result,/Seed 43/);assert(!f.requests.some(x=>x.route==='/runs'));assert(!f.requests.some(x=>x.route.endsWith('/pin')));
 });
 await test('Successful batch pins all inputs, admits distinct seeds, and releases once',async()=>{
  const f=fixture();f.editor.setBatchSeeds('42,43');await f.editor.action('start');const pin=f.requests.findIndex(x=>x.route.endsWith('/pin')),create=f.requests.findIndex(x=>x.route==='/runs');assert(pin>f.requests.map(x=>x.route).lastIndexOf('/config/prepare'));assert(create>pin);assert.deepEqual(f.requests.filter(x=>x.route==='/runs').map(x=>x.body.config.seed),[42,43]);assert.equal(f.callbacks.filter(x=>x.kind==='close').length,1);assert.equal(f.requests.filter(x=>x.route.endsWith('/release')).length,1);
 });
 await test('Editing seed, JSON, numeric draft and sampler invalidates readiness',async()=>{
  const f=fixture();await f.editor.action('preview');f.editor.editNumber('seed','43');assert.equal(f.editor.artifactId,'');assert.equal(f.editor.preview,undefined);assert.equal(f.editor.initialization.phase,'unchecked');await f.editor.action('validate');assert.match(f.editor.result,/seed 43/);f.editor.editAdvanced('{');assert.equal(f.editor.artifactId,'');await f.editor.action('start');assert(!f.requests.some(x=>x.route==='/runs'));f.editor.discardAdvanced();await f.editor.action('validate');f.editor.change('placement.sampler','relocation');assert.equal(f.editor.artifactId,'');assert.equal(f.editor.draft.placement.allow_approximate,false);
 });
 await test('Explicit cancel aborts preparation and ignores a late successful response',async()=>{
  const gate=deferred();let signal;const f=fixture({api:async(route,body,s,next)=>{if(route==='/config/prepare'){signal=s;await gate.promise;}return next(route,body,s);}});const work=f.editor.action('preview');while(!signal)await sleep(1);assert(f.editor.canCancelPreparation);f.editor.cancelPreparation();assert(signal.aborted);gate.resolve();await work;assert.equal(f.editor.artifactId,'');assert.equal(f.editor.preview,undefined);assert.equal(f.editor.initialization.phase,'cancelled');assert(!f.editor.busy);assert.match(f.editor.result,/draft is unchanged/);
 });
 await test('Dispose aborts preparation and cannot publish a late artifact',async()=>{
  const gate=deferred();let signal;const f=fixture({api:async(route,body,s,next)=>{if(route==='/config/prepare'){signal=s;await gate.promise;}return next(route,body,s);}});const work=f.editor.action('validate');while(!signal)await sleep(1);f.editor.dispose();gate.resolve();await work;assert(signal.aborted);assert.equal(f.editor.artifactId,'');assert.equal(f.editor.initialization.phase,'unchecked');assert.equal(f.callbacks.length,0);
 });
 await test('Cancelling an older request cannot unlock or overwrite a newer preparation',async()=>{
  const gates=[deferred(),deferred()];let calls=0;const f=fixture({api:async(route,body,s,next)=>{if(route==='/config/prepare')await gates[calls++].promise;return next(route,body,s);}});const old=f.editor.action('validate');while(calls<1)await sleep(1);f.editor.cancelPreparation();const fresh=f.editor.action('validate');while(calls<2)await sleep(1);gates[0].resolve();await old;assert(f.editor.busy);assert.equal(f.editor.artifactId,'');gates[1].resolve();await fresh;assert(f.editor.artifactId);assert(!f.editor.busy);
 });
 await test('Expired reused artifact is visibly regenerated before readiness',async()=>{
  let expired=false;const f=fixture({api:async(route,body,s,next)=>{if(route==='/config/prepare'&&body.artifact_id&&!expired){expired=true;throw Object.assign(Error('expired'),{code:'PREPARATION_EXPIRED'});}return next(route,body,s);}});await f.editor.action('validate');const first=f.editor.artifactId;await f.editor.action('start');const post=f.requests.find(x=>x.route==='/runs');assert.notEqual(post.body.prepared_artifact_id,first);assert.equal(f.requests.filter(x=>x.route==='/runs').length,1);
 });
 await test('Regenerated artifact cannot retain the expired artifact preview',async()=>{
  let expired=false;const f=fixture({api:async(route,body,s,next)=>{if(route==='/config/prepare'&&body.artifact_id&&!expired){expired=true;throw Object.assign(Error('expired'),{code:'PREPARATION_EXPIRED'});}return next(route,body,s);}});await f.editor.action('preview');const prior=f.editor.artifactId;assert(f.editor.preview);await f.editor.action('validate');assert.notEqual(f.editor.artifactId,prior);assert.equal(f.editor.preview,undefined);assert.equal(f.editor.initialization.phase,'ready');
 });
 await test('Pin expiry regenerates once before admission, never loops',async()=>{
  let pins=0;const f=fixture({api:async(route,body,s,next)=>{if(route.endsWith('/pin')&&++pins<=2)throw Object.assign(Error('expired'),{code:'PREPARATION_EXPIRED'});return next(route,body,s);}});await f.editor.action('start');assert.equal(pins,2);assert(!f.requests.some(x=>x.route==='/runs'));assert.match(f.editor.result,/expired/);assert(!f.editor.busy);
 });
 await test('Lost create response reconciles the same command without duplicate admission',async()=>{
  const f=fixture({api:async(route,body,s,next)=>{if(route==='/runs')throw Error('lost response');return next(route,body,s);}});await f.editor.action('start');const creates=f.requests.filter(x=>x.route==='/runs');assert.equal(creates.length,1);assert(f.requests.some(x=>x.route===`/commands/${creates[0].body.command_id}`));assert.equal(f.callbacks.find(x=>x.kind==='created').run,'recovered-run');assert(!f.editor.launchUncertain);
 });
 await test('Unknown create blocks new launches; recovery preserves original payload and command',async()=>{
  let outage=true;const f=fixture({api:async(route,body,s,next)=>{if(outage&&(route==='/runs'||route.startsWith('/commands/')))throw Error('offline');return next(route,body,s);}});await f.editor.action('start');assert(f.editor.launchUncertain);const first=f.requests.find(x=>x.route==='/runs').body;await f.editor.action('start');assert.equal(f.requests.filter(x=>x.route==='/runs').length,1);outage=false;await f.editor.retryLaunch();const retries=f.requests.filter(x=>x.route==='/runs');assert.equal(retries.length,2);assert.deepEqual(retries[1].body,first);assert(!f.editor.launchUncertain);assert.equal(f.callbacks.filter(x=>x.kind==='created').length,1);
 });
 await test('Known rejected start reports created run and root cause while preserving draft',async()=>{
  const f=fixture({api:async(route,body,s,next)=>route.endsWith(':start')?{status:'rejected',error:'Initialization checksum mismatch'}:next(route,body,s)});const draft=f.editor.advanced;await f.editor.action('start');assert.match(f.editor.result,/run-42/);assert.match(f.editor.result,/Initialization checksum mismatch/);assert.equal(f.editor.advanced,draft);assert.equal(f.callbacks.filter(x=>x.kind==='close').length,0);assert(!f.editor.launchUncertain);assert(f.requests.some(x=>x.route.endsWith('/release')));
 });
 await test('Unknown start recovery does not resubmit create and reconciles original start',async()=>{
  let outage=true;const f=fixture({api:async(route,body,s,next)=>{if(route.endsWith(':start')&&outage)throw Error('lost acknowledgement');return next(route,body,s);}});await f.editor.action('start');assert(f.editor.launchUncertain);outage=false;await f.editor.retryLaunch();assert.equal(f.requests.filter(x=>x.route==='/runs').length,1);assert.equal(f.callbacks.filter(x=>x.kind==='created').length,1);assert.equal(f.callbacks.filter(x=>x.kind==='close').length,1);
 });
 await test('Cancellation while pinning releases the late reservation and creates nothing',async()=>{
  const gate=deferred();let pinning=false;const f=fixture({api:async(route,body,s,next)=>{if(route.endsWith('/pin')){pinning=true;await gate.promise;}return next(route,body,s);}});const work=f.editor.action('start');while(!pinning)await sleep(1);f.editor.cancelPreparation();gate.resolve();await work;assert(!f.requests.some(x=>x.route==='/runs'));assert.equal(f.requests.filter(x=>x.route.endsWith('/release')).length,1);assert(!f.editor.busy);assert.equal(f.editor.initialization.phase,'cancelled');
 });
 await test('A later create rejection reports earlier admitted runs and releases the batch',async()=>{
  let creates=0;const f=fixture({api:async(route,body,s,next)=>{if(route==='/runs'&&++creates===2)throw Object.assign(Error('Disk admission rejected'),{status:422,code:'INVALID_REQUEST'});return next(route,body,s);}});f.editor.setBatchSeeds('42,43');await f.editor.action('start');assert.equal(f.callbacks.filter(x=>x.kind==='created').length,1);assert.match(f.editor.result,/1 run\(s\) were created: run-42/);assert.match(f.editor.result,/Disk admission rejected/);assert.equal(f.callbacks.filter(x=>x.kind==='close').length,0);assert(!f.editor.launchUncertain);assert(f.requests.some(x=>x.route.endsWith('/release')));
 });
 await test('Pin release transport failure cannot reclassify an acknowledged launch',async()=>{
  const f=fixture({api:async(route,body,s,next)=>{if(route.endsWith('/release'))throw Error('cleanup response unavailable');return next(route,body,s);}});await f.editor.action('start');assert.equal(f.callbacks.filter(x=>x.kind==='close').length,1);assert.equal(f.callbacks.filter(x=>x.kind==='error').length,0);assert(!f.editor.launchUncertain);
 });
 await test('Representable large integer seed retains the existing GUI domain',async()=>{
  const f=fixture(),seed=2**53;f.editor.replaceDraft({...f.config,seed});await f.editor.action('validate');assert.equal(f.editor.initialization.phase,'ready');await f.editor.action('start');assert.equal(f.requests.find(x=>x.route==='/runs').body.config.seed,seed);assert.equal(f.callbacks.filter(x=>x.kind==='close').length,1);
 });
 await test('Whole-configuration and per-point budgets require positive whole numbers',async()=>{
  for(const key of ['placement.max_attempts','placement.max_point_attempts']){assert.equal(parseNumericText('25000',configurationNumberRules[key]),25000);for(const bad of ['', '0','-1','1.5'])assert.throws(()=>parseNumericText(bad,configurationNumberRules[key]));}
 });
 await test('Legacy role edits retain recorded shuffle order and update sparse-map metadata',async()=>{
  const base={fingerprint:'historical',role_assignment_order:'legacy_insertion_v1',population:{humans:4,zombies:2,infected:0,human_roles:{DOCTOR:1,WARRIOR:1},zombie_roles:{RUNNER:1}},legacy_role_order:{human_roles:['WARRIOR','DOCTOR'],zombie_roles:['RUNNER']}};
  const presets={small:{population:{humans:0,zombies:0,infected:0,human_roles:{},zombie_roles:{}}}};
  const edited=structuredClone(base);applyRoleEdits(base,edited,{'Human.SCOUT':'25'},new Set(),presets);
  assert.deepEqual(edited.legacy_role_order.human_roles,['WARRIOR','DOCTOR','SCOUT','ENGINEER']);assert.deepEqual(Object.keys(edited.population.human_roles),edited.legacy_role_order.human_roles);assert.equal(edited.population.human_roles.SCOUT,1);assert.deepEqual(edited.legacy_role_order.zombie_roles,['RUNNER']);
  const metadataOnly=structuredClone(base);applyRoleEdits(base,metadataOnly,{'Human.SCOUT':'1'},new Set(),presets);assert.deepEqual(metadataOnly.population,base.population);assert.deepEqual(metadataOnly.legacy_role_order,base.legacy_role_order);
  const resized=structuredClone(base);resized.population.humans=8;applyRoleEdits(base,resized,{},new Set(['humans']),presets);assert.deepEqual(Object.keys(resized.population.human_roles),resized.legacy_role_order.human_roles);assert.equal(resized.population.human_roles.WARRIOR,2);
  const invalid=structuredClone(base);invalid.legacy_role_order.human_roles=['DOCTOR'];assert.throws(()=>applyRoleEdits(invalid,structuredClone(invalid),{'Human.SCOUT':'25'},new Set(),presets),/expected each population role exactly once/);assert.deepEqual(invalid.legacy_role_order.human_roles,['DOCTOR']);
  const rawLegacy=structuredClone(base);delete rawLegacy.legacy_role_order;const rawEdited=structuredClone(rawLegacy);applyRoleEdits(rawLegacy,rawEdited,{'Human.SCOUT':'25'},new Set(),presets);assert(!Object.hasOwn(rawEdited,'legacy_role_order'));assert.deepEqual(Object.keys(rawEdited.population.human_roles),['DOCTOR','WARRIOR','SCOUT','ENGINEER']);
 });
 report.passed=true;
})().catch(error=>{report.error=String(error.stack||error);process.exitCode=1;}).finally(()=>{const file=process.argv[2];if(file){fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,JSON.stringify(report,null,2)+'\n');}console.log(JSON.stringify(report,null,2));});
