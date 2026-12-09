import {useEffect,useMemo,useState} from "react";
import type {Point,Polygon} from "./types";
import {path} from "./geometry";
import * as api from "./api";

type Face={id:string;layer:string;z:number;polygon:Polygon;native_area:number;source_line_ids:string[];label_candidates:string[]};
type Line={id:string;layer:string;z:number;xy:Point[]};
type Label={handle:string;layer:string;text:string;xy:Point;z:number};
type Review={schema:string;original_sha256:string;sha256:string;original_format:string;conversion_used:boolean;insunits:number;meters_per_unit:number|null;entity_count:number;linework_count:number;face_count:number;label_count:number;lines:Line[];faces:Face[];labels:Label[];preview_truncated:boolean;topology_stats:Record<string,number>;entity_types:Record<string,number>;diagnostics:unknown[];scope:string};
type Annotation={role:string;name:string;notes:string};
const EMPTY:Annotation={role:"unclassified",name:"",notes:""};
const ROLES=["unclassified","room candidate","deck boundary candidate","corridor candidate","protected region candidate","not relevant"];
export function GapReview({disabled}:{disabled:boolean}){
 const [cap,setCap]=useState<boolean|null>(null),[scan,setScan]=useState<Review|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[scale,setScale]=useState(""),[layer,setLayer]=useState(""),[z,setZ]=useState(""),[active,setActive]=useState(""),[notes,setNotes]=useState<Record<string,Annotation>>({}),[scope,setScope]=useState(""),[request,setRequest]=useState(""),[filename,setFilename]=useState(""),[showLines,setShowLines]=useState(true),[showLabels,setShowLabels]=useState(true);
 useEffect(()=>{let live=true;api.cadCapabilities().then(c=>{if(live)setCap(c.dwg_configured)}).catch(()=>{if(live)setCap(null)});return()=>{live=false}},[]);
 const layers=useMemo(()=>Array.from(new Set([...(scan?.lines??[]).map(l=>l.layer),...(scan?.faces??[]).map(f=>f.layer)])).sort(),[scan]);
 const elevations=useMemo(()=>Array.from(new Set([...(scan?.lines??[]).map(l=>String(l.z)),...(scan?.faces??[]).map(f=>String(f.z))])).sort(),[scan]);
 const match=(v:{layer:string;z:number})=>(!layer||v.layer===layer)&&(!z||String(v.z)===z);
 const faces=(scan?.faces??[]).filter(match),lines=(scan?.lines??[]).filter(match),labels=(scan?.labels??[]).filter(v=>!z||String(v.z)===z);
 const extent=useMemo(()=>{
   const points=[...lines.flatMap(l=>l.xy),...faces.flatMap(f=>f.polygon.shell)];
   let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity;
   for(const [x,y] of points){x0=Math.min(x0,x);y0=Math.min(y0,y);x1=Math.max(x1,x);y1=Math.max(y1,y)}
   if(!points.length)return [0,0,1,1];
   const pad=Math.max((x1-x0)*.04,(y1-y0)*.04,.001);
   return [x0-pad,-y1-pad,x1-x0+2*pad,y1-y0+2*pad];
 },[lines,faces]);
 const selected=faces.find(f=>f.id===active);
 const a=selected?notes[selected.id]??EMPTY:EMPTY;
 const n=Number(scale),metric=!!scale.trim()&&Number.isFinite(n)&&n>0&&n<=1000;
 function edit(change:Partial<Annotation>){if(selected)setNotes(old=>({...old,[selected.id]:{...(old[selected.id]??EMPTY),...change}}))}
 async function load(f:File){
   setBusy(true);setError("");
   try{
     const ext=f.name.toLowerCase().split(".").pop();
     if(ext!=="dwg"&&ext!=="dxf")throw Error("Choose a DWG or DXF drawing.");
     if(f.size===0||f.size>64*1024*1024)throw Error("CAD size must be between 1 byte and 64 MiB.");
     if(ext==="dwg"&&cap===false)throw Error("Configure ODA File Converter at startup, or export a DXF copy.");
     const result=await api.reviewGap<Review>(f,ext);
     setScan(result);setFilename(f.name);setScale(result.meters_per_unit===null?"":String(result.meters_per_unit));setLayer("");setZ("");setActive("");setNotes({});setScope("");setRequest("");
   }catch(e){setError(e instanceof Error?e.message:String(e))}
   finally{setBusy(false)}
 }
 function save(){
   if(!scan)return;
   const data={schema:"gap-review-annotations-v1",original_format:scan.original_format,original_sha256:scan.original_sha256,inspection_dxf_sha256:scan.sha256,conversion_used:scan.conversion_used,declared_meters_per_unit:metric?n:null,scale_verified:false,scope:scope.trim(),revision_request:request.trim(),preview_truncated:scan.preview_truncated,source_counts:{entities:scan.entity_count,linework:scan.linework_count,faces:scan.face_count,labels:scan.label_count},annotations:scan.faces.filter(f=>notes[f.id]).map(f=>({face_id:f.id,layer:f.layer,z:f.z,polygon_native:f.polygon,source_line_ids:f.source_line_ids,label_candidates:f.label_candidates,...notes[f.id],mobility:"locked_pending_review",engineering_approved:false})),engineering_approved:false,optimization_eligible:false,training_eligible:false};
   const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));const link=document.createElement("a");link.href=url;link.download="gap-review-annotations.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 return <section className="studio-panel" aria-label="Existing GAP review"><div className="programhead"><div><div className="eyebrow">EXISTING VESSEL · LOCAL REVIEW</div><h2>Inspect existing GAP</h2><p className="muted">Read-only engineering review. Source files are processed on this computer, not sent to GitHub. This workspace never changes the concept project or admits a real solver job.</p></div><label>GAP drawing<input aria-label="GAP drawing" type="file" accept=".dwg,.dxf" disabled={disabled||busy} onChange={e=>{const f=e.target.files?.[0];if(f)void load(f);e.target.value=""}}/></label></div>
 <p className="muted">DWG converter: {cap===null?"configuration not confirmed":cap?"configured (conversion checked on upload)":"not configured — start Studio with -OdaExe or import a DXF copy"}. Up to 64 MiB.</p>
 {busy&&<p role="status">Reading source, converting if needed and reconstructing review faces…</p>}{error&&<p role="alert" className="danger">{error}</p>}
 {scan&&<fieldset disabled={disabled||busy}><div className="programhead"><div><h3>{filename}</h3><p>{scan.entity_count} entities · {scan.linework_count} linework records · {scan.face_count} face candidates · {scan.label_count} text records</p><small>Original SHA-256: {scan.original_sha256}</small><br/><small>Inspection DXF SHA-256: {scan.sha256}</small></div><button onClick={save}>Download GAP review evidence</button></div>
 <p className="danger">REVIEW ONLY — no approved rooms, physical portals, or real optimization. {scan.preview_truncated?"Preview is incomplete; isolate the target deck for full review.":""}</p>
 <div className="explorer-grid"><div><label>Review metres per drawing unit<input type="number" step="any" value={scale} onChange={e=>setScale(e.target.value)}/></label><p className="muted">INSUNITS {scan.insunits}. Scale is a working assumption until independently verified.</p><label>Review layer<select value={layer} onChange={e=>{setLayer(e.target.value);setActive("")}}><option value="">All preview layers</option>{layers.map(l=><option key={l}>{l}</option>)}</select></label><label>Review elevation<select value={z} onChange={e=>{setZ(e.target.value);setActive("")}}><option value="">All elevations</option>{elevations.map(v=><option key={v}>{v}</option>)}</select></label><label><input type="checkbox" checked={showLines} onChange={e=>setShowLines(e.target.checked)}/> Show source linework</label><label><input type="checkbox" checked={showLabels} onChange={e=>setShowLabels(e.target.checked)}/> Show text insertion points</label><details><summary>Entity inventory and extraction limitations</summary><p>{scan.scope}</p><pre>{JSON.stringify(scan.entity_types,null,2)}</pre><pre>{JSON.stringify(scan.topology_stats,null,2)}</pre><pre>{JSON.stringify(scan.diagnostics,null,2)}</pre></details></div>
 <svg aria-label="GAP source preview" className="compare-plan" viewBox={extent.join(" ")}>{showLines&&lines.map(l=><polyline key={l.id} points={l.xy.map(([x,y])=>x+","+(-y)).join(" ")} fill="none" stroke="#6a8297" strokeWidth=".7" vectorEffect="non-scaling-stroke"/>)}{faces.map(f=><path key={f.id} d={path(f.polygon)} fill={f.id===active?"#83b9e6":notes[f.id]?"#68b9a0":"#7b96ad"} fillOpacity={f.id===active?".48":".13"} fillRule="evenodd" stroke={f.id===active?"#b8dfff":"#83a0b9"} strokeWidth={f.id===active?"2":"1"} vectorEffect="non-scaling-stroke" onClick={()=>setActive(f.id)}><title>{f.id} · {f.layer}</title></path>)}{showLabels&&labels.map(l=><circle key={l.handle} cx={l.xy[0]} cy={-l.xy[1]} r={Math.max(extent[2],extent[3])*.002} fill="#e5ae6e" pointerEvents="none"><title>{l.text}</title></circle>)}</svg></div>
 <div className="explorer-grid"><div><label>Review face<select value={active} onChange={e=>setActive(e.target.value)}><option value="">Select candidate…</option>{faces.map(f=><option key={f.id} value={f.id}>{f.layer} · {f.id} · {metric?(f.native_area*n*n).toFixed(3)+" m² working":f.native_area.toFixed(2)+" native²"}</option>)}</select></label><p className="muted">{Object.keys(notes).length} annotated candidates. Faces are not verified rooms.</p>{selected&&<><p>Source refs: {selected.source_line_ids.length} · text candidates: {selected.label_candidates.map(id=>scan.labels.find(l=>l.handle===id)?.text??id).join(" / ")||"none"}</p><label>Candidate role<select value={a.role} onChange={e=>edit({role:e.target.value})}>{ROLES.map(r=><option key={r}>{r}</option>)}</select></label><label>Candidate name<input value={a.name} maxLength={120} onChange={e=>edit({name:e.target.value})}/></label><label>Review note<textarea value={a.notes} maxLength={1000} onChange={e=>edit({notes:e.target.value})}/></label></>}</div><div><label>Deck / review scope<input value={scope} maxLength={200} onChange={e=>setScope(e.target.value)}/></label><label>Actual revision request (if available)<textarea value={request} maxLength={2000} onChange={e=>setRequest(e.target.value)}/></label><p className="muted">All annotated geometry remains locked pending engineering review. The review export is not a solver input or an engineering approval.</p></div></div>
 </fieldset>}</section>
}
