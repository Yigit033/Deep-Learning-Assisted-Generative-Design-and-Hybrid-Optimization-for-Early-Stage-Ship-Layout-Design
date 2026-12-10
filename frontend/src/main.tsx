import {useEffect,useLayoutEffect,useRef,useState} from "react";
import type {PointerEvent as RPointer} from "react";
import {createRoot} from "react-dom/client";
import type {Point,Polygon,Project,Ref,Summary,Job} from "./types";
import {terminal,isNetwork,followsDeck} from "./types";
import {bounds,rect,path,polygonAt,setPolygon,closed,checkProject,label,refKey} from "./geometry";
import * as api from "./api";
import "./style.css";
import {ProgramEditor} from "./ProgramEditor";
import {setRoomShape} from "./program";
import {CadImport} from "./CadImport";
import {GapReview} from "./GapReview";
import type {TakeoffReport} from "./GapTakeoff";
import {GenerationSettings} from "./GenerationSettings";
import {ResultWorkspace} from "./ResultWorkspace";
import {StudioBoundary} from "./StudioBoundary";
import {DEFAULT,validPreferences} from "./preferences";
import type {Preferences} from "./preferences";

const initialRef:Ref={kind:"boundary"};
type View=[number,number,number,number];
const fit=(p:Project):View=>{const [x,y,X,Y]=bounds(p.design.boundary.shell),pad=Math.max(1,(X-x)*.06);return [x-pad,-Y-pad,X-x+2*pad,Y-y+2*pad]};
type Layer={ref:Ref;g:Polygon;color:string};
function layers(p:Project):Layer[]{
  return [{ref:initialRef,g:p.design.boundary,color:"#7199b5"},
    ...Object.entries(p.requirements.zones).map(([name,g])=>({ref:{kind:"zone" as const,name},g,color:"#4a9f93"})),
    {ref:{kind:"corridor"},g:p.design.circulation,color:"#a3b5c9"},
    ...(p.corridor_segments||[]).map((g,index)=>({ref:{kind:"segment" as const,index},g,color:"#d1dce6"})),
    ...p.design.exclusions.map((g,index)=>({ref:{kind:"fixed" as const,index},g,color:"#cd9569"}))];
}
function download(p:Project){const u=URL.createObjectURL(new Blob([JSON.stringify(p,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=u;a.download="concept-project.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function App(){
  const [mode,setMode]=useState<"concept"|"gap">("concept");
  const [project,setProject]=useState<Project|null>(null),[history,setHistory]=useState<Project[]>([]),[future,setFuture]=useState<Project[]>([]);
  const [selection,select]=useState<Ref>(initialRef),[view,setView]=useState<View>([0,-20,50,30]),[snap,setSnap]=useState(true),[grid,setGrid]=useState(true);
  const [tool,setTool]=useState<"select"|"pan"|"point">("select"),[cursor,setCursor]=useState<Point>([0,0]);
  const [template,setTemplate]=useState("network24"),[connected,setConnected]=useState(false),[aiAvailable,setAiAvailable]=useState(false),[ai,setAi]=useState(false);
  const [seconds,setSeconds]=useState(10),[seed,setSeed]=useState(7),[strategy,setStrategy]=useState("robust");
  const [summary,setSummary]=useState<Summary|null>(null),[message,setMessage]=useState("Connecting to local engineering engine…"),[error,setError]=useState(false),[pending,setPending]=useState(false);
  const [jobs,setJobs]=useState<Job[]>([]),[jobId,setJobId]=useState<string|null>(null);
  const [prefs,setPrefs]=useState<Preferences>(()=>structuredClone(DEFAULT));
  const [pollError,setPollError]=useState(false);
  const [takeoffOrigin,setTakeoffOrigin]=useState<TakeoffReport|null>(null);
  const actionGate=useRef(false);
  const [coordinates,setCoordinates]=useState(""),[rectangle,setRectangle]=useState(["0","0","2","2"]),[newZone,setNewZone]=useState("zone-new");
  const svg=useRef<SVGSVGElement>(null),pan=useRef<{x:number;y:number;v:View}|null>(null);
  const job=jobs.find(j=>j.id===jobId),active=jobs.some(j=>!terminal.has(j.state));
  const notify=(s:string,e=false)=>{setMessage(s);setError(e)};
  const invalidate=()=>setSummary(null);
  function load(p:Project){setTakeoffOrigin(null);setProject(checkProject(p));setHistory([]);setFuture([]);select(initialRef);setView(fit(p));setStrategy("robust");setAi(false);invalidate()}
  function commit(p:Project,next:Ref=selection){if(project)setHistory(h=>[...h.slice(-39),project]);setFuture([]);setProject(p);select(next);invalidate()}
  function undo(){if(!project||!history.length)return;setFuture(f=>[project,...f]);setProject(history[history.length-1]);setHistory(h=>h.slice(0,-1));select(initialRef);invalidate()}
  function redo(){if(!project||!future.length)return;setHistory(h=>[...h,project]);setProject(future[0]);setFuture(f=>f.slice(1));select(initialRef);invalidate()}
  useEffect(()=>{let live=true;api.session().then(async s=>{if(!live)return;setAiAvailable(s.network_ai_available);setConnected(true);const p=await api.template("network24");if(live){load(p);notify("Draft loaded. Validate before generating.")}}).catch(e=>live&&notify(e.message,true));return()=>{live=false}},[]);
  useEffect(()=>{
    if(!connected)return;
    let live=true,timer:ReturnType<typeof setTimeout>|undefined,failed=false;
    async function poll(){
      let interval=5000;
      try{
        if(failed){const s=await api.session();if(!live)return;setAiAvailable(s.network_ai_available);if(!s.network_ai_available)setAi(false)}
        const r=await api.jobs();if(!live)return;
        setJobs(r.jobs);setPollError(false);failed=false;
        setJobId(id=>id&&r.jobs.some(j=>j.id===id)?id:r.jobs[0]?.id??null);
        if(r.jobs.some(j=>!terminal.has(j.state)))interval=1000;
      }catch{failed=true;interval=3000;if(live)setPollError(true)}
      finally{if(live)timer=setTimeout(poll,interval)}
    }
    void poll();return()=>{live=false;if(timer)clearTimeout(timer)}
  },[connected,jobId]);
  useLayoutEffect(()=>{if(!project)return;const g=polygonAt(project,selection);if(g){setCoordinates(g.shell.slice(0,-1).map(p=>p.join(", ")).join("\n"));const [x,y,X,Y]=bounds(g.shell);setRectangle([x,y,X-x,Y-y].map(String))}else if(selection.kind==="endpoint"){setCoordinates(project.design.access_points_m[selection.index!]?.join(", ")||"")}},[project,selection]);
  async function action(fn:()=>Promise<void>){if(actionGate.current)return;actionGate.current=true;setPending(true);try{await fn()}catch(e){notify(e instanceof Error?e.message:String(e),true)}finally{actionGate.current=false;setPending(false)}}
  const req=()=>{if(!project)throw Error("No project");return api.request(project,seconds,seed,strategy,ai,prefs)};
  function parsePoint(line:string):Point{const s=line.split(",").map(v=>v.trim());if(s.length!==2||s.some(v=>!v||!Number.isFinite(Number(v))))throw Error("Enter x, y in metres.");return [Number(s[0]),Number(s[1])]}
  async function updatePolygon(g:Polygon,r=selection){if(!project)return;const p=structuredClone(project);setPolygon(p,r,g);if(r.kind==="segment")p.design.circulation=await api.union(p.corridor_segments!);commit(p,r);notify("Geometry updated; engineering validation required.")}
  function applyCoordinates(){return action(async()=>{if(!project)return;if(selection.kind==="endpoint"){const p=structuredClone(project);p.design.access_points_m[selection.index!]=parsePoint(coordinates);commit(p);notify("Access point updated.");return}const old=polygonAt(project,selection);if(!old)throw Error("Select a geometry layer.");await updatePolygon({shell:closed(coordinates.trim().split(/\r?\n/).map(parsePoint)),holes:old.holes})})}
  function add(kind:"fixed"|"segment"|"zone"){return action(async()=>{if(!project)return;const p=structuredClone(project);const v=rectangle.map(Number);if(rectangle.some(x=>!x.trim()))throw Error("Complete rectangle values.");const g=rect(v[0],v[1],v[2],v[3]);let r:Ref;
    if(kind==="fixed"){r={kind,index:p.design.exclusions.length};p.design.exclusions.push(g)}
    else if(kind==="segment"){if(!p.corridor_segments)throw Error("Segments require a network project.");r={kind,index:p.corridor_segments.length};p.corridor_segments.push(g);p.design.circulation=await api.union(p.corridor_segments)}
    else{const name=newZone.trim();if(!name||Object.hasOwn(p.requirements.zones,name)||["__proto__","constructor","prototype"].includes(name))throw Error("Use a new unique zone name.");r={kind,name};p.requirements.zones[name]=g}
    commit(p,r);notify("Layer added. Validate the draft.")})}
  function remove(){return action(async()=>{if(!project)return;const p=structuredClone(project);switch(selection.kind){case "fixed":p.design.exclusions.splice(selection.index!,1);break;case "endpoint":p.design.access_points_m.splice(selection.index!,1);break;case "zone":if(Object.values(p.requirements.rooms).some(r=>r.zone===selection.name))throw Error("Zone is assigned to rooms; reassign before deleting.");delete p.requirements.zones[selection.name!];break;case "segment":p.corridor_segments!.splice(selection.index!,1);p.design.circulation=await api.union(p.corridor_segments!);break;default:throw Error("Required geometry cannot be deleted.")}
    commit(p,initialRef);notify("Layer removed.")})}
  function world(e:{clientX:number;clientY:number}):Point{const m=svg.current?.getScreenCTM();if(!m)return [0,0];const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(m.inverse());return [p.x,-p.y]}
  function move(e:RPointer<SVGSVGElement>){const p=world(e);setCursor(p);if(pan.current){const q=pan.current;const r=svg.current!.getBoundingClientRect();const scale=Math.max(q.v[2]/r.width,q.v[3]/r.height);setView([q.v[0]-(e.clientX-q.x)*scale,q.v[1]-(e.clientY-q.y)*scale,q.v[2],q.v[3]])}}
  function down(e:RPointer<SVGSVGElement>){if(pending)return;if(tool==="pan"||e.button===1){e.preventDefault();pan.current={x:e.clientX,y:e.clientY,v:view};e.currentTarget.setPointerCapture(e.pointerId);return}
    if(tool==="point"&&project){const [x,y]=world(e);const [ox,oy]=bounds(project.design.boundary.shell);const d=project.design.delta_m;const q:Point=snap?[ox+(Math.floor((x-ox)/d)+.5)*d,oy+(Math.floor((y-oy)/d)+.5)*d]:[Number(x.toFixed(4)),Number(y.toFixed(4))];const p=structuredClone(project);p.design.access_points_m.push(q);commit(p,{kind:"endpoint",index:p.design.access_points_m.length-1});notify("Access point added; validate corridor membership.")}}
  function zoom(f:number,point?:Point){setView(v=>{if(v[2]*f<.25||v[2]*f>10000)return v;const [x,y]=point?[point[0],-point[1]]:[v[0]+v[2]/2,v[1]+v[3]/2];return [x+(v[0]-x)*f,y+(v[1]-y)*f,v[2]*f,v[3]*f]})}
  // React's delegated wheel listener can be passive. Own wheel input only
  // while the pointer is over the drawing; leave the rest of the page scrollable.
  useEffect(()=>{
    const node=svg.current;if(!node)return;
    function wheel(e:WheelEvent){
      e.preventDefault();
      if(!e.deltaY||!Number.isFinite(e.deltaY))return;
      const pixels=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?node!.clientHeight:1);
      const factor=Math.exp(Math.max(-.35,Math.min(.35,pixels*.0015)));
      const matrix=node!.getScreenCTM();if(!matrix)return;
      const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());
      setView(v=>{
        const f=Math.max(.25/v[2],Math.min(10000/v[2],factor));
        return [point.x+(v[0]-point.x)*f,point.y+(v[1]-point.y)*f,v[2]*f,v[3]*f];
      });
    }
    node.addEventListener("wheel",wheel,{passive:false});
    return ()=>node.removeEventListener("wheel",wheel);
  },[]);
  const layerList=project?layers(project):[],selectedPoly=project?polygonAt(project,selection):undefined;
  const editableRect=selection.kind==="segment"||selection.kind==="corridor"&&project?.version==="concept-project-v1";
  const scale=view[2]/650,origin=project?bounds(project.design.boundary.shell):[0,0,0,0],d=project?.design.delta_m||.5;
  return <div className="shell">
    <header className="top"><div className="brand"><span className="mark">SD</span><div><b>SHIP DESIGN STUDIO</b><small>Engineering workspace / {mode==="concept"?"Concept geometry":"Existing vessel"}</small></div></div><div className="flex items-center gap-3"><span className="pill">{connected&&!pollError?"LOCAL ENGINE":"OFFLINE"}</span><span className="pill" title={aiAvailable?"Frozen network models available; enable Experimental AI for compatible jobs.":"Start the service with verified network checkpoints to enable AI."}>{connected&&!pollError?(aiAvailable?"AI AVAILABLE":"CLASSICAL ONLY"):"AI UNKNOWN"}</span>{mode==="concept"?<><button disabled={!project||pending} onClick={()=>project&&download(project)}>Save JSON</button><button className="primary" disabled={!connected||pollError||pending||!project} onClick={()=>action(async()=>{setSummary(await api.validate(req()));notify("Engineering input validated.")})}>Validate geometry</button></>:<span className="pill">REVIEW ONLY</span>}</div></header>
    <div className="modebar" role="group" aria-label="Studio working mode"><button className={mode==="concept"?"pressed":""} aria-pressed={mode==="concept"} disabled={pending} onClick={()=>setMode("concept")}>Concept design</button><button className={mode==="gap"?"pressed":""} aria-pressed={mode==="gap"} disabled={pending||!connected} onClick={()=>setMode("gap")}>Existing GAP</button><span className="muted">{mode==="concept"?"Create new concept arrangements":"Inspect original CAD · trace a deck into a new concept project"}</span></div>
    <div className="mode-content" hidden={mode!=="gap"}><GapReview disabled={pending||!connected} visible={mode==="gap"} onProject={(p,r)=>{try{load(p);setTakeoffOrigin(r);setMode("concept");window.scrollTo({top:0});notify(`Concept project created from the ${r.deck} takeoff: ${r.rooms.length} rooms on a ${r.grid.delta_m} m grid. Validate before generating.`)}catch(e){notify(e instanceof Error?e.message:String(e),true)}}}/></div>
    <div className="mode-content" hidden={mode!=="concept"}>
    {takeoffOrigin&&<div className="provenance" role="note" aria-label="Project provenance"><div><div className="eyebrow">FROM DRAWING TAKEOFF · NOT ENGINEERING-APPROVED</div><b>{takeoffOrigin.deck}</b><span> · drawing SHA-256 {takeoffOrigin.source_sha256.slice(0,12)}… · {takeoffOrigin.rooms.length} rooms · {takeoffOrigin.grid.delta_m} m grid · program fills {(takeoffOrigin.program_fill_ratio*100).toFixed(0)}% of usable grid · area tolerance {takeoffOrigin.settings.area_tolerance}</span>{takeoffOrigin.warnings.length>0&&<ul>{takeoffOrigin.warnings.map(w=><li key={w}>{w}</li>)}</ul>}<small>Rooms keep their traced areas less the declared tolerance; relations are the as-built neighbours. Walls, doors, fire, escape, stability and class rules are not evaluated.</small></div><button onClick={()=>setTakeoffOrigin(null)}>Dismiss</button></div>}
    <nav className="studio-nav" aria-label="Engineering workflow"><a href="#geometry-workspace">01 Geometry</a><a href="#cad-import">02 CAD import</a><a href="#room-program">03 Room program</a><a href="#generation">04 Generate</a>{job?.state==="SUCCEEDED"&&<a href="#computed-results">05 Results</a>}</nav>
    <div id="geometry-workspace" className="workspace">
      <aside className="sidebar"><div className="eyebrow">PROJECT</div><h2>{project?.design.id||"No project"}</h2><div className="flex gap-2"><select aria-label="Template" value={template} onChange={e=>setTemplate(e.target.value)}><option value="concept10">10-room deck</option><option value="network24">24-room network</option><option value="network32">32-room network</option></select><button disabled={pending||!connected} onClick={()=>action(async()=>{load(await api.template(template));notify("Template loaded.")})}>Load</button></div>
      <label className="import">Import project JSON<input type="file" accept=".json,application/json" disabled={pending} onChange={e=>{const f=e.target.files?.[0];if(f)void action(async()=>{if(f.size>512*1024)throw Error("File exceeds 512 KiB.");load(checkProject(JSON.parse(await f.text())));notify("Project imported; validate before use.")});e.target.value=""}}/></label>
      <div className="divider"/><div className="eyebrow">GEOMETRY LAYERS</div>
      {layerList.map(({ref,color})=><button key={refKey(ref)} className={"layer "+(refKey(ref)===refKey(selection)?"selected":"")} onClick={()=>select(ref)} disabled={pending}><span style={{background:color}} className="swatch"/>{label(ref)}</button>)}
      {project?.design.access_points_m.map((_,index)=><button key={"e"+index} className={"layer "+(selection.kind==="endpoint"&&selection.index===index?"selected":"")} disabled={pending} onClick={()=>select({kind:"endpoint",index})}><span className="swatch green"/>Access point {index+1}</button>)}
      <div className="divider"/><div className="eyebrow">ROOM PROGRAM</div><p>{project?.design.rooms.length??0} compartments</p>
      {project&&isNetwork(project)&&<div className="roomshape" role="group" aria-label="Room shape"><span className="muted">Room shape</span><div className="flex gap-1"><button className={followsDeck(project)?"":"pressed"} aria-pressed={!followsDeck(project)} disabled={pending} onClick={()=>{commit(setRoomShape(project,false));setAi(false);notify("Rooms are whole rectangles. Validate before generating.")}}>Rectangles</button><button className={followsDeck(project)?"pressed":""} aria-pressed={followsDeck(project)} disabled={pending} onClick={()=>{commit(setRoomShape(project,true));setAi(false);notify("Rooms now follow the deck: rectangles are clipped by the hull and fixed spaces. Review maximum area and minimum fill per room, then validate.")}}>Follow the deck</button></div><small className="muted">{followsDeck(project)?"Clipped by the hull and fixed spaces; area is what remains.":"Every room is a whole grid rectangle."}</small></div>}<a className="programlink" href="#cad-import">Import CAD geometry ↓</a><a className="programlink" href="#room-program">Edit program &amp; relationships ↓</a><a className="programlink" href="#generation">Optimization &amp; results ↓</a></aside>
      <main className="drawing"><div className="canvasbar"><div><b>DECK / PLAN</b><small>Metric coordinates · declared concept geometry</small></div><div className="flex flex-wrap gap-1"><button disabled={pending} className={tool==="select"?"pressed":""} onClick={()=>setTool("select")}>Select</button><button disabled={pending} className={tool==="pan"?"pressed":""} onClick={()=>setTool("pan")}>Pan</button><button disabled={pending} className={tool==="point"?"pressed":""} onClick={()=>setTool("point")}>+ Access</button><button onClick={()=>zoom(.8)} aria-label="Zoom in">+</button><button onClick={()=>zoom(1.25)} aria-label="Zoom out">−</button><button onClick={()=>project&&setView(fit(project))}>Fit</button></div></div>
      <svg aria-label="Metric deck editor" className={"deck "+tool} ref={svg} viewBox={view.join(" ")} onPointerDown={down} onPointerMove={move} onPointerUp={()=>pan.current=null} onPointerCancel={()=>pan.current=null}>
        <defs><pattern id="minor" x={origin[0]} y={-origin[1]} width={d} height={d} patternUnits="userSpaceOnUse"><path d={"M "+d+" 0 L 0 0 0 "+d} fill="none" stroke="#344556" strokeWidth={scale*.45}/></pattern></defs>
        {grid&&<rect x={view[0]} y={view[1]} width={view[2]} height={view[3]} fill="url(#minor)" pointerEvents="none"/>}
        {layerList.map(({ref,g,color})=><path key={refKey(ref)} data-layer={refKey(ref)} d={path(g)} fillRule="evenodd" fill={ref.kind==="segment"?"none":color} fillOpacity={ref.kind==="boundary"?.09:ref.kind==="zone"?.13:.33} stroke={color} strokeWidth={scale*(refKey(ref)===refKey(selection)?2:1)} strokeDasharray={ref.kind==="zone"?scale*5+" "+scale*3:undefined} onClick={e=>{if(tool==="select"&&!pending){e.stopPropagation();select(ref)}}}/>)}
        {selectedPoly&&<g pointerEvents="none">{selectedPoly.shell.slice(0,-1).map(([x,y],i)=><circle key={i} cx={x} cy={-y} r={scale*3} fill="#d7e6f2" stroke="#111b27" strokeWidth={scale}/>)}</g>}
        {project?.design.access_points_m.map(([x,y],i)=><circle key={i} cx={x} cy={-y} r={scale*4} fill="#81d9b8" stroke={selection.kind==="endpoint"&&selection.index===i?"white":"#152432"} strokeWidth={scale*1.5} onClick={()=>tool==="select"&&!pending&&select({kind:"endpoint",index:i})}/>)}
      </svg><div className="canvasfoot"><span>X {cursor[0].toFixed(2)} m / Y {cursor[1].toFixed(2)} m</span><span>Grid {d} m</span><label><input type="checkbox" checked={grid} onChange={e=>setGrid(e.target.checked)}/> Grid</label><label><input type="checkbox" checked={snap} onChange={e=>setSnap(e.target.checked)}/> Access snap</label><button disabled={!history.length||pending} onClick={undo}>Undo</button><button disabled={!future.length||pending} onClick={redo}>Redo</button></div>
      <div className={"notice "+(error?"danger":"")} role="status">{message}</div></main>
      <aside className="inspector"><div className="eyebrow">INSPECTOR</div><h2>{label(selection)}</h2>
      {selection.kind==="corridor"&&project&&isNetwork(project)?<p>Network union is derived from its segments. Select a segment to edit it.</p>:editableRect?<><p className="muted">Rectangular corridor · metres</p><div className="fields">{["X","Y","Width","Height"].map((n,i)=><label key={n}>{n}<input type="number" step={d} value={rectangle[i]} onChange={e=>setRectangle(v=>v.map((x,j)=>j===i?e.target.value:x))}/></label>)}</div><button disabled={pending||!project} onClick={()=>action(async()=>{if(rectangle.some(x=>!x.trim()))throw Error("Complete rectangle values.");const v=rectangle.map(Number);await updatePolygon(rect(v[0],v[1],v[2],v[3]))})}>Apply rectangle</button></>:<><label htmlFor="vertices">{selection.kind==="endpoint"?"Position x, y (m)":"Outer vertices x, y (m)"}</label><textarea id="vertices" value={coordinates} onChange={e=>setCoordinates(e.target.value)} rows={7} spellCheck={false}/><p className="muted">{selection.kind==="endpoint"?"Enter exact coordinates.":"One vertex per line. Ring closure automatic; existing holes preserved."}</p><button disabled={pending||!project} onClick={applyCoordinates}>Apply coordinates</button></>}
      {["fixed","zone","segment","endpoint"].includes(selection.kind)&&<button disabled={pending} className="delete" onClick={remove}>Remove selected layer</button>}
      <div className="divider"/><div className="eyebrow">ADD RECTANGULAR GEOMETRY</div><div className="fields">{["X","Y","Width","Height"].map((n,i)=><label key={n}>{n}<input aria-label={"New "+n} type="number" step={d} value={rectangle[i]} onChange={e=>setRectangle(v=>v.map((x,j)=>j===i?e.target.value:x))}/></label>)}</div><div className="flex gap-2 flex-wrap"><button disabled={pending||!project} onClick={()=>add("fixed")}>+ Obstacle</button><button disabled={pending||!project?.corridor_segments} onClick={()=>add("segment")}>+ Corridor</button></div><label>Zone name<input value={newZone} onChange={e=>setNewZone(e.target.value)}/></label><button disabled={pending||!project} onClick={()=>add("zone")}>+ Zone</button>
      <div className="divider"/><div className="eyebrow">VALIDATION</div>{summary?<dl><dt>Status</dt><dd className="ok">Validated input</dd><dt>Grid cells</dt><dd>{summary.grid_cells.toLocaleString()}</dd><dt>Usable area</dt><dd>{summary.usable_area_m2.toFixed(2)} m²</dd><dt>Rooms</dt><dd>{summary.room_count}</dd></dl>:<p className="muted">Draft not validated. The Python engine checks containment, topology and project requirements.</p>}<p className="muted">Not class certification or verified real-vessel geometry.</p></aside>
    </div>
    {project&&<CadImport project={project} disabled={pending} onApply={p=>{commit(p,initialRef);setView(fit(p));notify("CAD geometry applied as draft; validate all geometry and requirements before generation.")}}/>}
    {project&&<ProgramEditor project={project} disabled={pending} commit={p=>{commit(p);notify("Engineering requirements updated; validation required.")}} undo={undo} redo={redo} canUndo={history.length>0} canRedo={future.length>0}/>}
    <section id="generation" className="jobs"><div className="flex justify-between items-center"><div><div className="eyebrow">GENERATION</div><h2>Optimization & outputs</h2></div><span className="pill">{active?"COMPUTING":"IDLE"}</span></div><div className="runbar"><label>Strategy<select aria-label="Strategy" disabled={pending} value={strategy} onChange={e=>{setStrategy(e.target.value);if(e.target.value==="nsga2")setAi(false);invalidate()}}><option value="robust">Robust: exact packing + repair (recommended)</option><option value="legacy">Legacy portfolio</option><option value="repair" disabled={!project||!isNetwork(project)}>Neighborhood repair</option><option value="nsga2">NSGA-II</option></select></label><label>Search seconds<input disabled={pending} type="number" min={1} max={120} value={seconds} onChange={e=>{setSeconds(Number(e.target.value));invalidate()}}/></label><label>Seed<input disabled={pending} type="number" value={seed} onChange={e=>{setSeed(Number(e.target.value));invalidate()}}/></label><label className="check"><input type="checkbox" disabled={pending||!aiAvailable||project?.version!=="concept-project-v2"||strategy==="nsga2"} title={project&&followsDeck(project)?"The learned model was trained on whole rectangular rooms; it is off for rooms that follow the deck.":undefined} checked={ai} onChange={e=>{setAi(e.target.checked);invalidate()}}/>Experimental AI</label><button className="primary" disabled={pending||active||pollError||!project||!connected||!validPreferences(prefs)} onClick={()=>action(async()=>{const r=await api.submit(req());setJobs(j=>[r,...j]);setJobId(r.id);notify("Calculation submitted.")})}>Generate alternatives</button></div>
    <GenerationSettings prefs={prefs} setPrefs={p=>{setPrefs(p);invalidate()}} disabled={pending} aiAvailable={aiAvailable} ai={ai} strategy={strategy} network={!!project&&isNetwork(project)}/>
    {pollError&&<p role="alert" className="danger">Job status connection interrupted; results may be stale. Generation disabled until connection recovers.</p>}
    <div className="jobgrid"><div>{jobs.length===0?<p>No calculations yet.</p>:jobs.slice(0,8).map(j=><button key={j.id} className={"jobrow "+(j.id===jobId?"selected":"")} onClick={()=>setJobId(j.id)}>{j.id.slice(0,8)} · {j.project.room_count} rooms <span>{j.state}</span></button>)}</div><div>{job&&<><b>{job.state}</b><p className="muted">{job.use_ai?"AI requested":"Classical"} · {job.strategy} · {job.search_budget_s??"—"} s search budget{job.started_at?" · "+new Date(job.started_at*1000).toLocaleTimeString():""}</p>{!terminal.has(job.state)&&<p>Calculation in progress. Published results appear after independent checks; no estimated percentage.</p>}{!terminal.has(job.state)&&<button disabled={pending} onClick={()=>action(async()=>{await api.cancel(job.id);notify("Cancellation requested.")})}>Cancel</button>}{job.error&&<p className="danger">{job.error}</p>}{job.result&&<><p>{job.result.status} · {job.result.design_count} Pareto designs · HV {job.result.hypervolume.toFixed(4)} · {job.result.successful_ai_calls} AI calls</p><a className="programlink" href="#computed-results">Open computed design viewer ↓</a><div className="files">{job.result.files.map(n=><a key={n} href={"/api/v1/jobs/"+job.id+"/files/"+encodeURIComponent(n)} download={n}>{n}</a>)}</div></>}</>}</div></div></section>
    {job?.state==="SUCCEEDED"&&job.result&&<ResultWorkspace key={job.id} job={job}/>}
    </div>
    <footer>{mode==="gap"?"Existing CAD · review only · local workspace":"Single-deck concept design · metres · fixed circulation · experimental AI · local workspace"}</footer>
  </div>
}
createRoot(document.getElementById("root")!).render(<StudioBoundary><App/></StudioBoundary>);
