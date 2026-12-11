import type {Point,Polygon,Project,Ref} from "./types";
import {isNetwork,followsDeck,capacity} from "./types";
export function rect(x:number,y:number,w:number,h:number):Polygon{
  if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0)throw Error("Rectangle dimensions must be positive finite metres.");
  return {shell:[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]],holes:[]};
}
export function bounds(points:Point[]):[number,number,number,number]{
  if(points.length<1||points.some(p=>p.length!==2||!p.every(Number.isFinite)))throw Error("Invalid polygon coordinates.");
  return [Math.min(...points.map(p=>p[0])),Math.min(...points.map(p=>p[1])),Math.max(...points.map(p=>p[0])),Math.max(...points.map(p=>p[1]))];
}
export function path(p:Polygon){return [p.shell,...p.holes].map(r=>r.map(([x,y],i)=>(i?"L":"M")+x+" "+(-y)).join(" ")+" Z").join(" ")}
export function polygonAt(p:Project,r:Ref):Polygon|undefined{
  switch(r.kind){case "boundary":return p.design.boundary;case "corridor":return p.design.circulation;case "segment":return p.corridor_segments?.[r.index!];case "fixed":return p.design.exclusions[r.index!];case "zone":return p.requirements.zones[r.name!];default:return undefined}
}
export function setPolygon(p:Project,r:Ref,g:Polygon){
  switch(r.kind){case "boundary":p.design.boundary=g;break;case "corridor":p.design.circulation=g;break;case "segment":p.corridor_segments![r.index!]=g;break;case "fixed":p.design.exclusions[r.index!]=g;break;case "zone":p.requirements.zones[r.name!]=g;break;default:throw Error("Not a polygon")}
}
export function closed(points:Point[]):Point[]{
  if(points.length<3||points.some(p=>!p.every(Number.isFinite)))throw Error("At least three finite vertices are required.");
  return [...points.map(p=>[...p] as Point),[...points[0]] as Point];
}
export function checkProject(v:unknown):Project{
  // Rendering guard only. Backend is the authoritative engineering validator.
  if(!v||typeof v!=="object")throw Error("Expected project JSON object.");
  const p=v as Project,d=p.design,r=p.requirements;
  if(!["concept-project-v1","concept-project-v2","concept-project-v3"].includes(p.version)||!d||!r||d.units!=="m"||d.source_kind!=="declared_concept_design"||!Number.isFinite(d.delta_m)||d.delta_m<=0||!Array.isArray(d.rooms)||!r.zones||!r.rooms||!Array.isArray(d.exclusions)||!Array.isArray(d.access_points_m))throw Error("Unsupported metric concept project.");
  if(d.rooms.length<1||d.rooms.length>capacity(p)||!Array.isArray(d.relations)||!Array.isArray(d.required)||!Array.isArray(d.forbidden))throw Error("Invalid room program.");
  const ids=new Set<string>();
  for(const room of d.rooms){
    if(typeof room.id!=="string"||!room.id.trim()||ids.has(room.id)||!Object.hasOwn(r.rooms,room.id)||!Number.isFinite(room.min_area_m2)||!Array.isArray(room.shapes_m)||!room.shapes_m.length||room.shapes_m.some(v=>!Array.isArray(v)||v.length!==2||!v.every(Number.isFinite)))throw Error("Invalid compartment data.");
    const rule=r.rooms[room.id];if(!rule||!(rule.zone===null||typeof rule.zone==="string")||![rule.min_side_m,rule.min_contact_m,rule.max_corridor_path_m].every(Number.isFinite))throw Error("Invalid compartment requirements.");
    if(followsDeck(p)&&(!Number.isFinite(room.max_area_m2)||!Number.isFinite(rule.min_fill)))throw Error("Rooms that follow the deck need a maximum area and a minimum fill.");
    ids.add(room.id);
  }
  if(Object.keys(r.rooms).length!==ids.size)throw Error("Room requirements do not match the program.");
  for(const edges of [d.relations,d.required,d.forbidden])for(const edge of edges)if(!Array.isArray(edge)||!ids.has(edge[0] as string)||!ids.has(edge[1] as string)||edge[0]===edge[1])throw Error("Invalid relationship endpoints.");
  for(const e of d.relations)if(e.length!==3||!Number.isSafeInteger(e[2])||e[2]<0)throw Error("Invalid relationship weight.");
  const polygons=[d.boundary,d.circulation,...d.exclusions,...Object.values(r.zones),...(p.corridor_segments||[])];
  for(const g of polygons){if(!g||!Array.isArray(g.shell)||!Array.isArray(g.holes)||g.shell.length<4)throw Error("Invalid polygon.");for(const ring of [g.shell,...g.holes])bounds(ring)}
  if(isNetwork(p)&&(!Array.isArray(p.corridor_segments)||!p.corridor_segments.length))throw Error("Network segments required.");
  if(d.access_points_m.length)bounds(d.access_points_m);
  return p;
}
export function label(r:Ref){return r.kind==="boundary"?"Deck boundary":r.kind==="corridor"?"Circulation":r.kind==="zone"?"Zone · "+r.name:r.kind==="fixed"?"Fixed obstacle "+(r.index!+1):r.kind==="segment"?"Corridor segment "+(r.index!+1):"Access point "+(r.index!+1)}
export const refKey=(r:Ref)=>r.kind+":"+String(r.index??r.name??"");

/** Area-weighted centroid of a closed ring (shoelace). */
export function centroid(ring:Point[]):Point{
  let a=0,x=0,y=0;
  for(let i=0;i+1<ring.length;i++){const [x0,y0]=ring[i],[x1,y1]=ring[i+1],c=x0*y1-x1*y0;a+=c;x+=(x0+x1)*c;y+=(y0+y1)*c}
  return a?[x/(3*a),y/(3*a)]:ring[0];
}
/**
 * A point inside a closed ring to anchor its label: the centroid when it lies
 * inside, otherwise the middle of the widest span on the centroid's level.
 */
export function labelPoint(ring:Point[]):Point{
  const [cx,cy]=centroid(ring),xs:number[]=[];
  for(let i=0;i+1<ring.length;i++){const [x0,y0]=ring[i],[x1,y1]=ring[i+1];if((y0>cy)!==(y1>cy))xs.push(x0+(cy-y0)*(x1-x0)/(y1-y0))}
  xs.sort((u,v)=>u-v);let best:[number,number]|null=null;
  for(let i=0;i+1<xs.length;i+=2){if(xs[i]<=cx&&cx<=xs[i+1])return [cx,cy];if(!best||xs[i+1]-xs[i]>best[1]-best[0])best=[xs[i],xs[i+1]]}
  return best?[(best[0]+best[1])/2,cy]:[cx,cy];
}
/** Shoelace area of a closed ring. */
export function ringArea(ring:Point[]){let a=0;for(let i=0;i+1<ring.length;i++)a+=ring[i][0]*ring[i+1][1]-ring[i+1][0]*ring[i][1];return Math.abs(a)/2}
