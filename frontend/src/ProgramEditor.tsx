import {useLayoutEffect,useState} from "react";
import type {Project} from "./types";
import {followsDeck} from "./types";
import {capacity,roomDraft,saveRoom,incident,deleteRoom,pairValue,savePair,programStats} from "./program";
import type {RoomDraft,Pair,Adjacency} from "./program";
type Props={project:Project;disabled:boolean;commit:(p:Project)=>void;undo:()=>void;redo:()=>void;canUndo:boolean;canRedo:boolean};
const err=(e:unknown)=>e instanceof Error?e.message:String(e);
function RoomForm({project,id,disabled,onSave,onDelete}:{project:Project;id:string|null;disabled:boolean;onSave:(p:Project,id:string)=>void;onDelete:(p:Project)=>void}){
  const [draft,setDraft]=useState<RoomDraft>(()=>roomDraft(project,id)),[error,setError]=useState("");
  useLayoutEffect(()=>{setDraft(roomDraft(project,id));setError("")},[project,id]);
  const field=(k:keyof RoomDraft,v:string)=>setDraft(d=>({...d,[k]:v}));
  const submit=()=>{try{const q=saveRoom(project,id,draft);onSave(q,draft.id.trim());setError("")}catch(e){setError(err(e))}};
  const counts=id?incident(project,id):null;
  return <section className="programform" aria-label="Room requirements">
    <div className="eyebrow">{id?"COMPARTMENT REQUIREMENTS":"NEW COMPARTMENT"}</div><h2>{id??"Define new room"}</h2>
    <fieldset disabled={disabled}>
      <label>Room ID<input value={draft.id} onChange={e=>field("id",e.target.value)}/></label>
      <div className="fields"><label>Minimum area (m²)<input type="number" min="0" step="any" value={draft.area} onChange={e=>field("area",e.target.value)}/></label>
      <label>Functional zone<select aria-label="Functional zone" value={draft.zone} onChange={e=>field("zone",e.target.value)}><option value="">Unrestricted</option>{Object.keys(project.requirements.zones).sort().map(z=><option key={z}>{z}</option>)}</select></label>
      <label>Minimum side (m)<input type="number" step="any" value={draft.side} onChange={e=>field("side",e.target.value)}/></label>
      <label>Minimum wall contact (m)<input type="number" step="any" value={draft.contact} onChange={e=>field("contact",e.target.value)}/></label></div>
      <label>Maximum corridor path (m)<input type="number" step="any" value={draft.path} onChange={e=>field("path",e.target.value)}/></label>
      {followsDeck(project)&&<><div className="fields"><label>Maximum area (m²)<input type="number" min="0" step="any" value={draft.maxArea} onChange={e=>field("maxArea",e.target.value)}/></label>
      <label>Minimum fill<input type="number" min=".3" max="1" step=".05" value={draft.fill} onChange={e=>field("fill",e.target.value)}/></label></div>
      <p className="muted">The room follows the deck: its rectangle is clipped by the hull and fixed spaces, and its area is what remains. Minimum fill is the least share of the rectangle that must remain (1 keeps a whole rectangle).</p></>}
      <label>{followsDeck(project)?"Allowed rectangles before clipping — width, height (m)":"Allowed shapes — width, height (m)"}<textarea rows={4} value={draft.shapes} onChange={e=>field("shapes",e.target.value)} spellCheck={false}/></label>
      <p className="muted">One rectangle per line, 1–16 shapes. Grid: {project.design.delta_m} m. Rotation is not implicit; add the swapped pair if permitted. These are design requirements, not statutory minima.</p>
      {error&&<p className="danger" role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2"><button className="primary" onClick={submit}>{id?"Apply room changes":"Create compartment"}</button>
      {id&&<button className="delete" disabled={project.design.rooms.length<=1} onClick={()=>{if(!window.confirm("Remove "+id+" and its "+counts!.weighted+" weighted, "+counts!.required+" required and "+counts!.forbidden+" forbidden relations? Undo is available."))return;try{onDelete(deleteRoom(project,id))}catch(e){setError(err(e))}}}>Remove compartment</button>}</div>
    </fieldset>
  </section>
}
function PairForm({project,pair,disabled,commit}:{project:Project;pair:Pair;disabled:boolean;commit:(p:Project)=>void}){
  const v=pairValue(project,pair),[weight,setWeight]=useState(String(v.weight)),[adj,setAdj]=useState<Adjacency>(v.adjacency),[error,setError]=useState("");
  useLayoutEffect(()=>{setWeight(String(v.weight));setAdj(v.adjacency);setError("")},[project,pair[0],pair[1]]);
  return <section className="programform" aria-label="Relationship requirements"><div className="eyebrow">PAIR INSPECTOR</div><h2>{pair.join(" ↔ ")}</h2>
    <fieldset disabled={disabled}><label>Relationship weight<input type="number" min="0" step="1" value={weight} onChange={e=>setWeight(e.target.value)}/></label>
    <p className="muted">0 = no weighted distance preference. Higher integers give a larger contribution to the weighted corridor-path objective.</p>
    <label>Adjacency constraint<select aria-label="Adjacency constraint" value={adj} onChange={e=>setAdj(e.target.value as Adjacency)}><option value="none">Unrestricted</option><option value="required">Required shared wall</option><option value="forbidden">Forbidden shared wall</option></select></label>
    <p className="muted">A hard shared-wall constraint is independent of the soft distance weight. Contact does not imply a direct door.</p>
    {v.conflict&&<p className="danger">Imported pair contains contradictory constraints. Apply a single rule to resolve it.</p>}
    {error&&<p className="danger" role="alert">{error}</p>}
    <button className="primary" onClick={()=>{try{commit(savePair(project,pair,weight,adj));setError("")}catch(e){setError(err(e))}}}>Apply relationship</button></fieldset></section>
}
export function ProgramEditor({project,disabled,commit,undo,redo,canUndo,canRedo}:Props){
  const [tab,setTab]=useState<"rooms"|"matrix">("rooms"),[roomId,setRoomId]=useState<string|null>(project.design.rooms[0]?.id??null),[pair,setPair]=useState<Pair|null>(null),[query,setQuery]=useState("");
  const ids=project.design.rooms.map(r=>r.id),selected=roomId!==null&&!ids.includes(roomId)?ids[0]??null:roomId;
  const chosen:Pair|null=pair&&pair[0]!==pair[1]&&pair.every(id=>ids.includes(id))?pair:ids.length>=2?[ids[0],ids[1]]:null;
  const s=programStats(project),filtered=project.design.rooms.filter(r=>r.id.toLowerCase().includes(query.toLowerCase())||(project.requirements.rooms[r.id]?.zone??"").toLowerCase().includes(query.toLowerCase()));
  return <section id="room-program" className="program">
    <div className="programhead"><div><div className="eyebrow">ENGINEERING REQUIREMENTS</div><h2>Compartment & relationship designer</h2><p className="muted">Define the program the optimizer must satisfy. Changes are saved to the same project draft and invalidate previous validation.</p></div>
      <div className="flex gap-2 flex-wrap"><button disabled={disabled||!canUndo} onClick={undo}>Undo program</button><button disabled={disabled||!canRedo} onClick={redo}>Redo program</button></div></div>
    <div className="programstats"><div><small>Compartments</small><b>{s.rooms} / {capacity(project)}</b></div><div><small>Minimum program area</small><b>{s.minArea.toFixed(2)} m²</b></div><div><small>Weighted pairs</small><b>{s.weighted}</b></div><div><small>Required / forbidden</small><b>{s.required} / {s.forbidden}</b></div></div>
    <div className="programtabs"><button className={tab==="rooms"?"pressed":""} onClick={()=>setTab("rooms")} disabled={disabled}>Compartment program</button><button className={tab==="matrix"?"pressed":""} onClick={()=>setTab("matrix")} disabled={disabled}>Relationship matrix</button></div>
    {tab==="rooms"?<div className="programgrid"><div className="programtable"><div className="tablebar"><input aria-label="Filter compartments" placeholder="Search room or zone" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={disabled||s.rooms>=capacity(project)} onClick={()=>setRoomId(null)}>+ Add compartment</button></div>
      <div className="tablescroll"><table><thead><tr><th>Compartment</th><th>Min. area m²</th><th>Shapes</th><th>Zone</th></tr></thead><tbody>{filtered.map(r=><tr key={r.id} className={selected===r.id?"active-row":""}><td><button disabled={disabled} onClick={()=>setRoomId(r.id)}>{r.id}</button></td><td>{r.min_area_m2}</td><td>{r.shapes_m.length}</td><td>{project.requirements.rooms[r.id]?.zone??"Unrestricted"}</td></tr>)}</tbody></table></div>
      <p className="muted">Minimum program area is a demand total, not a proof that the rooms fit. Apply changes before switching selection; unapplied form drafts are not saved.</p></div>
      <RoomForm project={project} id={selected} disabled={disabled} onSave={(p,id)=>{commit(p);setRoomId(id)}} onDelete={p=>{commit(p);setRoomId(p.design.rooms[0]?.id??null)}}/></div>:<div className="programgrid"><div className="programtable"><div className="matrixlegend"><span>Number = soft weight</span><span className="hard-required">R = required</span><span className="hard-forbidden">F = forbidden</span></div><div className="tablescroll matrixscroll"><table className="matrix"><thead><tr><th>Room</th>{ids.map(id=><th key={id} title={id}>{id}</th>)}</tr></thead><tbody>{ids.map((a,i)=><tr key={a}><th scope="row">{a}</th>{ids.map((b,j)=>{
        if(i===j)return <td key={b} className="diagonal">—</td>;
        const pv=pairValue(project,[a,b]),isSelected=chosen&&chosen.includes(a)&&chosen.includes(b);
        return <td key={b}><button disabled={disabled} aria-label={"Pair "+a+" / "+b} title={a+" ↔ "+b+" · "+pv.adjacency} className={"matrixcell "+(pv.conflict?"conflict":pv.adjacency==="required"?"hard-required":pv.adjacency==="forbidden"?"hard-forbidden":pv.weight>0?"weighted":"")+(isSelected?" selected":"")} onClick={()=>setPair([a,b])}>{pv.weight}{pv.conflict?" !":pv.adjacency==="required"?" R":pv.adjacency==="forbidden"?" F":""}</button></td>})}</tr>)}</tbody></table></div><p className="muted">Symmetric pairs share one stored relationship. Select either cell to edit. Diagonal pairs are disabled.</p></div>
      {chosen?<PairForm project={project} pair={chosen} disabled={disabled} commit={commit}/>:<section className="programform"><p>At least two compartments are needed to define relationships.</p></section>}</div>}
  </section>
}
