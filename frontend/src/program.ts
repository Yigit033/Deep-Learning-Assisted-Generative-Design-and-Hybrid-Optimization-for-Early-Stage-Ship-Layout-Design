import type {Project,Point} from "./types";
import {isNetwork,followsDeck} from "./types";
export type Room=Project["design"]["rooms"][number];
export type Rule=Project["requirements"]["rooms"][string];
export type Adjacency="none"|"required"|"forbidden";
export type Pair=[string,string];
export type RoomDraft={id:string;area:string;maxArea:string;fill:string;shapes:string;zone:string;side:string;contact:string;path:string};
export const capacity=(p:Project)=>isNetwork(p)?32:20;
// Defaults when rooms start following the deck: up to 30% above the program
// area, and at least 70% of a room's rectangle on free deck.
export const AREA_SLACK=.3,MIN_FILL=.7;
const round4=(v:number)=>Math.round(v*1e4)/1e4;
/** Switch a network project between whole rectangular rooms (v2) and rooms that follow the deck (v3). */
export function setRoomShape(p:Project,follow:boolean):Project{
  if(!isNetwork(p))throw Error("Rooms that follow the deck need a corridor-network project.");
  if(follow===followsDeck(p))return p;
  const q=structuredClone(p);
  if(follow){
    q.version="concept-project-v3";q.requirements.rule_version="metric-engineering-v2";
    for(const r of q.design.rooms){
      // At least the largest allowed rectangle, so no room loses a shape it had.
      const biggest=Math.max(...r.shapes_m.map(([w,h])=>w*h));
      r.max_area_m2=round4(Math.max(r.min_area_m2*(1+AREA_SLACK),biggest));
      q.requirements.rooms[r.id].min_fill=MIN_FILL;
    }
  }else{
    q.version="concept-project-v2";q.requirements.rule_version="metric-engineering-v1";
    for(const r of q.design.rooms){delete r.max_area_m2;delete q.requirements.rooms[r.id].min_fill}
  }
  return q;
}
const safeId=(s:string)=>s.length>0&&s.length<=100&&!/[\x00-\x1f\x7f]/.test(s)&&!["__proto__","constructor","prototype"].includes(s);
function positive(s:string,name:string){const v=Number(s);if(!s.trim()||!Number.isFinite(v)||v<=0)throw Error(name+" must be positive and finite.");return v}
export function roomDraft(p:Project,id:string|null):RoomDraft{
  const r=p.design.rooms.find(v=>v.id===id),d=p.design.delta_m;
  if(!r){let n=1;while(p.design.rooms.some(v=>v.id==="Room-"+n))n++;return {id:"Room-"+n,area:String(30*d*d),maxArea:String(30*d*d),fill:String(MIN_FILL),shapes:(5*d)+", "+(6*d),zone:"",side:String(5*d),contact:String(2*d),path:"30"}}
  const rule=p.requirements.rooms[r.id];if(!rule)throw Error("Missing room requirements.");
  return {id:r.id,area:String(r.min_area_m2),maxArea:String(r.max_area_m2??""),fill:String(rule.min_fill??""),shapes:r.shapes_m.map(s=>s.join(", ")).join("\n"),zone:rule.zone??"",side:String(rule.min_side_m),contact:String(rule.min_contact_m),path:String(rule.max_corridor_path_m)};
}
export function parseRoom(p:Project,oldId:string|null,draft:RoomDraft):{room:Room;rule:Rule}{
  const id=draft.id.trim(),d=p.design.delta_m;
  if(!safeId(id))throw Error("Use a nonempty room ID (max 100 characters, no control characters or reserved keys).");
  if(p.design.rooms.some(r=>r.id===id&&r.id!==oldId))throw Error("Room ID already exists.");
  if(oldId===null&&p.design.rooms.length>=capacity(p))throw Error("Room capacity reached for this project.");
  if(oldId!==null&&!p.design.rooms.some(r=>r.id===oldId))throw Error("Room no longer exists.");
  const area=positive(draft.area,"Minimum area"),side=positive(draft.side,"Minimum side"),contact=positive(draft.contact,"Wall contact"),path=positive(draft.path,"Maximum path");
  if(draft.zone&&!Object.hasOwn(p.requirements.zones,draft.zone))throw Error("Unknown functional zone.");
  const lines=draft.shapes.trim().split(/\r?\n/);
  if(lines.length<1||lines.length>16)throw Error("Enter 1–16 allowed width, height pairs.");
  const shapes:Point[]=lines.map(line=>{
    const parts=line.split(",");if(parts.length!==2)throw Error("Each shape must contain width, height.");
    const w=positive(parts[0],"Width"),h=positive(parts[1],"Height");
    const a=Math.round(w/d),b=Math.round(h/d);
    if(a<1||b<1||Math.abs(a*d-w)>1e-9||Math.abs(b*d-h)>1e-9)throw Error("Shapes must align exactly to the project grid ("+d+" m).");
    if(a*b<Math.max(1,Math.ceil(area/(d*d))))throw Error("An allowed shape is below the minimum room area.");
    return [w,h];
  });
  if(new Set(shapes.map(v=>v.join(","))).size!==shapes.length)throw Error("Duplicate allowed shape.");
  if(!shapes.some(([w,h])=>Math.min(w,h)+1e-8>=side&&Math.max(w,h)+1e-8>=contact))throw Error("No allowed shape meets the minimum side and wall-contact bounds.");
  if(!followsDeck(p))return {room:{id,min_area_m2:area,shapes_m:shapes},rule:{zone:draft.zone||null,min_side_m:side,min_contact_m:contact,max_corridor_path_m:path}};
  const top=positive(draft.maxArea,"Maximum area"),fill=Number(draft.fill);
  if(top<area)throw Error("Maximum area must be at least the minimum area.");
  if(!draft.fill.trim()||!Number.isFinite(fill)||fill<.3||fill>1)throw Error("Minimum fill must be between 0.3 and 1.");
  return {room:{id,min_area_m2:area,max_area_m2:top,shapes_m:shapes},rule:{zone:draft.zone||null,min_side_m:side,min_contact_m:contact,max_corridor_path_m:path,min_fill:fill}};
}
export function saveRoom(p:Project,oldId:string|null,draft:RoomDraft):Project{
  const {room,rule}=parseRoom(p,oldId,draft),q=structuredClone(p),id=room.id;
  if(oldId===null)q.design.rooms.push(room);
  else{
    q.design.rooms=q.design.rooms.map(r=>r.id===oldId?room:r);
    delete q.requirements.rooms[oldId];
    const rename=(s:string)=>s===oldId?id:s;
    q.design.relations=q.design.relations.map(([a,b,w])=>[rename(a),rename(b),w]);
    q.design.required=q.design.required.map(([a,b])=>[rename(a),rename(b)]);
    q.design.forbidden=q.design.forbidden.map(([a,b])=>[rename(a),rename(b)]);
  }
  q.requirements.rooms[id]=rule;return q;
}
export function incident(p:Project,id:string){return {weighted:p.design.relations.filter(r=>r[0]===id||r[1]===id).length,required:p.design.required.filter(r=>r.includes(id)).length,forbidden:p.design.forbidden.filter(r=>r.includes(id)).length}}
export function deleteRoom(p:Project,id:string):Project{
  if(p.design.rooms.length<=1)throw Error("A project needs at least one room.");
  if(!p.design.rooms.some(r=>r.id===id))throw Error("Unknown room.");
  const q=structuredClone(p);
  q.design.rooms=q.design.rooms.filter(r=>r.id!==id);delete q.requirements.rooms[id];
  q.design.relations=q.design.relations.filter(([a,b])=>a!==id&&b!==id);
  q.design.required=q.design.required.filter(r=>!r.includes(id));q.design.forbidden=q.design.forbidden.filter(r=>!r.includes(id));return q;
}
const matches=(a:string,b:string,p:Pair)=>a===p[0]&&b===p[1]||a===p[1]&&b===p[0];
export function pairValue(p:Project,pair:Pair){
  const weight=p.design.relations.find(([a,b])=>matches(a,b,pair))?.[2]??0;
  const required=p.design.required.some(([a,b])=>matches(a,b,pair)),forbidden=p.design.forbidden.some(([a,b])=>matches(a,b,pair));
  return {weight,adjacency:(required?"required":forbidden?"forbidden":"none") as Adjacency,conflict:required&&forbidden};
}
export function savePair(p:Project,pair:Pair,weight:string,adjacency:Adjacency):Project{
  const [a,b]=pair;
  if(a===b||![a,b].every(id=>p.design.rooms.some(r=>r.id===id)))throw Error("Choose two different existing rooms.");
  const w=Number(weight);
  if(!weight.trim()||!Number.isSafeInteger(w)||w<0)throw Error("Relationship weight must be a nonnegative integer.");
  if(!["none","required","forbidden"].includes(adjacency))throw Error("Invalid adjacency.");
  const q=structuredClone(p),[x,y]=[a,b].sort();
  q.design.relations=q.design.relations.filter(([a,b])=>!matches(a,b,pair));
  q.design.required=q.design.required.filter(([a,b])=>!matches(a,b,pair));q.design.forbidden=q.design.forbidden.filter(([a,b])=>!matches(a,b,pair));
  if(w>0)q.design.relations.push([x,y,w]);
  if(adjacency==="required")q.design.required.push([x,y]);
  if(adjacency==="forbidden")q.design.forbidden.push([x,y]);
  return q;
}
export function programStats(p:Project){
  return {rooms:p.design.rooms.length,minArea:p.design.rooms.reduce((s,r)=>s+r.min_area_m2,0),
    weighted:p.design.relations.filter(r=>r[2]>0).length,required:p.design.required.length,forbidden:p.design.forbidden.length};
}
