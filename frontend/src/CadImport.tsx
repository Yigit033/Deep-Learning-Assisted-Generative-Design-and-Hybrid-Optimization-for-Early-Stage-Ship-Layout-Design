import {useLayoutEffect,useRef,useState} from "react";
import type {Project,Point,Polygon} from "./types";
import {bounds,path} from "./geometry";
import * as api from "./api";
import {GapReview} from "./GapReview";
type Candidate={handle:string;layer:string}&({kind:"ring";polygon:Polygon;area_native:number;bounds:number[]}|{kind:"point";point:Point});
type Inspection={sha256:string;dxf_version:string;insunits:number;meters_per_unit:number|null;entity_count:number;layers:Record<string,number>;unsupported:Record<string,number>;candidates:Candidate[]};
const fmt=(n:number)=>n.toFixed(3);
export function CadImport({project,disabled,onApply}:{project:Project;disabled:boolean;onApply:(p:Project)=>void}){
 const [scan,setScan]=useState<Inspection|null>(null),[scale,setScale]=useState(""),[roles,setRoles]=useState<Record<string,string>>({}),[busy,setBusy]=useState(false),[error,setError]=useState(""),[filter,setFilter]=useState(""),[clearZones,setClearZones]=useState(false),[keepEndpoints,setKeepEndpoints]=useState(false),[ack,setAck]=useState(false);
 const current=useRef(project);useLayoutEffect(()=>{current.current=project},[project]);
 const n=Number(scale),ready=!!scale.trim()&&Number.isFinite(n)&&n>0&&n<=1000;
 const rings=scan?.candidates.filter((c):c is Extract<Candidate,{kind:"ring"}>=>c.kind==="ring")??[];
 const points=rings.flatMap(c=>c.polygon.shell),b=points.length?bounds(points):[0,0,1,1],pad=Math.max(.001,(b[2]-b[0])*.04,(b[3]-b[1])*.04);
 const color=(r:string)=>r==="boundary"?"#85b6dc":r==="corridor"?"#a2c1cb":r==="fixed"?"#e5a079":r==="hole"?"#e2c176":r.startsWith("zone:")?"#77c5ac":"#536a7b";
 const chosen=(role:string)=>rings.filter(c=>roles[c.handle]===role);
 const metric=(p:Point):Point=>[p[0]*n,p[1]*n];
 const poly=(g:Polygon):Polygon=>({shell:g.shell.map(metric),holes:g.holes.map(r=>r.map(metric))});
 async function read(f:File){setBusy(true);setError("");setScan(null);setRoles({});setAck(false);try{if(!f.name.toLowerCase().endsWith(".dxf")||f.size>64*1024*1024)throw Error("Choose a DXF up to 64 MiB.");const s=await api.inspectCad<Inspection>(f);setScan(s);setScale(s.meters_per_unit===null?"":String(s.meters_per_unit))}catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}}
 async function apply(){if(!scan||!ready||!ack)return;setBusy(true);setError("");try{
  const boundary=chosen("boundary"),corridor=chosen("corridor");if(boundary.length!==1||!corridor.length)throw Error("Select exactly one deck boundary and at least one corridor.");
  const p=structuredClone(project);p.design.boundary=poly(boundary[0].polygon);p.design.boundary.holes=chosen("hole").map(r=>poly(r.polygon).shell);
  const seg=corridor.map(c=>poly(c.polygon));if(p.version==="concept-project-v2"){p.corridor_segments=seg;p.design.circulation=await api.union(seg)}else{if(seg.length!==1)throw Error("Legacy project needs one rectangular corridor; use a network template for multiple segments.");p.design.circulation=seg[0]}
  p.design.exclusions=chosen("fixed").map(c=>poly(c.polygon));
  const endpoints=scan.candidates.filter((c):c is Extract<Candidate,{kind:"point"}>=>c.kind==="point"&&roles[c.handle]==="endpoint");
  if(endpoints.length)p.design.access_points_m=endpoints.map(c=>metric(c.point));else if(!keepEndpoints)p.design.access_points_m=[];
  if(clearZones){p.requirements.zones={};for(const rule of Object.values(p.requirements.rooms))rule.zone=null}
  else for(const zone of Object.keys(p.requirements.zones)){const found=chosen("zone:"+zone);if(found.length>1)throw Error("Select at most one polygon per existing zone.");if(found.length)p.requirements.zones[zone]=poly(found[0].polygon)}
  if(current.current!==project)throw Error("Project changed during CAD mapping. Review the current draft and apply again.");
  onApply(p);setAck(false);
 }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}}
 function exportMap(){if(!scan)return;const o={version:"cad-selection-v1",source_sha256:scan.sha256,dxf_version:scan.dxf_version,declared_meters_per_unit:n,roles,clearZones,keepEndpoints,reviewed_real_vessel:false};const u=URL.createObjectURL(new Blob([JSON.stringify(o,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=u;a.download="cad-selection.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
 return <section id="cad-import" className="program" aria-label="CAD import workspace"><div className="programhead"><div><div className="eyebrow">CAD INTEROPERABILITY</div><h2>Import deck geometry from DXF</h2><p className="muted">Local file only. Map explicit modelspace rings to engineering roles. Existing room program is retained. No automatic ship recognition or real-vessel admission.</p></div><label>DXF drawing<input aria-label="DXF drawing" type="file" accept=".dxf" disabled={disabled||busy} onChange={e=>{const f=e.target.files?.[0];if(f)void read(f);e.target.value=""}}/></label></div>
 {busy&&<p role="status">Processing CAD geometry…</p>}{error&&<p className="danger" role="alert">{error}</p>}
 {scan&&<fieldset disabled={disabled||busy} className="cad-fields"><div className="explorer-grid"><div className="studio-panel"><h2>Source evidence</h2><p>{scan.dxf_version} · {scan.entity_count} modelspace entities · {scan.candidates.length} supported candidates</p><small>SHA-256 {scan.sha256}</small><label>Metres per drawing unit<input aria-label="Metres per drawing unit" type="number" step="any" value={scale} onChange={e=>{setScale(e.target.value);setAck(false)}}/></label><p className="muted">Header INSUNITS {scan.insunits}. Verify scale against a known dimension. Missing/unsupported units require explicit input.</p>{ready&&points.length>0&&<p>Candidate extent: {fmt((b[2]-b[0])*n)} × {fmt((b[3]-b[1])*n)} m</p>}<details><summary>Ignored entities and limitations</summary><pre>{JSON.stringify(scan.unsupported,null,2)}</pre><p>Blocks, lines, arcs, bulges, 3D and paper space are not expanded. Export simplified closed straight polylines from CAD first.</p></details></div>
 <svg aria-label="CAD candidate preview" className="compare-plan" viewBox={[b[0]-pad,-b[3]-pad,b[2]-b[0]+2*pad,b[3]-b[1]+2*pad].join(" ")}>{rings.map(c=><path key={c.handle} d={path(c.polygon)} fill={color(roles[c.handle]??"")} fillOpacity=".15" stroke={color(roles[c.handle]??"")} vectorEffect="non-scaling-stroke"><title>{c.layer} / {c.handle}</title></path>)}</svg></div>
 <label>Filter CAD layers or handles<input value={filter} onChange={e=>setFilter(e.target.value)}/></label><div className="tablescroll"><table className="phase-table"><thead><tr><th>Layer / handle</th><th>Type</th><th>Area m²</th><th>Engineering role</th></tr></thead><tbody>{scan.candidates.filter(c=>(c.layer+" "+c.handle).toLowerCase().includes(filter.toLowerCase())).map(c=><tr key={c.handle}><td>{c.layer} / {c.handle}</td><td>{c.kind}</td><td>{ready&&c.kind==="ring"?fmt(c.area_native*n*n):"—"}</td><td><select aria-label={"CAD role "+c.handle} value={roles[c.handle]??""} onChange={e=>{setRoles(r=>({...r,[c.handle]:e.target.value}));setAck(false)}}><option value="">Ignore</option>{c.kind==="point"?<option value="endpoint">Access endpoint</option>:<><option value="boundary">Deck boundary</option><option value="hole">Deck hole</option><option value="corridor">Corridor rectangle</option><option value="fixed">Fixed exclusion</option>{!clearZones&&Object.keys(project.requirements.zones).map(z=><option key={z} value={"zone:"+z}>Zone: {z}</option>)}</>}</select></td></tr>)}</tbody></table></div>
 <p className="muted">Selected corridors must meet the existing rectangular/network contract. Fixed exclusions are replaced. Existing room dimensions and grid spacing remain unchanged.</p>
 <label><input type="checkbox" checked={clearZones} onChange={e=>{setClearZones(e.target.checked);setAck(false)}}/> Clear existing functional zones and room-zone assignments (otherwise retain unmapped zones)</label>
 <label><input type="checkbox" checked={keepEndpoints} onChange={e=>{setKeepEndpoints(e.target.checked);setAck(false)}}/> Retain existing access endpoints if no POINT is selected (otherwise clear them)</label>
 <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/> I checked source units and role mapping; apply as an unvalidated concept draft</label>
 <div className="flex gap-2 flex-wrap"><button className="primary" disabled={!ready||!ack} onClick={()=>void apply()}>Apply CAD geometry</button><button disabled={!ready} onClick={exportMap}>Download CAD selection evidence</button></div></fieldset>}
 <p className="muted">This section is for concept geometry only. For an existing vessel, use the separate GAP review workspace below.</p><GapReview disabled={disabled||busy}/></section>
}
