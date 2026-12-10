import type {Alternative,Room} from "./resultModel";
import {criteria} from "./preferences";
import type {Criterion} from "./preferences";
export type Weights=Record<Criterion,number>;
export function rankPublished(alternatives:Alternative[],weights:Weights){
 const sum=criteria.reduce((s,[k])=>s+weights[k],0);
 if(!Number.isFinite(sum)||sum<=0||criteria.some(([k])=>!Number.isFinite(weights[k])||weights[k]<0||weights[k]>1))return [];
 return alternatives.flatMap(a=>{
  const losses=a.assessment?.losses;
  if(!losses||criteria.some(([k])=>!Number.isFinite(losses[k])||losses[k]<0||losses[k]>1))return [];
  const contributions=Object.fromEntries(criteria.map(([k])=>[k,weights[k]/sum*losses[k]])) as Weights;
  return [{alternative:a,score:criteria.reduce((s,[k])=>s+contributions[k],0),contributions}];
 }).sort((a,b)=>a.score-b.score||a.alternative.id.localeCompare(b.alternative.id));
}
/** Mean 1 − IoU of each room's grid rectangle (for rooms that follow the deck, the rectangle before clipping), and the share of moved access cells. */
export function footprintDifference(a:Room[],b:Room[]){
 const by=new Map(b.map(r=>[r.id,r]));
 if(!a.length||a.length!==b.length||by.size!==b.length||new Set(a.map(r=>r.id)).size!==a.length||a.some(r=>!by.has(r.id)))throw Error("Different room programs.");
 let iou=0,changed=0;
 for(const r of a){const q=by.get(r.id)!;const inter=Math.max(0,Math.min(r.x+r.w,q.x+q.w)-Math.max(r.x,q.x))*Math.max(0,Math.min(r.y+r.h,q.y+q.h)-Math.max(r.y,q.y));
 iou+=inter/(r.w*r.h+q.w*q.h-inter);if(Math.hypot(r.access[0]-q.access[0],r.access[1]-q.access[1])>1e-8)changed++}
 return {footprint:Math.max(0,Math.min(1,1-iou/a.length)),access:changed/a.length};
}
export function physicalPoint(a:Alternative,d:number){return {x:a.objectives[0]*d,y:a.gap}}
