import {ObservableController} from './ObservableController';
import {RecordData,RequestTransport} from './contracts';
import {RunCatalog} from './RunCatalog';
import {isInactiveRun} from '../runLifecycle';
export interface ExecutionContext {identity():string;run():RecordData|undefined;starting(identity:string):boolean;live():boolean;loadView():Promise<unknown>;requested(operation:string):void;applied(operation:string,result:RecordData):void;error(message:string):void}
interface ExecutionRequest {identity:string;operation:string;body:RecordData;requestedAt:number}
/** Serializes unresolved commands, independently of the readers refreshed afterward. */
export class ExecutionSession extends ObservableController {
 readonly generations={current:{} as Record<string,number>};pending=false;terminationRequest='';result?:RecordData;
 uncertain?:ExecutionRequest;reconciling=false;
 constructor(public context:ExecutionContext,private readonly catalog:RunCatalog,private readonly transport:RequestTransport,private readonly identity:()=>string=()=>crypto.randomUUID()){super();}
 setResult=(result:RecordData)=>{this.result=result;this.changed();};
 execute=async(operation:string,extra:RecordData={})=>{
  const identity=this.context.identity();if(!identity||this.pending||this.context.starting(identity))return;
  const request={identity,operation,requestedAt:Date.now(),body:{operation,generation:this.generations.current[identity]??this.context.run()?.generation,...extra,command_id:this.identity()}};
  this.pending=true;this.terminationRequest=operation==='terminate'?identity:'';this.changed();this.context.error('');this.context.requested(operation);
  await this.perform(request);
 };
 /** Reposting the immutable identity reconciles a lost acknowledgement idempotently. */
 retry=async()=>{if(this.uncertain&&!this.reconciling)await this.perform(this.uncertain);};
 private perform=async(request:ExecutionRequest)=>{
  const {identity,operation,body,requestedAt}=request;this.reconciling=true;this.uncertain=undefined;this.changed();
  let result:RecordData|undefined,receiptResolved=false;
  try{
   result=await this.transport(`/runs/${identity}/commands`,body);
   while(result?.status==='pending'){await new Promise(resolve=>setTimeout(resolve,150));result=await this.transport(`/commands/${encodeURIComponent(body.command_id)}`);}
   if(!result||!['applied','rejected'].includes(result.status))throw Error('The command response did not contain a final receipt.');
   receiptResolved=true;
   if(result.status==='applied')this.generations.current[identity]=result.generation;
   if(identity===this.context.identity())this.setResult(result);
   if(result.status==='rejected'){
    if(identity===this.context.identity())this.context.error(result.error||'Command rejected');
   }else{
    this.catalog.setRows(rows=>rows.map(row=>row.id===identity?RunCatalog.newest(row,{...row,generation:result!.generation,status:result!.run_status,status_read_started_at:requestedAt,resource_status:operation==='terminate'?{...row.resource_status,phase:'stopping',cleanup_complete:false}:row.resource_status,frontier:{...row.frontier,time:result!.time,revision:result!.revision,generation:result!.generation,status:result!.run_status,pacing:result!.pacing??row.frontier?.pacing}}):row));
    if(identity===this.context.identity()){this.context.error('');this.context.applied(operation,result);}
   }
  }catch(error:any){
   // A transport failure does not prove the mutation failed. Keep its identity
   // and serialization lock until the original receipt can be reconciled.
   if(!receiptResolved)this.uncertain=request;
   if(identity===this.context.identity())this.context.error(receiptResolved?`Command acknowledged; display update failed: ${error.message}`:`${error.message} The command outcome is unknown; check the original command before sending another.`);
  }finally{
   this.reconciling=false;
   if(!this.uncertain){this.pending=false;this.terminationRequest='';}
   this.changed();
  }
  // Display and summary reads cannot extend the mutation lock or reinterpret
  // an applied receipt. Their owners report loading/failure separately.
  if(result?.status==='applied'&&identity===this.context.identity()&&this.context.live()&&!isInactiveRun({status:result.run_status})){
   void Promise.resolve().then(()=>{if(identity===this.context.identity()&&this.context.live())return this.context.loadView();}).catch(()=>{});
  }
  void this.catalog.refresh();
 };
}
