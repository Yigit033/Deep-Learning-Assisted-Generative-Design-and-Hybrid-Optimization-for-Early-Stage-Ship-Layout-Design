import {useState} from "react";
import {checkGapRules} from "./api";
export type Profile={vessel:string;type:string;flag:string;classification:string;notation:string;built:string;gt:string;service:string;source:string};
export const EMPTY_PROFILE:Profile={vessel:"",type:"",flag:"",classification:"",notation:"",built:"",gt:"",service:"",source:""};
export type Rule={id:string;face_id:string;kind:string;metric:string;limit:number;source:string;edition:string;clause:string;owner:string;applicability:string;basis:string;mandatory:boolean};
type Metrics={area_m2:number|null;x_span_m:number|null;y_span_m:number|null};
type Result={id:string;metric:string;limit:number;observed:number|null;status:string;reason:string;mandatory:boolean};
type Props={profile:Profile;setProfile:(p:Profile)=>void;rules:Rule[];setRules:(r:Rule[])=>void;face:{id:string;name:string;metrics:Metrics}|null;disabled:boolean};
const references=[
 {name:"DNV classification rules",url:"https://www.dnv.com/rules-standards/",scope:"Class notation, structural and system requirements. Applicable edition must be established."},
 {name:"IMO SOLAS II-2, regulations 9 and 13",url:"https://www.imo.org/en/ourwork/safety/pages/summaryofsolaschapterii-2-default.aspx",scope:"Fire containment and means of escape; geometry alone cannot establish compliance."},
 {name:"ILO MLC 2006, Standard A3.1 / A3.2",url:"https://normlex.ilo.org/dyn/nrmlx_en/f?p=NORMLEXPUB:91:0::NO::P91_SECTION:MLCA_AMEND_A3",scope:"Accommodation and catering; applicability and transitional provisions require review."},
 {name:"Norwegian Maritime Authority",url:"https://www.sdir.no/en/legislation/regulations/",scope:"Flag-state requirements, including relevant accommodation regulations if applicable."}
];
const fields:[keyof Profile,string][]=[["vessel","Vessel name"],["type","Vessel type"],["flag","Flag state"],["classification","Classification society"],["notation","Class notation"],["built","Construction / keel date"],["gt","Gross tonnage"],["service","Service / voyage area"],["source","Vessel profile evidence / certificate"]];
const initial={kind:"owner",metric:"min_area_m2",limit:"",source:"",edition:"",clause:"",owner:"",applicability:"unknown",basis:"",mandatory:true};
export function GapRules(p:Props){
 const [draft,setDraft]=useState(initial),[result,setResult]=useState<{key:string;rows:Result[]}|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const rules=p.rules.filter(r=>r.face_id===p.face?.id);
 const payload=p.face?{face_id:p.face.id,metrics:p.face.metrics,rules}:null;
 const key=JSON.stringify({payload,profile:p.profile});
 const rows=result?.key===key?result.rows:[];
 const limit=Number(draft.limit);
 const valid=!!p.face&&draft.limit.trim()!==""&&Number.isFinite(limit)&&limit>0&&limit<=1e12&&p.rules.length<50;
 function add(){
  if(!valid||!p.face)return;
  p.setRules([...p.rules,{...draft,id:crypto.randomUUID(),face_id:p.face.id,limit}]);setDraft(initial);setError("");
 }
 async function check(){
  if(!payload)return;setBusy(true);setError("");
  try{const r=await checkGapRules<{results:Result[]}>(payload);setResult({key,rows:r.results})}
  catch(e){setError(e instanceof Error?e.message:String(e))}
  finally{setBusy(false)}
 }
 return <section className="gap-rules-workspace" aria-label="Vessel profile and engineering rules">
 <div className="eyebrow">ENGINEERING BASIS · PRELIMINARY</div><h2>Vessel profile &amp; engineering rules</h2>
 <p className="muted">No rule is automatically applied by vessel name or classification society. Enter the actual certificate, edition, clause and applicability basis. Unknown requirements remain unresolved.</p>
 <div className="gap-rule-columns"><div className="studio-panel"><h2>Vessel profile</h2><div className="gap-profile-fields">{fields.map(([k,label])=><label key={k}>{label}<input maxLength={500} disabled={p.disabled} value={p.profile[k]} onChange={e=>p.setProfile({...p.profile,[k]:e.target.value})}/></label>)}</div><p className="muted">Declared information only; no certificate or applicability verification.</p></div>
 <div className="studio-panel"><h2>Reference register</h2>{references.map(r=><div className="gap-reference" key={r.name}><a href={r.url} target="_blank" rel="noreferrer">{r.name}</a><p>{r.scope}</p><small>Applicability unresolved · no encoded limit</small></div>)}</div></div>
 <div className="studio-panel"><h2>Selected geometry — rule register</h2>{p.face?<><p><b>{p.face.name}</b> · {p.face.id}</p><p className="muted">Observed candidate, not a verified compartment. X/Y spans are drawing-axis bounding extents, not clear widths.</p><div className="gap-profile-fields">
 <label>Rule source type<select aria-label="Rule source type" value={draft.kind} onChange={e=>setDraft({...draft,kind:e.target.value})}><option value="owner">Owner requirement</option><option value="project">Project engineering</option><option value="class">Classification</option><option value="statutory">Statutory</option></select></label>
 <label>Rule metric<select aria-label="Rule metric" value={draft.metric} onChange={e=>setDraft({...draft,metric:e.target.value})}><option value="min_area_m2">Minimum polygon area (m²)</option><option value="min_x_span_m">Minimum X extent (m)</option><option value="min_y_span_m">Minimum Y extent (m)</option></select></label>
 <label>Rule limit<input type="number" step="any" min="0" value={draft.limit} onChange={e=>setDraft({...draft,limit:e.target.value})}/></label>
 <label>Rule source / document<input maxLength={500} value={draft.source} onChange={e=>setDraft({...draft,source:e.target.value})}/></label>
 <label>Rule edition / revision<input maxLength={500} value={draft.edition} onChange={e=>setDraft({...draft,edition:e.target.value})}/></label>
 <label>Rule clause / requirement ID<input maxLength={500} value={draft.clause} onChange={e=>setDraft({...draft,clause:e.target.value})}/></label>
 <label>Rule owner / responsible reviewer<input maxLength={500} value={draft.owner} onChange={e=>setDraft({...draft,owner:e.target.value})}/></label>
 <label>Rule applicability<select aria-label="Rule applicability" value={draft.applicability} onChange={e=>setDraft({...draft,applicability:e.target.value})}><option value="unknown">Unknown</option><option value="applicable_declared">Declared applicable</option><option value="not_applicable_declared">Declared not applicable</option></select></label>
 <label>Applicability basis<input maxLength={500} value={draft.basis} onChange={e=>setDraft({...draft,basis:e.target.value})}/></label>
 <label className="gap-inline-check"><input type="checkbox" checked={draft.mandatory} onChange={e=>setDraft({...draft,mandatory:e.target.checked})}/> Mandatory requirement (declared)</label>
 </div><div className="flex gap-2 flex-wrap"><button disabled={!valid||p.disabled} onClick={add}>Add draft rule</button><button disabled={!rules.length||busy||p.disabled} onClick={()=>void check()}>Evaluate conditional checks</button></div>
 {rules.map(r=>{const row=rows.find(v=>v.id===r.id);return <div key={r.id} className="gap-reference"><b>{r.metric} ≥ {r.limit} · {r.kind}</b><p>{r.source||"Missing source"} · {r.edition||"Missing revision"} · {r.clause||"Missing clause"}</p><p>{row?row.status+" · "+(row.observed??"—"):"NOT_EVALUATED"} — {row?.reason??"Run conditional checks for current inputs."}</p><button disabled={p.disabled||busy} onClick={()=>p.setRules(p.rules.filter(x=>x.id!==r.id))}>Remove rule</button></div>})}
 {error&&<p role="alert" className="danger">{error}</p>}
 </>:<p>Select a face in the CAD workspace to register a target-specific rule.</p>}
 <p className="danger">Not evaluated: physical clearance, fire integrity, escape, structural strength, stability, equipment and actual regulatory compliance. No approval or solver admission.</p></div>
 </section>
}
