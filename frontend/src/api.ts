import type {Project,Polygon,Summary,Job} from "./types";
import {DEFAULT} from "./preferences";
import type {Preferences} from "./preferences";
let token="";
async function call<T>(path:string,body?:unknown):Promise<T>{
  const options:RequestInit=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Studio-Token":token},body:JSON.stringify(body)};
  const r=await fetch("/api/v1/"+path,{...options,signal:AbortSignal.timeout(45000)});
  const v=await r.json();
  if(!r.ok)throw Error(v.error?.message||"Service request failed");
  return v as T;
}
export async function session(){const s=await call<{token:string;network_ai_available:boolean}>("session");token=s.token;return s}
export const template=(id:string)=>call<Project>("templates/"+id);
export const union=(segments:Polygon[])=>call<Polygon>("geometry/corridor-union",{segments});
export const request=(project:Project,seconds:number,seed:number,strategy:string,use_ai:boolean,preferences:Preferences=DEFAULT)=>({project,seconds,seed,strategy,use_ai,preferences});
export const validate=(r:ReturnType<typeof request>)=>call<Summary>("validate",r);
export const submit=(r:ReturnType<typeof request>)=>call<Job>("jobs",r);
export const jobs=()=>call<{jobs:Job[]}>("jobs");
export const cancel=(id:string)=>call<Job>("jobs/"+id+"/cancel",{});

export async function inspectCad<T>(file:File):Promise<T>{const r=await fetch("/api/v1/cad/inspect",{method:"POST",headers:{"Content-Type":"application/octet-stream","X-Studio-Token":token},body:file,signal:AbortSignal.timeout(90000)});const v=await r.json();if(!r.ok)throw Error(v.error?.message||"CAD inspection failed");return v as T}

export const cadCapabilities=()=>call<{dwg_configured:boolean;max_bytes:number;review_only:boolean}>("cad/capabilities");
export async function reviewGap<T>(file:File,format:"dwg"|"dxf"|"png"|"jpeg"|"tiff"):Promise<T>{
  const r=await fetch("/api/v1/cad/gap-review",{method:"POST",headers:{"Content-Type":"application/octet-stream","X-Studio-Token":token,"X-Studio-CAD-Format":format},body:file,signal:AbortSignal.timeout(240000)});
  const v=await r.json();if(!r.ok)throw Error(v.error?.message||"GAP inspection failed");return v as T;
}

export const checkGapRules=<T>(body:unknown)=>call<T>("cad/conditional-rules",body);

export const partitionDraft=<T>(body:unknown)=>call<T>("cad/partition-draft",body);

export const multiPartitionDraft=<T>(body:unknown)=>call<T>("cad/multi-partition-draft",body);

// Deck takeoff against the server's current review (see ship_layout/takeoff.py).
export const takeoffPropose=<T>(body:unknown)=>call<T>("cad/takeoff/propose",body);

export const takeoffProject=<T>(body:unknown)=>call<T>("cad/takeoff/project",body);

// Scans only: a dragged room rectangle moved onto the nearest wall faces.
export const takeoffSnap=<T>(body:unknown)=>call<T>("cad/takeoff/snap",body);
