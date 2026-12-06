export type Opportunity = {id:number;company:string;title:string;description:string;url:string|null;score:number;eligibility:string;status:string;saved:boolean;ignored:boolean;notes:string;resume_version:string;posted_at:string;created_at:string;applied_at:string|null;viewed_at:string|null;details:{skills:string[];batches:number[];education?:string;experience?:string;location?:string;work_mode?:string;stipend?:string;duration?:string;deadline?:string;deadline_text?:string;email?:string;contact?:string;employment_type:string;warnings:string[]};explanation:{category:string;matching_skills:string[];missing_skills:string[];reasons:string[];concerns:string[];breakdown:Record<string,number>};sources?:{id:number;channel_name:string;message_url:string|null;original:string}[];history?:Activity[]};
export type Activity={id:number;title:string;old_status:string|null;new_status:string|null;created_at:string};
export type CalendarEvent={id:number;title:string;kind:string;starts_at:string;notes:string;opportunity_id:number|null};
export type Profile={name:string;degree:string;specialization:string;year:string;batch:number;cgpa:number;country:string;graduation_date:string;experience:string;dsa:string;skills:string[];roles:string[];locations:string[];allow_unpaid:boolean};
export type Settings={sync_minutes:number;import_days:number;alert_threshold:number;quiet_start:number;quiet_end:number;notifications:boolean;desktop_notifications:boolean;company_blacklist:string[];keyword_blacklist:string[];role_blacklist:string[];onboarded:boolean;weights:Record<string,number>};
export type Channel={id:number;name:string;username:string|null;enabled:boolean;processed:number;opportunities:number;eligible:number;duplicate_percent:number;relevance_percent:number;last_sync:string|null};
export type Notice={id:number;key:string;title:string;body:string;read:boolean;created_at:string};
export type Bootstrap={profile:Profile;settings:Settings;profiles:Profile[];presets:{name:string;filters:Record<string,string>}[];statuses:string[];telegram:{configured:boolean;connected:boolean;syncing:boolean;error:string|null;retry_after:string|null}};
export type Dashboard={stats:Record<string,number>;trend:{date:string;opportunities:number;applications:number}[];top:Opportunity[];activity:Activity[];feed:Opportunity[];events:CalendarEvent[];roles:{name:string;value:number}[];stipends:{name:string;value:number}[];conversion:Record<string,{count:number;rate:number}>;denominator:number;pending:number;average_response_days:number|null;duplicates:number;processed:number;active_channels:number;last_sync:string|null};
export async function api<T=any>(path:string,method='GET',body?:unknown):Promise<T>{
 const response=await fetch('/api'+path,{method,headers:body instanceof FormData?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:body instanceof FormData?body:JSON.stringify(body)});
 if(!response.ok){let detail;try{detail=(await response.json()).detail}catch{}throw new Error(typeof detail==='string'?detail:'Request failed ('+response.status+'). Please try again.')}
 return response.json();
}
const IST='Asia/Kolkata';
const asUtc=(v:string)=>/[zZ]|[+-]\d{2}:?\d{2}$/.test(v)?v:v+'Z';
export const date=(v:string|null|undefined)=>v?new Date(asUtc(v)).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:IST}):'Not yet';
export const time=(v:string|null|undefined)=>v?new Date(asUtc(v)).toLocaleString('en-IN',{day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true,timeZone:IST}):'Not yet';
export const istDateKey=(v:Date|string)=>new Date(typeof v==='string'?asUtc(v):v).toLocaleDateString('en-CA',{timeZone:IST});
export const istMonth=(v:Date)=>v.toLocaleDateString('en-IN',{month:'long',year:'numeric',timeZone:IST});
export const ns=(v:unknown)=>v===null||v===undefined||v===''?'Not specified':String(v);
export function external(v:string|null|undefined){try{const u=new URL(v||'');return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password?u.href:undefined}catch{return undefined}}
export function download(path:string,name:string){fetch('/api/export/'+path).then(r=>r.blob()).then(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)})}

