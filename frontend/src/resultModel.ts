import type {Project,Point} from "./types";
import {checkProject} from "./geometry";
import {followsDeck} from "./types";
import type {Criterion} from "./preferences";
export type Placement={room_id:string;x:number;y:number;w:number;h:number;access:Point};
/** A room is its grid rectangle; when it follows the deck, `outline` is the clipped metric shape and `fill` its share of the rectangle. */
export type Room={id:string;x:number;y:number;w:number;h:number;access:Point;zone:string|null;outline?:Point[];fill?:number};
type Outline={room_id:string;polygon_m?:Point[];fill?:number};
export type ExportFiles={dxf:string;svg:string;dxf_roundtrip_pass:boolean;units:string};
export type Assessment={losses:Record<Criterion,number>;zones:{zone:string;usable_m2:number;occupied_m2:number;unallocated_m2:number;occupancy:number|null}[];area:{usable_m2:number;room_m2:number;unallocated_m2:number;largest_free_component_m2:number;occupancy:number};access:{weighted_mean_relationship_path_m:number|null;max_room_endpoint_path_m:number;worst_path_ratio:number;relationships:{a:string;b:string;weight:number;corridor_path_m:number;weighted_path_m:number;adjacent:boolean}[]};rooms:(Outline&{path_margin_m:number;area_margin_m2:number;wall_contact_margin_m:number;min_side_margin_m:number;path_to_endpoint_m:number;path_limit_m:number})[]};
export type Alternative={id:string;rooms:Room[];pareto:boolean;shortlisted:boolean;preferred:boolean;method:string;objectives:number[];loss:number|null;assessment?:Assessment;exports:ExportFiles;access:number|null;gap:number;occupancy:number};
type Pareto={id:string;placements:Placement[];audit:{engineering_pass:boolean;rooms:(Outline&{x_m:number;y_m:number;w_m:number;h_m:number})[]};origin_method:string;objectives:number[];weighted_mean_access_m:number|null;bounding_box_gap_m2:number;available_area_occupancy:number;exports:ExportFiles};
type IntelRow={id:string;placements:Placement[];pareto_representative:boolean;origin_method:string;preference_loss:number;assessment:Assessment&{engineering_pass:boolean;objectives:number[]};exports?:ExportFiles};
export type Phase={method:string;status:string;elapsed_s?:number;allocated_s?:number;successful_ai_calls:number;late_incumbents:number;strict_archive_size?:number};
export type Report={project_sha256:string;search_budget_s:number;search_elapsed_s:number;compile_s:number;export_s:number;audit_s:number;first_feasible_s:number|null;status:string;learned_policy_admitted:boolean;mapping:{origin_m:Point};room_count:number;phases:Phase[];designs:Pareto[];design_intelligence?:{preferences:{weights:Record<string,number>};preferred_id:string|null;shortlist_ids:string[];alternatives:IntelRow[]}};
export type Result={project:Project;report:Report;alternatives:Alternative[]};
export function decodeResult(projectData:unknown,report:Report,expectedHash:string,files:string[]):Result{
 const project=checkProject(projectData),d=project.design.delta_m,origin=report.mapping.origin_m;
 if(report.project_sha256!==expectedHash||report.room_count!==project.design.rooms.length||!Array.isArray(origin)||origin.length!==2||!origin.every(Number.isFinite))throw Error("Result snapshot does not match job.");
 const ids=new Set(project.design.rooms.map(r=>r.id));
 const clipped=followsDeck(project);
 // Clipped outlines come from the server audit: accept them only for rooms that follow the deck,
 // as closed finite rings inside their grid rectangle, and draw them only where the deck cuts the room.
 function outlined(rr:Room[],rows:Outline[]):Room[]{
   const by=new Map(rows.map(r=>[r.room_id,r]));
   return rr.map(r=>{const o=by.get(r.id);if(!o?.polygon_m)return r;
     const ring=o.polygon_m,tol=1e-7;
     if(!clipped)throw Error("Clipped room in a rectangular project.");
     if(!Array.isArray(ring)||ring.length<4||!ring.every(q=>Array.isArray(q)&&q.length===2&&q.every(Number.isFinite))||ring[0][0]!==ring[ring.length-1][0]||ring[0][1]!==ring[ring.length-1][1])throw Error("Invalid clipped room outline.");
     if(ring.some(([x,y])=>x<r.x-tol||y<r.y-tol||x>r.x+r.w+tol||y>r.y+r.h+tol))throw Error("Clipped room outside its rectangle.");
     if(typeof o.fill!=="number"||!(o.fill>0&&o.fill<=1+1e-9))throw Error("Invalid room fill.");
     // The audit lists every room of a v3 project; one the deck does not cut is its whole rectangle.
     return o.fill<1-1e-9?{...r,outline:ring,fill:o.fill}:r});
 }
 function rooms(placements:Placement[]):Room[]{
   if(!Array.isArray(placements)||placements.length!==ids.size||new Set(placements.map(p=>p.room_id)).size!==ids.size)throw Error("Incomplete result room program.");
   return placements.map(p=>{
     if(!ids.has(p.room_id)||![p.x,p.y,p.w,p.h,...p.access].every(Number.isSafeInteger)||p.w<=0||p.h<=0||p.access.length!==2)throw Error("Invalid placement coordinates.");
     return {id:p.room_id,x:origin[0]+p.x*d,y:origin[1]+p.y*d,w:p.w*d,h:p.h*d,access:[origin[0]+(p.access[0]+.5)*d,origin[1]+(p.access[1]+.5)*d],zone:project.requirements.rooms[p.room_id].zone};
   });
 }
 function checkedExport(v:ExportFiles){if(!v||!v.dxf_roundtrip_pass||v.units!=="m"||!files.includes(v.dxf)||!files.includes(v.svg))throw Error("Missing verified metric CAD files.");return v}
 const intel=report.design_intelligence,lookup=new Map((intel?.alternatives??[]).map(r=>[r.id,r])),short=new Set(intel?.shortlist_ids??[]);
 const alternatives:Alternative[]=report.designs.map(p=>{
   if(!p.audit.engineering_pass)throw Error("Unverified design.");
   const rr=outlined(rooms(p.placements),p.audit.rooms);
   for(const r of rr){const a=p.audit.rooms.find(v=>v.room_id===r.id);if(!a||[a.x_m-r.x,a.y_m-r.y,a.w_m-r.w,a.h_m-r.h].some(v=>Math.abs(v)>1e-8))throw Error("Metric coordinate audit mismatch.")}
   const i=lookup.get(p.id);
   return {id:p.id,rooms:rr,pareto:true,shortlisted:short.has(p.id),preferred:intel?.preferred_id===p.id,method:p.origin_method,objectives:p.objectives,loss:i?.preference_loss??null,assessment:i?.assessment,exports:checkedExport(p.exports),access:p.weighted_mean_access_m,gap:p.bounding_box_gap_m2,occupancy:p.available_area_occupancy};
 });
 for(const r of intel?.alternatives??[]){if(!short.has(r.id)||alternatives.some(a=>a.id===r.id))continue;
   if(!r.assessment.engineering_pass||r.pareto_representative||!r.exports)throw Error("Invalid supplemental result.");
   alternatives.push({id:r.id,rooms:outlined(rooms(r.placements),r.assessment.rooms),pareto:false,shortlisted:true,preferred:intel?.preferred_id===r.id,method:r.origin_method,objectives:r.assessment.objectives,loss:r.preference_loss,assessment:r.assessment,exports:checkedExport(r.exports),access:r.assessment.access.weighted_mean_relationship_path_m,gap:r.assessment.objectives[1]*d*d,occupancy:r.assessment.area.occupancy});
 }
 if(new Set(alternatives.map(a=>a.id)).size!==alternatives.length)throw Error("Duplicate result ID.");
 alternatives.sort((a,b)=>Number(b.preferred)-Number(a.preferred)||Number(b.shortlisted)-Number(a.shortlisted)||(a.loss??Infinity)-(b.loss??Infinity)||a.id.localeCompare(b.id));
 return {project,report,alternatives};
}
export function roomColor(zone:string|null){const palette=["#73b9ab","#7aadd5","#b69ad6","#c9af7a","#90bb82","#cf967f","#8eabc4"];let hash=0;for(const ch of zone??"unrestricted")hash=(hash*31+ch.charCodeAt(0))|0;return palette[Math.abs(hash)%palette.length]}
