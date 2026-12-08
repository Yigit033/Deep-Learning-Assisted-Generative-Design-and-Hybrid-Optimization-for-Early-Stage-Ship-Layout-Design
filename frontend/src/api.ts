import type {Project,Polygon,Summary,Job} from "./types";
let token="";
async function call<T>(path:string,body?:unknown):Promise<T>{
  const options:RequestInit=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Studio-Token":token},body:JSON.stringify(body)};
  const r=await fetch("/api/v1/"+path,options);
  const v=await r.json();
  if(!r.ok)throw Error(v.error?.message||"Service request failed");
  return v as T;
}
export async function session(){const s=await call<{token:string;network_ai_available:boolean}>("session");token=s.token;return s}
export const template=(id:string)=>call<Project>("templates/"+id);
export const union=(segments:Polygon[])=>call<Polygon>("geometry/corridor-union",{segments});
export const request=(project:Project,seconds:number,seed:number,strategy:string,use_ai:boolean)=>({project,seconds,seed,strategy,use_ai,preferences:{version:"engineering-intelligence-v1",weights:{relationship_access:.5,worst_path_ratio:.25,compactness:0,contiguous_reserve:.25,room_occupancy:0},shortlist_size:4,min_footprint_distance:.15}});
export const validate=(r:ReturnType<typeof request>)=>call<Summary>("validate",r);
export const submit=(r:ReturnType<typeof request>)=>call<Job>("jobs",r);
export const jobs=()=>call<{jobs:Job[]}>("jobs");
export const cancel=(id:string)=>call<Job>("jobs/"+id+"/cancel",{});
