import {ExactTime} from './contracts';

/** Owns playback demand: one useful read and at most one coalesced target. */
export class ReplaySession {
 private generation=0;
 private active=false;
 private desired='0';
 private frontier='0';
 private queued?:string;
 private inFlight?:{generation:number;time:string};
 constructor(private readonly read:(time:string)=>Promise<unknown>,private readonly displayed:()=>string,private readonly desiredChanged:(time:string)=>void,private readonly reachedEnd:()=>void){}
 start=()=>{this.active=true;this.desired=this.inFlight?.time??this.displayed();};
 pause=()=>{this.active=false;this.queued=undefined;};
 /** The view owner aborts its HTTP request on explicit seeks/context changes. */
 invalidate=()=>{this.pause();this.generation++;this.inFlight=undefined;};
 dispose=this.invalidate;
 get pending(){return Boolean(this.inFlight);}
 get target(){return this.desired;}
 tick=(frontier:string,speed:number)=>{
  if(!this.active)return;
  this.frontier=frontier;this.finishAt(frontier);if(!this.active)return;
  const now=new ExactTime(this.desired),step=new ExactTime(String(speed/2)),limit=new ExactTime(frontier);
  const numerator=now.numerator*step.denominator+step.numerator*now.denominator,denominator=now.denominator*step.denominator;
  let a=numerator,b=denominator;while(b){const remainder=a%b;a=b;b=remainder;}
  const next=numerator*limit.denominator>=limit.numerator*denominator?frontier:(denominator/a===1n?String(numerator/a):`${numerator/a}/${denominator/a}`);
  this.desired=next;this.desiredChanged(next);this.queued=next;
  this.pump();
 };
 private pump=()=>{
  if(!this.active||this.inFlight||this.queued===undefined)return;
  const time=this.queued;this.queued=undefined;
  const token={generation:this.generation,time};this.inFlight=token;
  void Promise.resolve().then(()=>{if(this.inFlight===token&&token.generation===this.generation)return this.read(time);}).catch(()=>{}).finally(()=>{
   if(this.inFlight!==token||token.generation!==this.generation)return;
   this.inFlight=undefined;
   if(!this.active)return;
   this.finishAt(this.frontier);if(!this.active)return;
   // A response may represent an older target, but it remains a useful dated
   // frame. Send only the latest demand next; never cancel this read on a tick.
   if(this.queued!==undefined&&new ExactTime(this.queued).equals(new ExactTime(time)))this.queued=undefined;
   this.pump();
  });
 };
 finishAt=(frontier:string)=>{
  if(this.active&&!this.inFlight&&new ExactTime(this.displayed()).compare(new ExactTime(frontier))>=0){this.pause();this.reachedEnd();}
 };
}
