import {RequestTransport,RecordData} from './contracts';

export type InitializationPhase = 'unchecked'|'checking'|'preparing'|'ready'|'failed'|'cancelled';
export interface PreparedInitializationResult {
  resolved:RecordData; artifact_id:string; initialization_status:'ready';
  diagnostics:RecordData; view?:any;
}
export interface PreparationRequest {version:number; signal:AbortSignal}

/** Owns discardable preparation requests and configuration-bound ready results. */
export class InitializationSession {
  phase:InitializationPhase='unchecked';
  message='';
  diagnostics?:RecordData;
  private generation=0;
  private controller?:AbortController;
  private prepared=new Map<string,PreparedInitializationResult>();
  constructor(private readonly api:RequestTransport,private readonly changed:()=>void){}
  private key(value:any):string {
    if(Array.isArray(value))return `[${value.map(item=>this.key(item)).join(',')}]`;
    if(value&&typeof value==='object')return `{${Object.keys(value).sort().map(key=>`${JSON.stringify(key)}:${this.key(value[key])}`).join(',')}}`;
    return JSON.stringify(value);
  }
  begin():PreparationRequest {
    this.controller?.abort();this.controller=new AbortController();this.generation++;
    this.update('checking','Checking configuration…');
    return {version:this.generation,signal:this.controller.signal};
  }
  current(request:PreparationRequest){return request.version===this.generation&&!request.signal.aborted;}
  assertCurrent(request:PreparationRequest){if(!this.current(request))throw new DOMException('Preparation cancelled','AbortError');}
  update(phase:InitializationPhase,message:string,diagnostics?:RecordData){this.phase=phase;this.message=message;this.diagnostics=diagnostics;this.changed();}
  invalidate(){this.controller?.abort();this.controller=undefined;this.generation++;this.prepared.clear();this.update('unchecked','');}
  cancel(){this.controller?.abort();this.controller=undefined;this.generation++;this.prepared.clear();this.update('cancelled','Preparation cancelled. Your draft is unchanged.');}
  async check(config:RecordData,request:PreparationRequest):Promise<RecordData>{
    const result=await this.api('/config/validate',config,request.signal);this.assertCurrent(request);return result.resolved;
  }
  async prepare(config:RecordData,includeView:boolean,request:PreparationRequest):Promise<PreparedInitializationResult>{
    this.assertCurrent(request);
    const key=this.key(config),previous=this.prepared.get(key);
    this.update('preparing',`Preparing placement for seed ${config.seed}…`);
    let result:PreparedInitializationResult;
    try{result=await this.api('/config/prepare',{config,include_view:includeView,...(previous?{artifact_id:previous.artifact_id}:{})},request.signal);}
    catch(error:any){
      this.assertCurrent(request);
      if(!previous||!['PREPARATION_UNAVAILABLE','PREPARATION_EXPIRED','PREPARATION_STALE'].includes(error.code))throw error;
      this.prepared.delete(key);this.update('preparing',`Prepared placement is no longer current. Preparing seed ${config.seed} again…`);
      result=await this.api('/config/prepare',{config,include_view:includeView},request.signal);
    }
    this.assertCurrent(request);
    if(result.initialization_status!=='ready'||typeof result.artifact_id!=='string'||!result.artifact_id||!result.resolved)
      throw Error('The preparation response did not contain a verified initial state.');
    if(!result.view&&previous?.view&&result.artifact_id===previous.artifact_id)result={...result,view:previous.view};
    this.prepared.set(key,result);this.update('ready',`Ready to launch with seed ${result.resolved.seed}.`,result.diagnostics);
    return result;
  }
  forget(){this.prepared.clear();}
  async pin(items:PreparedInitializationResult[],request:PreparationRequest):Promise<string>{
    this.assertCurrent(request);
    const result=await this.api('/config/preparations/pin',{artifact_ids:[...new Set(items.map(item=>item.artifact_id))]});
    if(!this.current(request)){
      if(result.pin_id)await this.release(result.pin_id);
      this.assertCurrent(request);
    }
    if(typeof result.pin_id!=='string'||!result.pin_id)throw Error('Prepared placements could not be reserved for launch.');
    return result.pin_id;
  }
  async release(pinId:string){await this.api('/config/preparations/release',{pin_id:pinId});}
}
