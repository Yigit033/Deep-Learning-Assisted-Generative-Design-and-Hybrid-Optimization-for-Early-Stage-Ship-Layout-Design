import {useEffect,useMemo,useState} from "react";
import type {Point,Polygon,Project} from "./types";
import * as api from "./api";
import {GapRules,EMPTY_PROFILE,type Profile,type Rule} from "./GapRules";
import {GapRevision,type Draft} from "./GapRevision";
import {GapMulti} from "./GapMulti";
import {GapLocks,type LineLock} from "./GapLocks";
import {CadViewport,extentOf,intersects,type Bounds} from "./CadViewport";
import {useTakeoff,TakeoffBar,TakeoffPanel,type TakeoffReport} from "./GapTakeoff";
type Semantic={kind:string;room_anchor_ids:string[];access_anchor_ids:string[];area_anchor_ids:string[];other_anchor_ids:string[];x_span_native:number;y_span_native:number;perimeter_native:number;status:string};
type Face={id:string;layer:string;z:number;polygon:Polygon;native_area:number;source_line_ids:string[];label_candidates:string[];semantic_evidence?:Semantic};
type Line={id:string;layer:string;z:number;xy:Point[]};
type Label={handle:string;layer:string;text:string;xy:Point;z:number;area_m2?:number|null};
type Deck={id:string;title:string;xy:Point;z:number;focus_bounds?:Bounds;focus_method?:string};
type Review={review_id:string;original_sha256:string;sha256:string;original_format:string;conversion_used:boolean;insunits:number;meters_per_unit:number|null;entity_count:number;linework_count:number;face_count:number;label_count:number;lines:Line[];faces:Face[];labels:Label[];deck_candidates:Deck[];preview_truncated:boolean;topology_stats:Record<string,number>;entity_types:Record<string,number>;diagnostics:unknown[];scope:string;
 // Scans (ship_layout.raster_review): ink preview in native units and the paper size of one unit.
 preview?:{png_base64:string;width:number;height:number;bounds:Bounds};paper_m_per_unit?:number|null;source?:{width:number;height:number;dpi:number|null};work?:{width:number;height:number;factor:number}};
const SCAN_EXT:Record<string,"png"|"jpeg"|"tiff">={png:"png",jpg:"jpeg",jpeg:"jpeg",tif:"tiff",tiff:"tiff"};
// Drawing scales seen on general arrangements (1/8" = 1'-0" is 1:96).
const RATIOS=[20,25,48,50,96,100,192,200];
type Annotation={role:string;name:string;notes:string};
const EMPTY:Annotation={role:"unclassified",name:"",notes:""};
const ROLES=["unclassified","room candidate","deck boundary candidate","corridor candidate","protected region candidate","not relevant"];
// Presentation/filter tolerance in native units, not a geometry modification.
const Z_EPS=1e-6;
const zKey=(z:number)=>Math.abs(z)<=Z_EPS?"0":String(z);
const titleKey=(s:string)=>s.toUpperCase().replace(/[^A-Z0-9]+/g," ").trim();
export function GapReview({disabled,visible,onProject}:{disabled:boolean;visible:boolean;onProject:(p:Project,r:TakeoffReport)=>void}){
 const [cap,setCap]=useState<boolean|null>(null),[scan,setScan]=useState<Review|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[scale,setScale]=useState(""),[hidden,setHidden]=useState<Set<string>>(new Set()),[z,setZ]=useState(""),[active,setActive]=useState(""),[notes,setNotes]=useState<Record<string,Annotation>>({}),[scope,setScope]=useState(""),[request,setRequest]=useState(""),[filename,setFilename]=useState(""),[showLines,setShowLines]=useState(true),[showLabels,setShowLabels]=useState(true),[showFaces,setShowFaces]=useState(false),[region,setRegion]=useState<Bounds|null>(null),[focus,setFocus]=useState<Bounds|null>(null),[deck,setDeck]=useState(""),[search,setSearch]=useState(""),[layerSearch,setLayerSearch]=useState(""),[page,setPage]=useState(0),[fitRequest,setFitRequest]=useState(0),[labelledOnly,setLabelledOnly]=useState(false);
 const [profile,setProfile]=useState<Profile>({...EMPTY_PROFILE}),[rules,setRules]=useState<Rule[]>([]),[semanticFilter,setSemanticFilter]=useState("all");
 const [draft,setDraft]=useState<{key:string;value:Draft}|null>(null);
 const [lineLocks,setLineLocks]=useState<LineLock[]>([]);
 const [multiOverlay,setMultiOverlay]=useState<{key:string;rows:{id:string;polygon:Polygon}[]}|null>(null);
 useEffect(()=>{if(!visible)return;let live=true;api.cadCapabilities().then(c=>{if(live)setCap(c.dwg_configured)}).catch(()=>{if(live)setCap(null)});return()=>{live=false}},[visible]);
 const layers=useMemo(()=>Array.from(new Set([...(scan?.lines??[]).map(l=>l.layer),...(scan?.faces??[]).map(f=>f.layer),...(scan?.labels??[]).map(l=>l.layer)])).sort(),[scan]);
 const elevations=useMemo(()=>Array.from(new Set([...(scan?.lines??[]),...(scan?.faces??[]),...(scan?.labels??[])].map(l=>zKey(l.z)))).sort((a,b)=>Number(a)-Number(b)),[scan]);
 const titles=useMemo(()=>{
   const counts=new Map<string,number>(),seen=new Map<string,number>();
   const rows=scan?.deck_candidates??[];
   for(const t of rows){const k=titleKey(t.title);counts.set(k,(counts.get(k)??0)+1)}
   return rows.map(t=>{const k=titleKey(t.title),n=(seen.get(k)??0)+1;seen.set(k,n);return {...t,display:t.title+((counts.get(k)??0)>1?" · anchor "+n+"/"+counts.get(k):"")}})
 },[scan]);
 const selectedTitle=titles.find(t=>t.id===deck);
 const lines=useMemo(()=>(scan?.lines??[]).filter(v=>!hidden.has(v.layer)&&(!z||zKey(v.z)===z)),[scan,hidden,z]);
 const labels=useMemo(()=>(scan?.labels??[]).filter(v=>!hidden.has(v.layer)&&(!z||zKey(v.z)===z)),[scan,hidden,z]);
 const faceRows=useMemo(()=>(scan?.faces??[]).map(f=>({...f,bounds:extentOf(f.polygon.shell)})),[scan]);
 const faces=useMemo(()=>faceRows.filter(v=>!hidden.has(v.layer)&&(!z||zKey(v.z)===z)&&(!region||intersects(v.bounds,region))),[faceRows,hidden,z,region]);
 const labelMap=useMemo(()=>new Map((scan?.labels??[]).map(l=>[l.handle,l.text])),[scan]);
 const labelEvidence=useMemo(()=>new Map((scan?.labels??[]).map(l=>[l.handle,l])),[scan]);
 const n=Number(scale),metric=!!scale.trim()&&Number.isFinite(n)&&n>0&&n<=1000;
 const areaError=(f:Face)=>{
   if(!metric)return null;
   const values=f.label_candidates.map(id=>labelEvidence.get(id)?.area_m2).filter((a):a is number=>typeof a==="number"&&Number.isFinite(a)&&a>0);
   const unique=[...new Set(values)];
   return unique.length===1?Math.abs(f.native_area*n*n/unique[0]-1):null;
 };
 const filtered=useMemo(()=>faces.filter(f=>(semanticFilter==="all"||f.semantic_evidence?.kind===semanticFilter)&&(!labelledOnly||f.label_candidates.length>0)&&(f.layer+" "+f.id+" "+f.label_candidates.map(id=>labelMap.get(id)||"").join(" ")).toLowerCase().includes(search.toLowerCase())).sort((a,b)=>{
   const rank=(f:Face)=>f.semantic_evidence?.kind==="room_text_candidate"?0:f.semantic_evidence?.kind==="access_text_candidate"?1:f.label_candidates.length?2:3;
   return rank(a)-rank(b)||(areaError(a)??Infinity)-(areaError(b)??Infinity)||a.id.localeCompare(b.id)
 }),[faces,search,labelMap,labelledOnly,semanticFilter,scale,labelEvidence]);
 const selected=faces.find(f=>f.id===active),a=selected?notes[selected.id]??EMPTY:EMPTY;
 const related=selected?faces.filter(f=>f.id!==selected.id&&f.label_candidates.some(id=>selected.semantic_evidence?.room_anchor_ids.includes(id)||selected.semantic_evidence?.access_anchor_ids.includes(id))).sort((a,b)=>(areaError(a)??Infinity)-(areaError(b)??Infinity)||a.id.localeCompare(b.id)).slice(0,12):[];
 const selectedLabels=selected?.label_candidates.map(id=>labelEvidence.get(id)).filter((l):l is Label=>!!l)??[];
 const areas=selectedLabels.filter(l=>typeof l.area_m2==="number"&&Number.isFinite(l.area_m2)&&l.area_m2>0);
 const visibleLayers=useMemo(()=>layers.filter(l=>!hidden.has(l)),[layers,hidden]);
 const underlay=useMemo(()=>scan?.preview?{src:"data:image/png;base64,"+scan.preview.png_base64,bounds:scan.preview.bounds}:undefined,[scan]);
 const tk=useTakeoff({raster:!!scan?.preview,reviewId:scan?.review_id??"",sha256:scan?.sha256??"",insunits:scan?.insunits??0,scale:metric?n:null,layers:visibleLayers,labels:scan?.labels??[],region,face:selected?{name:selected.label_candidates.map(id=>labelMap.get(id)).filter(Boolean).join(" / "),polygon:selected.polygon,areaLabels:[...new Set(areas.map(l=>l.area_m2 as number))]}:null,deckName:scope||selectedTitle?.title||"",disabled:disabled||busy,onProject});
 const annotatedInScope=faces.filter(f=>notes[f.id]&&notes[f.id].role!=="unclassified"&&notes[f.id].role!=="not relevant").length;
 const formatArea=(f:Face)=>metric?(f.native_area*n*n).toLocaleString(undefined,{maximumFractionDigits:3})+" m²":f.native_area.toExponential(3)+" native²";
 const displayName=(f:Face)=>f.label_candidates.map(id=>labelMap.get(id)).filter(Boolean).join(" / ")||"Unlabelled face";
 const revisionFaces=(scan?.faces??[]).filter(f=>notes[f.id]?.role==="room candidate"&&(!region||f.polygon.shell.every(([x,y])=>x>=region[0]&&x<=region[2]&&y>=region[1]&&y<=region[3]))).map(f=>({id:f.id,name:notes[f.id].name||displayName(f)}));
 const protectedIds=(scan?.faces??[]).filter(f=>(notes[f.id]?.role==="protected region candidate"||notes[f.id]?.role==="corridor candidate")&&(!region||intersects(extentOf(f.polygon.shell),region))).map(f=>f.id);
 const draftKey=JSON.stringify({source:scan?.review_id,scale,region,scope,request,rules,notes,lineLocks});
 const currentDraft=draft?.key===draftKey?draft.value:null;
 function selectFace(id:string){setActive(id)}
 function fitSelected(){if(selected){setFocus(selected.bounds);setFitRequest(v=>v+1)}}
 function edit(change:Partial<Annotation>){if(selected)setNotes(old=>({...old,[selected.id]:{...(old[selected.id]??EMPTY),...change}}))}
 function toggleLayer(name:string){setHidden(old=>{const next=new Set(old);if(next.has(name))next.delete(name);else next.add(name);return next});setActive("");setPage(0)}
 function chooseDeck(id:string){
   setDeck(id);setActive("");setPage(0);
   const d=scan?.deck_candidates.find(t=>t.id===id);
   // A title can appear in a side elevation or a section. Never convert it
   // into a confirmed region or silently hide geometry by exact native Z.
   setRegion(null);setZ("");setFitRequest(v=>v+1);
   if(d){setFocus(d.focus_bounds??null);setScope(d.title+" — text anchor only")}
   else{setFocus(null);setScope("")}
 }
 async function load(f:File){
   setBusy(true);setError("");
   try{
     const ext=f.name.toLowerCase().split(".").pop()??"";
     if(ext!=="dwg"&&ext!=="dxf"&&!SCAN_EXT[ext])throw Error("Choose a DWG or DXF drawing, or a scanned sheet (PNG, JPEG, TIFF).");
     if(f.size===0||f.size>64*1024*1024)throw Error("Drawing size must be between 1 byte and 64 MiB.");
     if(ext==="dwg"&&cap===false)throw Error("Configure ODA File Converter at startup, or export a DXF copy.");
     const result=await api.reviewGap<Review>(f,ext==="dwg"||ext==="dxf"?ext:SCAN_EXT[ext]);
     setScan(result);setFilename(f.name);setDraft(null);setMultiOverlay(null);setLineLocks([]);setProfile({...EMPTY_PROFILE});setRules([]);setSemanticFilter("all");setLabelledOnly(false);setFitRequest(v=>v+1);setScale(result.meters_per_unit===null?"":String(result.meters_per_unit));setHidden(new Set());setZ("");setActive("");setNotes({});setScope("");setRequest("");setRegion(null);setFocus(null);setDeck("");setSearch("");setPage(0);setShowFaces(false);setShowLines(true);setShowLabels(true);
   }catch(e){setError(e instanceof Error?e.message:String(e))}
   finally{setBusy(false)}
 }
 function save(){
   if(!scan)return;
   const data={schema:"gap-review-annotations-v1",original_format:scan.original_format,original_sha256:scan.original_sha256,inspection_dxf_sha256:scan.sha256,conversion_used:scan.conversion_used,declared_meters_per_unit:metric?n:null,scale_verified:false,vessel_profile:profile,declared_rules:rules,declared_line_locks:lineLocks,rule_status:"UNVERIFIED_DRAFT",scope:scope.trim(),revision_request:request.trim(),review_region_native:region,deck_title_hypothesis:scan.deck_candidates.find(t=>t.id===deck)??null,visible_layers:layers.filter(l=>!hidden.has(l)),elevation_filter:z||null,elevation_zero_tolerance_native:Z_EPS,region_basis:region?"user_selected_rectangle":null,preview_truncated:scan.preview_truncated,source_counts:{entities:scan.entity_count,linework:scan.linework_count,faces:scan.face_count,labels:scan.label_count},annotations:scan.faces.filter(f=>notes[f.id]).map(f=>({face_id:f.id,layer:f.layer,z:f.z,polygon_native:f.polygon,source_line_ids:f.source_line_ids,label_candidates:f.label_candidates,...notes[f.id],mobility:"locked_pending_review",engineering_approved:false})),engineering_approved:false,optimization_eligible:false,training_eligible:false};
   const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));const link=document.createElement("a");link.href=url;link.download="gap-review-annotations.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 return <section className="gap-workspace" aria-label="Existing GAP review"><div className="gap-head"><div><div className="eyebrow">EXISTING VESSEL · LOCAL REVIEW</div><h2>Inspect existing GAP</h2><p className="muted">Original CAD remains untouched. Review never changes the concept draft; only a deck takeoff, opened explicitly, becomes a new concept project.</p></div><label>GAP drawing<input aria-label="GAP drawing" type="file" accept=".dwg,.dxf,.png,.jpg,.jpeg,.tif,.tiff" disabled={disabled||busy} onChange={e=>{const f=e.target.files?.[0];if(f)void load(f);e.target.value=""}}/></label></div>
 <p className="gap-status muted">DWG converter: {cap===null?"configuration not confirmed":cap?"configured (conversion checked on upload)":"not configured — DXF works without ODA"}. Up to 64 MiB.</p>
 {busy&&<p role="status" className="gap-status">Reading source and reconstructing review geometry…</p>}{error&&<p role="alert" className="danger gap-status">{error}</p>}
 {!scan&&<div className="gap-empty"><h2>Open an existing General Arrangement</h2><p>Choose a DWG or DXF, or a scanned sheet (PNG, JPEG, TIFF). Inspect the source, identify a deck and trace it without replacing your concept.</p></div>}
 {scan&&<><div className="gap-meta"><div><b>{filename}</b><p>{scan.entity_count.toLocaleString()} entities · {scan.linework_count.toLocaleString()} linework records · {scan.face_count.toLocaleString()} face candidates · {scan.label_count.toLocaleString()} text records</p><p className="muted">Displayed source records: {scan.lines.length.toLocaleString()}/{scan.linework_count.toLocaleString()} · face overlay: {scan.faces.length.toLocaleString()}/{scan.face_count.toLocaleString()}</p></div><button disabled={busy||disabled} onClick={save}>Download GAP review evidence</button></div>
 <p className="danger gap-status">REVIEW ONLY — nothing here approves rooms, portals or the drawing. The solver runs only on a concept project built from a deck takeoff. {scan.preview_truncated?"Some face or text candidates are omitted by the review budget.":""}</p>
 <div className="gap-grid">
 <aside className="gap-layers"><div className="eyebrow">DECK NAVIGATOR</div><label>Deck title hypothesis<select aria-label="Deck title hypothesis" value={deck} onChange={e=>chooseDeck(e.target.value)}><option value="">All drawing views</option>{titles.map(t=><option key={t.id} value={t.id}>{t.display}</option>)}</select></label><p className="muted">{titles.length} text anchors · {new Set(titles.map(t=>titleKey(t.title))).size} unique titles. Titles can belong to profiles or sections, not only plans. Select Region on the actual plan to define review scope.</p>{selectedTitle&&<p className="muted">Anchor: {selectedTitle.xy.map(v=>v.toFixed(2)).join(", ")} native · handle {selectedTitle.id}</p>}<label>Review elevation<select aria-label="Review elevation" value={z} onChange={e=>{setZ(e.target.value);setActive("");setPage(0);setDeck("");setRegion(null);setFocus(null);setScope("");setFitRequest(v=>v+1)}}><option value="">All elevations</option>{elevations.map(v=><option key={v} value={v}>{v==="0"?"Model plane (≈ 0)":Number(v).toPrecision(7)+" native"}</option>)}</select></label><p className="muted">CAD Z, not physical deck elevation. |Z| ≤ 0.000001 native is grouped for display only.</p><div className="divider"/><div className="eyebrow">SOURCE LAYERS</div><label>Filter layers<input value={layerSearch} onChange={e=>setLayerSearch(e.target.value)}/></label><div className="flex gap-1 flex-wrap"><button onClick={()=>{setHidden(new Set());setPage(0)}}>All on</button><button onClick={()=>{setHidden(new Set(layers));setActive("");setPage(0)}}>All off</button></div><div className="gap-layerlist">{layers.filter(l=>l.toLowerCase().includes(layerSearch.toLowerCase())).map(l=><label key={l}><input type="checkbox" checked={!hidden.has(l)} onChange={()=>toggleLayer(l)}/>{l}</label>)}</div></aside>
 <main className="gap-drawing"><CadViewport visible={visible} lines={lines} faces={faces} labels={labels} showLines={showLines} showFaces={showFaces} showLabels={showLabels} active={active} onSelect={selectFace} focus={focus} region={region} onRegion={b=>{setRegion(b);setFocus(b);setActive("");setPage(0)}} scale={metric?n:null} sourceKey={scan.original_sha256} titleAnchor={selectedTitle} fitRequest={fitRequest} revision={multiOverlay?.key===draftKey?multiOverlay.rows:currentDraft?.after??[]} lockedLineIds={lineLocks.map(l=>l.line_id)} marks={tk.marks} pick={tk.pick} image={underlay}/><div className="gap-tools"><label><input type="checkbox" checked={showLines} onChange={e=>setShowLines(e.target.checked)}/> Source linework</label><label><input type="checkbox" checked={showLabels} onChange={e=>setShowLabels(e.target.checked)}/> Text anchors</label><label><input type="checkbox" checked={showFaces} onChange={e=>setShowFaces(e.target.checked)}/> Face overlay</label><button onClick={()=>{setRegion(null);setFocus(null);setDeck("");setActive("");setPage(0);setScope("");setFitRequest(v=>v+1)}}>Clear region / fit</button></div><TakeoffBar tk={tk}/></main>
 <aside className="gap-inspector"><div className="eyebrow">ENGINEERING REVIEW</div><label>Review metres per drawing unit<input type="number" step="any" value={scale} onChange={e=>{setScale(e.target.value);setPage(0)}}/></label>{scan.preview?<><p className="muted">Scanned sheet · {scan.source?.width}×{scan.source?.height} px{scan.source?.dpi?" at "+scan.source.dpi+" dpi":", no dpi in the file"}{scan.work&&scan.work.factor>1?" · one unit is "+scan.work.factor+"×"+scan.work.factor+" source px":""}. Native units are working pixels.</p>
 {scan.paper_m_per_unit?<label>Drawing scale (sets the field above)<select aria-label="Drawing scale" value="" onChange={e=>{const r=Number(e.target.value);if(r>0){setScale(String(Number((scan.paper_m_per_unit!*r).toPrecision(12))));setPage(0)}}}><option value="">Choose 1:N…</option>{RATIOS.map(r=><option key={r} value={r}>1:{r}</option>)}</select></label>:null}
 <p className="muted">Check the scale against a printed dimension or room area with Measure: scans can be resized. Measurements are working values, never independent scale approval.</p></>:<p className="muted">INSUNITS {scan.insunits}. Measurements are working values, never independent scale approval.</p>}<label>Search candidates<input value={search} onChange={e=>{setSearch(e.target.value);setPage(0)}}/></label><label className="gap-inline-check"><input type="checkbox" checked={labelledOnly} onChange={e=>{setLabelledOnly(e.target.checked);setPage(0)}}/> Labelled candidates only</label>
 <label>Semantic candidate type<select aria-label="Semantic candidate type" value={semanticFilter} onChange={e=>{setSemanticFilter(e.target.value);setPage(0)}}><option value="all">All hypotheses</option><option value="room_text_candidate">Room text candidates</option><option value="access_text_candidate">Access text candidates</option><option value="mixed_text_candidate">Mixed / ambiguous</option><option value="area_only_candidate">Area text only</option><option value="unclassified">Unclassified</option></select></label><p className="muted">Lexical evidence, then single printed-area agreement at working scale. Not a probability or approved room.</p>
 <div className="gap-candidate-head"><b>Review candidates</b><span>{filtered.length.toLocaleString()}</span></div>
 <div role="group" aria-label="Review candidates" className="gap-candidate-list">
 {filtered.slice(page*20,page*20+20).map(f=><button type="button" key={f.id} aria-pressed={f.id===active} className={"gap-candidate "+(f.id===active?"selected":"")} onClick={()=>selectFace(f.id)}><strong>{displayName(f)}</strong><span>{f.layer} · {formatArea(f)}</span><small>{f.semantic_evidence?.kind.replaceAll("_"," ")??"unclassified"}{areaError(f)!==null?" · "+(areaError(f)!*100).toFixed(1)+"% area difference":""}</small>{notes[f.id]&&<small>Annotated · {notes[f.id].role}</small>}</button>)}
 {!filtered.length&&<p className="muted">No matching candidates in current filters.</p>}
 </div><div className="flex gap-1 items-center"><button disabled={page===0} onClick={()=>setPage(v=>v-1)}>Prev</button><small>{filtered.length?Math.min(page*20+1,filtered.length):0}–{Math.min((page+1)*20,filtered.length)} / {filtered.length}</small><button disabled={(page+1)*20>=filtered.length} onClick={()=>setPage(v=>v+1)}>Next</button></div>
 <p className="muted">{Object.keys(notes).length} annotated candidates. Faces are not verified rooms.</p>
 {selected&&<div className="gap-selected-detail" aria-label="Selected face details"><div className="eyebrow">SELECTED FACE · REVIEW REQUIRED</div><b>{displayName(selected)}</b><p className="muted">{selected.layer} · {formatArea(selected)} · {selected.source_line_ids.length} source refs</p><div className="flex gap-1 flex-wrap"><button onClick={fitSelected}>Fit selected face</button><button onClick={()=>setActive("")}>Clear selection</button></div>
 {areas.length>0&&<div className="gap-area-evidence"><b>Printed area evidence</b>{areas.map(l=><p key={l.handle}>{l.text}: {l.area_m2} m²{metric?" · geometric difference "+(((selected.native_area*n*n/l.area_m2!)-1)*100).toFixed(1)+"%":""}</p>)}<small>Text containment is only an association hypothesis. Area agreement does not approve a room.</small></div>}
 {selected.semantic_evidence&&<div className="gap-area-evidence"><b>Geometry dimensions</b><p>X extent: {(selected.semantic_evidence.x_span_native*(metric?n:1)).toFixed(3)} {metric?"m (working)":"native"}</p><p>Y extent: {(selected.semantic_evidence.y_span_native*(metric?n:1)).toFixed(3)} {metric?"m (working)":"native"}</p><small>Bounding extents, not verified clear dimensions.</small></div>}
 {related.length>0&&<div className="gap-area-evidence"><b>Alternatives sharing the same text anchor</b>{related.map(f=><button className="gap-candidate" key={f.id} onClick={()=>selectFace(f.id)}>{f.layer} · {formatArea(f)}{areaError(f)!==null?" · "+(areaError(f)!*100).toFixed(1)+"% difference":""}</button>)}<small>Same text handle, not merely the same name. Compare shapes before annotating.</small></div>}
 <label>Candidate role<select aria-label="Candidate role" value={a.role} onChange={e=>edit({role:e.target.value})}>{ROLES.map(r=><option key={r}>{r}</option>)}</select></label><label>Candidate name<input value={a.name} maxLength={120} onChange={e=>edit({name:e.target.value})}/></label><label>Review note<textarea value={a.notes} maxLength={1000} onChange={e=>edit({notes:e.target.value})}/></label><details><summary>Source evidence</summary><small>{selected.id}</small><p>{selectedLabels.map(l=>l.text).join(" / ")||"No text association"}</p><p className="muted">{selected.source_line_ids.join(", ")}</p></details></div>}
 <div className="divider"/><div className="eyebrow">REVISION PREPARATION</div><div className="gap-readiness"><p>{region?"✓":"○"} Select actual deck plan with Region</p><p>{metric?"✓":"○"} Declare working units</p><p>{scope.trim()?"✓":"○"} Name review scope</p><p>{annotatedInScope>0?"✓":"○"} Annotate relevant geometry ({annotatedInScope})</p><p>{request.trim()?"✓":"○"} Record actual change request</p><p className="danger">Engineering approval and real solver: not available</p></div><label>Deck / review scope<input value={scope} maxLength={200} onChange={e=>setScope(e.target.value)}/></label><label>Actual revision request (if available)<textarea value={request} maxLength={2000} onChange={e=>setRequest(e.target.value)}/></label><p className="muted">Locked pending review. Only a manually selected region filters candidates; a text anchor alone never defines the deck. Region filtering is bounding-box intersection, not engineering containment.</p></aside>
 </div><TakeoffPanel tk={tk}/><GapRules profile={profile} setProfile={setProfile} rules={rules} setRules={setRules} disabled={disabled||busy} face={selected?{id:selected.id,name:displayName(selected),metrics:{area_m2:metric?selected.native_area*n*n:null,x_span_m:metric&&selected.semantic_evidence?selected.semantic_evidence.x_span_native*n:null,y_span_m:metric&&selected.semantic_evidence?selected.semantic_evidence.y_span_native*n:null}}:null}/><GapLocks lines={scan.lines} locks={lineLocks} setLocks={setLineLocks} disabled={disabled||busy} onFocus={l=>{setFocus(extentOf(l.xy));setFitRequest(v=>v+1)}}/><GapRevision key={scan.review_id} reviewId={scan.review_id} selected={selected?{id:selected.id,name:displayName(selected)}:null} faces={revisionFaces} protectedIds={protectedIds} lineLocks={lineLocks} scale={metric?n:null} region={region} scope={scope} request={request} rules={rules} disabled={busy||disabled} onDraft={value=>{setMultiOverlay(null);setDraft(value?{key:draftKey,value}:null)}}/><GapMulti key={scan.review_id+"-multi"} reviewId={scan.review_id} faces={revisionFaces} protectedIds={protectedIds} lineLocks={lineLocks} scale={metric?n:null} region={region} scope={scope} request={request} rules={rules} disabled={busy||disabled} onOverlay={rows=>{setDraft(null);setMultiOverlay(rows.length?{key:draftKey,rows}:null)}}/><details className="gap-status"><summary>Entity inventory and extraction limitations</summary><p>{scan.scope}</p><small>Original SHA-256: {scan.original_sha256}</small><small>Inspection DXF SHA-256: {scan.sha256}</small><pre>{JSON.stringify(scan.entity_types,null,2)}</pre><pre>{JSON.stringify(scan.topology_stats,null,2)}</pre><pre>{JSON.stringify(scan.diagnostics,null,2)}</pre></details></>}
 </section>
}
