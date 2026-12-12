import {useEffect,useMemo,useRef,useState} from "react";
import type {ReactNode} from "react";
import type {Point,Polygon,Project} from "./types";
import * as api from "./api";
import {extentOf,type Bounds,type Mark,type Pick} from "./CadViewport";

// Deck takeoff: trace one deck of an existing drawing (rooms by click, corridors,
// fixed spaces and access by hand), then let the engine turn the tracing into a
// new concept project. Geometry stays in native drawing units until the server
// converts it; the server re-reads its own copy of the reviewed drawing.

type Label={handle:string;text:string;xy:Point;area_m2?:number|null};
type Method="enclosed_region"|"wall_rectangle"|"snapped_box"|"drawn_box"|"traced_outline";
type Proposal={polygon:Point[];rect:Bounds;method:Method;area_m2:number;support:{right:number;left:number;top:number;bottom:number};min_support:number;line_ids:string[];printed_area_labels:{handle:string;text:string;area_m2:number}[];status:string};
type Room={key:number;name:string;polygon:Point[];printed:number|null;partOf:number|null;source:string;areaM2:number};
type Corridor={key:number;name:string;rect:Bounds};
type Fixed={key:number;name:string;ring:Point[]};
type Access={key:number;name:string;xy:Point};
type Mode=""|"room"|"box"|"trace"|"corridor"|"fixed"|"access"|"outline"|"outlineTrace";
export type TakeoffReport={schema:string;source_sha256:string;deck:string;grid:{delta_m:number;width:number;height:number;cells:number};areas_m2:{traced_rooms:number;envelope:number;wall_strips_absorbed:number;usable_grid:number;lost_to_grid:number;program_minimum:number};program_fill_ratio:number;scale:{meters_per_unit:number;basis:string;printed_area_check:null|{rooms:number;median_traced_to_printed:number;max_relative_difference:number}};source_vertex_check:null|{traced_vertices:number;on_source_vertices:number;tolerance_m:number};corridors:{id:string;max_shift_m:number}[];access:{id:string;name:string;shift_m:number}[];rooms:{id:string;name:string;merged:string[];traced_area_m2:number;printed_area_m2:number|null;program_min_area_m2:number;program_max_area_m2?:number;allowed_shapes:number;as_built_fill?:number}[];room_geometry?:{kind:"hull_clipped";min_fill:number;cut_cells:number};relations_from_as_built:number;warnings:string[];settings:Settings;engineering_approved:false;scope:string};
type Settings={delta_m:number;wall_gap_m:number;min_side_m:number;min_door_m:number;corridor_min_width_m:number;area_tolerance:number;area_slack:number;max_aspect:number;max_corridor_path_m:number;min_fill:number};
type Takeoff={schema:"deck-takeoff-v1";source_sha256:string;deck:string;meters_per_unit:number;scale_basis:string;outline:Point[];corridors:{id:string;rect:Bounds}[];fixed:{id:string;name:string;polygon:Point[]}[];rooms:{id:string;name:string;polygon:Point[];printed_area_m2:number|null;part_of:string|null}[];access:{id:string;name:string;xy:Point}[];settings:Settings};

export const GRIDS=[1,.5,.25,.125,.0625];
// Mirrors ship_layout.takeoff.SETTINGS, except area_tolerance: traced rooms
// usually fill their envelope exactly and outward corridor snapping takes up
// to one grid row, so a small allowance is the practical starting point.
const DEFAULTS:Settings={delta_m:.25,wall_gap_m:.3,min_side_m:1.5,min_door_m:.7,corridor_min_width_m:.8,area_tolerance:.05,area_slack:.3,max_aspect:3,max_corridor_path_m:100,min_fill:.7};
const FIELDS:[keyof Settings,string,string,number,number][]=[
 ["area_tolerance","Area tolerance","Program area = traced area × (1 − tolerance). Rooms follow the deck, so hull curvature costs little; corridor snapping and the grid still take some area.",0,.5],
 ["wall_gap_m","Wall gap (m)","Widest wall or partition absorbed between traced spaces.",0,1],
 ["min_side_m","Minimum room side (m)","Shortest room side the solver may propose.",.3,20],
 ["min_door_m","Minimum door contact (m)","Room wall run that must face the corridor.",.1,5],
 ["corridor_min_width_m","Corridor clear width (m)","Declared minimum; snapped corridors narrower than this are refused.",.3,10],
 ["area_slack","Area slack","Allowed room area above the program area.",0,2],
 ["max_aspect","Maximum aspect","Longest / shortest room side.",1,10],
 ["max_corridor_path_m","Corridor path limit (m)","Corridor walk from an access point to a door.",1,10000],
 ["min_fill","Minimum fill","Least share of a room's grid rectangle that must remain on the deck after the hull and fixed spaces clip it; 1 keeps whole rectangles.",.3,1],
];
const ID=/^[A-Za-z0-9][A-Za-z0-9 _.()+-]{0,39}$/;
const rectRing=(b:Bounds):Point[]=>[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]],[b[0],b[1]]];
const area=(r:Point[])=>{let a=0;for(let i=0;i+1<r.length;i++)a+=r[i][0]*r[i+1][1]-r[i+1][0]*r[i][1];return Math.abs(a)/2};
function inside(q:Point,r:Point[]){let hit=false;for(let i=0,j=r.length-1;i<r.length;j=i++){const a=r[i],b=r[j];if((a[1]>q[1])!==(b[1]>q[1])&&q[0]<(b[0]-a[0])*(q[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit}return hit}
function closed(r:Point[]):Point[]{const a=r[0],b=r[r.length-1];return a&&b&&a[0]===b[0]&&a[1]===b[1]?r:[...r,a]}
// Readable engine ids from names (accents folded to ASCII: "Kaptan kamarası" →
// "Kaptan kamarasi"), unique across every traced kind.
function ids(names:string[],fallback:string,taken:Set<string>){
 return names.map((n,i)=>{let base=n.replace(/ı/g,"i").replace(/İ/g,"I").replace(/ß/g,"ss").normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/[^A-Za-z0-9 _.()+-]+/g," ").replace(/\s+/g," ").trim().replace(/^[^A-Za-z0-9]+/,"").slice(0,34);if(!ID.test(base))base=fallback+(i+1);let id=base,k=2;while(taken.has(id))id=(base.slice(0,34)+" "+k++);taken.add(id);return id});
}
function download(name:string,text:string){const u=URL.createObjectURL(new Blob([text],{type:"application/json"}));const a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}

export type TakeoffInput={raster:boolean;reviewId:string;sha256:string;insunits:number;scale:number|null;layers:string[];labels:Label[];region:Bounds|null;face:{name:string;polygon:Polygon;areaLabels:number[]}|null;deckName:string;disabled:boolean;onProject:(p:Project,r:TakeoffReport)=>void};

export function useTakeoff(p:TakeoffInput){
 const [mode,setMode]=useState<Mode>(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const [rooms,setRooms]=useState<Room[]>([]),[corridors,setCorridors]=useState<Corridor[]>([]),[fixed,setFixed]=useState<Fixed[]>([]),[access,setAccess]=useState<Access[]>([]),[outline,setOutline]=useState<Point[]|null>(null);
 const [proposal,setProposal]=useState<{seed:Point;value:Proposal;name:string}|null>(null),[doorM,setDoorM]=useState(.9);
 const [settings,setSettings]=useState<Settings>({...DEFAULTS}),[deck,setDeck]=useState(""),[basis,setBasis]=useState("");
 const [built,setBuilt]=useState<{key:string;project:Project;report:TakeoffReport}|null>(null),[active,setActive]=useState("");
 const counter=useRef(1);
 // Tracing effort, kept with a downloaded takeoff: active time counts pauses of up
 // to two minutes between tracing actions, so idle time is not counted.
 const stats=useRef({activeMs:0,last:0,actions:0,accepted:{click:0,box:0,trace:0},discarded:0});
 const tick=()=>{const now=Date.now(),s=stats.current;if(s.last&&now-s.last<120000)s.activeMs+=now-s.last;s.last=now;s.actions++};
 // A new drawing review starts a new takeoff: nothing traced carries across drawings.
 useEffect(()=>{stats.current={activeMs:0,last:0,actions:0,accepted:{click:0,box:0,trace:0},discarded:0};setMode("");setRooms([]);setCorridors([]);setFixed([]);setAccess([]);setOutline(null);setProposal(null);setBuilt(null);setError("");setNotice("");setSettings({...DEFAULTS});setDeck("");setBasis("");setActive("")},[p.reviewId]);
 const next=()=>counter.current++;
 const k=p.scale;
 const sqm=(nativeArea:number)=>k===null?null:nativeArea*k*k;
 const roomName=(ring:Point[])=>p.labels.find(l=>(l.area_m2===null||l.area_m2===undefined)&&inside(l.xy,ring)&&/[A-Za-z]/.test(l.text))?.text.trim().slice(0,60)??"";

 async function propose(seed:Point){
   if(k===null){setError("Declare metres per drawing unit before proposing rooms.");return}
   tick();setBusy(true);setError("");setNotice("");
   try{
     const r=await api.takeoffPropose<{proposal:Proposal|null}>({review_id:p.reviewId,seed,meters_per_unit:k,layers:p.layers,door_m:doorM});
     if(!r.proposal){setProposal(null);setNotice(p.raster?"No enclosed room found at that point. Draw a box or trace the outline instead.":"No enclosed room found at that point within 30 m on the visible layers. Check that the walls' layers are on, or trace a corridor or fixed space instead.");return}
     setProposal({seed,value:r.proposal,name:roomName(r.proposal.polygon)});
   }catch(e){setError(e instanceof Error?e.message:String(e))}
   finally{setBusy(false)}
 }
 // A drawn room enters the same review card as a detected one, so every room is named and checked.
 function drawn(polygon:Point[],method:Method,extra?:Partial<Proposal>){
   if(k===null)return;const b=extentOf(polygon);
   setProposal({seed:[(b[0]+b[2])/2,(b[1]+b[3])/2],name:roomName(polygon),value:{polygon,rect:b,method,area_m2:area(polygon)*k*k,support:{right:1,left:1,top:1,bottom:1},min_support:1,line_ids:[],printed_area_labels:[],status:"PROPOSAL_REVIEW_REQUIRED",...extra}});
 }
 async function box(b:Bounds){
   if(k===null){setError("Declare metres per drawing unit before tracing rooms.");return}
   tick();setError("");setNotice("");
   if(!p.raster){drawn(rectRing(b),"drawn_box");return}
   setBusy(true);
   try{
     const r=await api.takeoffSnap<{snap:{rect:Bounds;support:{left:number;right:number;top:number;bottom:number}}}>({review_id:p.reviewId,rect:b,meters_per_unit:k});
     const s=r.snap.support;drawn(rectRing(r.snap.rect),"snapped_box",{support:s,min_support:Math.min(s.left,s.right,s.top,s.bottom)});
   }catch(e){setError(e instanceof Error?e.message:String(e))}
   finally{setBusy(false)}
 }
 const KIND:Record<Method,keyof typeof stats.current.accepted>={enclosed_region:"click",wall_rectangle:"click",snapped_box:"box",drawn_box:"box",traced_outline:"trace"};
 const SOURCE:Record<Method,string>={enclosed_region:"Detected outline",wall_rectangle:"Wall rectangle",snapped_box:"Box snapped to walls",drawn_box:"Drawn box",traced_outline:"Traced outline"};
 function acceptProposal(){
   if(!proposal)return;const v=proposal.value,printed=v.printed_area_labels.length===1?v.printed_area_labels[0].area_m2:null;
   const key=next();tick();stats.current.accepted[KIND[v.method]]++;
   setRooms(rs=>[...rs,{key,name:proposal.name.trim()||"Room "+(rs.length+1),polygon:v.polygon,printed,partOf:null,source:SOURCE[v.method],areaM2:v.area_m2}]);
   setProposal(null);setActive("r"+key);
 }
 function discardProposal(){if(proposal){tick();stats.current.discarded++}setProposal(null)}
 function addFaceRoom(){
   if(!p.face)return;const ring=closed(p.face.polygon.shell),key=next();
   setRooms(rs=>[...rs,{key,name:p.face!.name&&p.face!.name!=="Unlabelled face"?p.face!.name.slice(0,60):"Room "+(rs.length+1),polygon:ring,printed:p.face!.areaLabels.length===1?p.face!.areaLabels[0]:null,partOf:null,source:"Review face",areaM2:sqm(area(ring))??0}]);
   setActive("r"+key);
 }
 const pick:Pick|null=!mode||p.disabled?null:
   mode==="room"?{kind:"point",prompt:busy?"Detecting room…":"Click inside a room to detect its outline",onPoint:q=>{if(!busy)void propose(q)}}:
   mode==="box"?{kind:"rect",prompt:busy?"Snapping to walls…":p.raster?"Drag roughly around a room; its sides snap to the nearest walls":"Drag a room rectangle (wall face to wall face)",onRect:b=>{if(!busy)void box(b)}}:
   mode==="trace"||mode==="outlineTrace"?{kind:"polygon",prompt:(mode==="trace"?"Trace the room":"Trace the deck outline")+": click each corner · click the first corner, double-click or press Enter to close · Backspace undoes",onPolygon:r=>{tick();if(mode==="trace")drawn(r,"traced_outline");else{setOutline(r);setMode("")}}}:
   mode==="access"?{kind:"point",prompt:"Click where circulation enters this deck (door, stair, lift)",onPoint:q=>{tick();const key=next();setAccess(a=>[...a,{key,name:"Access "+(a.length+1),xy:q}]);setActive("a"+key)}}:
   {kind:"rect",prompt:mode==="corridor"?"Drag a corridor rectangle (wall face to wall face)":mode==="fixed"?"Drag a fixed space: stair, lift, shaft, machinery":"Drag the deck outline rectangle",onRect:b=>{
     const key=next();tick();
     if(mode==="corridor"){setCorridors(c=>[...c,{key,name:"Corridor "+(c.length+1),rect:b}]);setActive("c"+key)}
     else if(mode==="fixed"){setFixed(f=>[...f,{key,name:"Fixed space "+(f.length+1),ring:rectRing(b)}]);setActive("f"+key)}
     else{setOutline(rectRing(b));setMode("")}
   }};
 const marks=useMemo(()=>{
   const m:Mark[]=[];
   if(outline)m.push({id:"outline",kind:"outline",label:"Deck outline",ring:outline});
   for(const f of fixed)m.push({id:"f"+f.key,kind:"fixed",label:f.name,ring:f.ring,active:active==="f"+f.key});
   for(const c of corridors)m.push({id:"c"+c.key,kind:"corridor",label:c.name,ring:rectRing(c.rect),active:active==="c"+c.key});
   for(const r of rooms)m.push({id:"r"+r.key,kind:r.partOf===null?"room":"part",label:r.name,ring:r.polygon,active:active==="r"+r.key});
   for(const a of access)m.push({id:"a"+a.key,kind:"access",label:a.name,xy:a.xy,active:active==="a"+a.key});
   if(proposal)m.push({id:"proposal",kind:"proposal",label:proposal.name||"Proposed room",ring:proposal.value.polygon});
   return m;
 },[outline,fixed,corridors,rooms,access,proposal,active]);

 const defaultDeck=p.deckName.trim()||"Traced deck";
 const defaultBasis=k===null?"":`Declared ${k} m per drawing unit (INSUNITS ${p.insunits}); traced areas checked against printed areas where the drawing states them`;
 const missing=[k===null&&"working scale",!outline&&"deck outline",!rooms.length&&"at least one room",!corridors.length&&"at least one corridor",!access.length&&"at least one access point"].filter(Boolean) as string[];
 function takeoff():Takeoff{
   if(k===null||!outline)throw Error("Declare the working scale and the deck outline.");
   const taken=new Set<string>();
   const cid=ids(corridors.map(c=>c.name),"Corridor ",taken),fid=ids(fixed.map(f=>f.name),"Fixed ",taken),rid=ids(rooms.map(r=>r.name),"Room ",taken),aid=ids(access.map(a=>a.name),"Access ",taken);
   const byKey=new Map(rooms.map((r,i)=>[r.key,rid[i]]));
   return {schema:"deck-takeoff-v1",source_sha256:p.sha256,deck:(deck.trim()||defaultDeck).slice(0,80),meters_per_unit:k,scale_basis:(basis.trim()||defaultBasis).slice(0,2000),outline,
     corridors:corridors.map((c,i)=>({id:cid[i],rect:c.rect})),fixed:fixed.map((f,i)=>({id:fid[i],name:f.name.trim()||fid[i],polygon:f.ring})),
     rooms:rooms.map((r,i)=>({id:rid[i],name:r.name.trim()||rid[i],polygon:r.polygon,printed_area_m2:r.printed,part_of:r.partOf===null?null:byKey.get(r.partOf)??null})),
     access:access.map((a,i)=>({id:aid[i],name:a.name.trim()||aid[i],xy:a.xy})),settings};
 }
 let key="";try{key=missing.length?"":JSON.stringify(takeoff())}catch{key=""}
 const current=built&&built.key===key?built:null;
 async function build(){
   setBusy(true);setError("");setNotice("");
   try{const t=takeoff(),r=await api.takeoffProject<{project:Project;report:TakeoffReport}>({review_id:p.reviewId,takeoff:t});setBuilt({key:JSON.stringify(t),...r});setMode("")}
   catch(e){setBuilt(null);setError(e instanceof Error?e.message:String(e))}
   finally{setBusy(false)}
 }
 function tracing(){const s=stats.current;return {schema:"takeoff-tracing-v1",active_seconds:Math.round(s.activeMs/1000),actions:s.actions,accepted:{...s.accepted},discarded:s.discarded,rooms:rooms.length,source:p.raster?"scan":"cad",note:"Active time sums pauses of up to 2 min between tracing actions in this session."}}
 function save(){try{download("deck-takeoff.json",JSON.stringify({takeoff:takeoff(),report:current?.report??null,tracing:tracing()},null,2))}catch(e){setError(e instanceof Error?e.message:String(e))}}
 async function restore(f:File){
   setError("");setNotice("");
   try{
     if(f.size>4*1024*1024)throw Error("Takeoff file exceeds 4 MiB.");
     const v=JSON.parse(await f.text()),t=(v&&v.takeoff?v.takeoff:v) as Takeoff;
     if(!t||t.schema!=="deck-takeoff-v1")throw Error("Not a deck-takeoff-v1 file.");
     if(t.source_sha256!==p.sha256)throw Error("This takeoff was traced on a different drawing (SHA-256 mismatch).");
     let n=counter.current;const keyOf=new Map<string,number>();
     const rs:Room[]=t.rooms.map(r=>{const key=n++;keyOf.set(r.id,key);return {key,name:r.name,polygon:r.polygon,printed:r.printed_area_m2,partOf:null,source:"Restored",areaM2:area(r.polygon)*t.meters_per_unit**2}});
     t.rooms.forEach((r,i)=>{if(r.part_of)rs[i].partOf=keyOf.get(r.part_of)??null});
     setRooms(rs);setCorridors(t.corridors.map(c=>({key:n++,name:c.id,rect:c.rect})));setFixed(t.fixed.map(f=>({key:n++,name:f.name,ring:f.polygon})));setAccess(t.access.map(a=>({key:n++,name:a.name,xy:a.xy})));counter.current=n;
     setOutline(t.outline);setSettings({...DEFAULTS,...t.settings});setDeck(t.deck);setBasis(t.scale_basis);setBuilt(null);setProposal(null);setMode("");
     if(k===null||Math.abs(k-t.meters_per_unit)>1e-12)setNotice(`Restored. The takeoff declares ${t.meters_per_unit} m per drawing unit; set the same working scale before building.`);else setNotice("Takeoff restored.");
   }catch(e){setError(e instanceof Error?e.message:String(e))}
 }
 return {p,mode,setMode,busy,error,notice,rooms,setRooms,corridors,setCorridors,fixed,setFixed,access,setAccess,outline,setOutline,proposal,setProposal,acceptProposal,discardProposal,addFaceRoom,doorM,setDoorM,settings,setSettings,deck,setDeck,basis,setBasis,defaultDeck,defaultBasis,missing,build,current,stale:!!built&&!current,save,restore,pick,marks,active,setActive};
}
export type TakeoffState=ReturnType<typeof useTakeoff>;

const MODES:[Mode,string,string][]=[["room","Room","Click inside a room to detect its outline"],["box","Room box","Drag a room rectangle; on a scan its sides snap to the walls"],["trace","Room trace","Click the corners of a room, for rooms along the hull"],["corridor","Corridor",""],["fixed","Fixed space",""],["access","Access",""],["outline","Outline","Drag the deck outline rectangle"],["outlineTrace","Outline trace","Click the corners of the deck outline, along the hull"]];
/** Mode strip and proposal card under the drawing, where the clicks happen. */
export function TakeoffBar({tk}:{tk:TakeoffState}){
 const v=tk.proposal?.value,k=tk.p.scale,printed=v?.printed_area_labels??[];
 return <div className="takeoff-bar" role="group" aria-label="Deck takeoff tools"><div className="takeoff-modes"><b>Deck takeoff</b>{MODES.map(([m,label,title])=><button key={m} title={title||undefined} aria-pressed={tk.mode===m} className={tk.mode===m?"pressed":""} disabled={tk.p.disabled||((m==="room"||m==="box"||m==="trace")&&k===null)} onClick={()=>{tk.setMode(tk.mode===m?"":m);tk.setProposal(null)}}>{label}</button>)}<span className="muted">{k===null?"Declare metres per drawing unit to detect rooms.":tk.mode?"Pick on the drawing · middle-drag pans":"Choose what to trace"}</span></div>
 {tk.busy&&<p role="status" className="takeoff-line">Working on the reviewed drawing…</p>}
 {tk.error&&<p role="alert" className="danger takeoff-line">{tk.error}</p>}
 {tk.notice&&!tk.error&&<p className="takeoff-line muted">{tk.notice}</p>}
 {v&&<div className="takeoff-proposal" aria-label="Room proposal"><div><div className="eyebrow">ROOM PROPOSAL · REVIEW REQUIRED</div><p><b>{v.area_m2.toFixed(2)} m²</b> · {v.method==="enclosed_region"?"outline follows the walls":v.method==="wall_rectangle"?"wall rectangle (outline not closed)":v.method==="snapped_box"?"box snapped to the walls":v.method==="drawn_box"?"box as drawn":"traced outline"}{v.method==="drawn_box"||v.method==="traced_outline"?"":" · wall support "+Math.round(v.min_support*100)+"% (weakest side)"}</p>
 <p className="muted">{printed.length===1?<>Printed {printed[0].area_m2} m² · difference {((v.area_m2/printed[0].area_m2-1)*100).toFixed(1)}%</>:printed.length>1?<>{printed.length} printed areas inside ({printed.map(x=>x.area_m2).join(", ")} m²): the outline may span more than one room</>:"No printed area inside to cross-check"}{v.min_support<.5?" · weak wall evidence on one side; check the outline":""}</p></div>
 <label>Room name<input aria-label="Proposed room name" autoFocus value={tk.proposal!.name} maxLength={60} onChange={e=>tk.setProposal({...tk.proposal!,name:e.target.value})} onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();tk.acceptProposal()}}}/></label><div className="flex gap-1"><button className="primary" onClick={tk.acceptProposal}>Accept room</button><button onClick={tk.discardProposal}>Discard</button></div></div>}
 </div>;
}

/** Traced spaces, settings, build and the approximation report. */
export function TakeoffPanel({tk}:{tk:TakeoffState}){
 const p=tk.p,k=p.scale,top=tk.rooms.filter(r=>r.partOf===null),c=tk.current,r=c?.report;
 const rename=<T extends {key:number;name:string}>(set:(f:(v:T[])=>T[])=>void,key:number,name:string)=>{set(v=>v.map(x=>x.key===key?{...x,name}:x))};
 const drop=<T extends {key:number}>(set:(f:(v:T[])=>T[])=>void,key:number)=>{set(v=>v.filter(x=>x.key!==key))};
 const row=(id:string,body:ReactNode)=><div key={id} className={"takeoff-row "+(tk.active===id?"selected":"")} onFocusCapture={()=>tk.setActive(id)} onMouseEnter={()=>tk.setActive(id)}>{body}</div>;
 const pct=(x:number)=>(x*100).toFixed(1)+"%";
 return <section className="gap-rules-workspace takeoff" aria-label="Deck takeoff">
 <div className="flex justify-between items-center flex-wrap gap-2"><div><div className="eyebrow">EXISTING DECK → NEW CONCEPT PROJECT</div><h2>Deck takeoff</h2></div><div className="flex gap-1 flex-wrap"><button disabled={!!tk.missing.length} onClick={tk.save}>Download takeoff</button><label className="takeoff-file">Restore takeoff<input aria-label="Restore takeoff" type="file" accept=".json,application/json" disabled={p.disabled||tk.busy} onChange={e=>{const f=e.target.files?.[0];if(f)void tk.restore(f);e.target.value=""}}/></label></div></div>
 <p className="muted">Trace one deck: click inside each room to detect its outline from the walls, drag corridor and fixed-space rectangles, mark where circulation enters. The engine re-plans the traced rooms inside the traced envelope. The drawing is not changed, and the result is a concept study, not an approved arrangement.</p>
 <div className="gap-rule-columns"><div className="studio-panel"><h2>01 · Traced spaces</h2>
 <p className="muted">{p.raster?"Room detection reads the ink of the scan: free-standing furniture and text are ignored, furniture against a wall is not, so check each outline. Where detection fails, draw a box (it snaps to the walls) or trace the corners.":<>Room detection uses the {p.layers.length} visible layers: hide furniture, text and dimension layers first.</>} Door width for detection <input aria-label="Detection door width" className="takeoff-num" type="number" step=".1" min={.3} max={3} value={tk.doorM} onChange={e=>tk.setDoorM(Number(e.target.value)||.9)}/> m.</p>
 <div className="takeoff-group"><b>Deck outline</b>{tk.outline?<span>{tk.outline.length-1} vertices{k!==null?" · "+(area(tk.outline)*k*k).toFixed(1)+" m²":""}</span>:<span className="muted">Not set</span>}<div className="flex gap-1 flex-wrap"><button disabled={!p.region} onClick={()=>{tk.setOutline(rectRing(p.region!))}}>Use review region</button><button disabled={!p.face} onClick={()=>{tk.setOutline(closed(p.face!.polygon.shell))}}>Use selected face</button><button onClick={()=>tk.setMode("outline")}>Drag rectangle</button></div></div>
 <div className="takeoff-group"><b>Rooms ({tk.rooms.length})</b><button disabled={!p.face} title="Use the face selected in the review inspector as a room outline" onClick={tk.addFaceRoom}>Add selected face as room</button></div>
 {tk.rooms.map(x=>row("r"+x.key,<><input aria-label="Room name" value={x.name} maxLength={60} onChange={e=>rename(tk.setRooms,x.key,e.target.value)}/><span className="takeoff-area">{x.areaM2.toFixed(2)} m²{x.printed!==null?<small>printed {x.printed} m² · {((x.areaM2/x.printed-1)*100).toFixed(1)}%</small>:<small>no printed area</small>}</span><select aria-label={"Part of, "+x.name} value={x.partOf??""} onChange={e=>{const v=e.target.value;tk.setRooms(rs=>rs.map(y=>y.key===x.key?{...y,partOf:v?Number(v):null}:y))}}><option value="">Own room</option>{top.filter(y=>y.key!==x.key&&!tk.rooms.some(z=>z.partOf===x.key)).map(y=><option key={y.key} value={y.key}>Part of {y.name}</option>)}</select><button aria-label={"Remove "+x.name} onClick={()=>drop(tk.setRooms,x.key)}>×</button></>))}
 <div className="takeoff-group"><b>Corridors ({tk.corridors.length})</b></div>
 {tk.corridors.map(x=>row("c"+x.key,<><input aria-label="Corridor name" value={x.name} maxLength={40} onChange={e=>rename(tk.setCorridors,x.key,e.target.value)}/><span className="takeoff-area">{k!==null?((x.rect[2]-x.rect[0])*k).toFixed(2)+" × "+((x.rect[3]-x.rect[1])*k).toFixed(2)+" m":""}</span><button aria-label={"Remove "+x.name} onClick={()=>drop(tk.setCorridors,x.key)}>×</button></>))}
 <div className="takeoff-group"><b>Fixed spaces ({tk.fixed.length})</b></div>
 {tk.fixed.map(x=>row("f"+x.key,<><input aria-label="Fixed space name" value={x.name} maxLength={60} onChange={e=>rename(tk.setFixed,x.key,e.target.value)}/><span className="takeoff-area">{k!==null?(area(x.ring)*k*k).toFixed(2)+" m²":""}</span><button aria-label={"Remove "+x.name} onClick={()=>drop(tk.setFixed,x.key)}>×</button></>))}
 <div className="takeoff-group"><b>Access points ({tk.access.length})</b></div>
 {tk.access.map(x=>row("a"+x.key,<><input aria-label="Access name" value={x.name} maxLength={60} onChange={e=>rename(tk.setAccess,x.key,e.target.value)}/><button aria-label={"Remove "+x.name} onClick={()=>drop(tk.setAccess,x.key)}>×</button></>))}
 </div>
 <div className="studio-panel"><h2>02 · Engineering basis</h2>
 <div className="gap-profile-fields"><label>Deck name<input aria-label="Takeoff deck name" value={tk.deck} placeholder={tk.defaultDeck} maxLength={80} onChange={e=>{tk.setDeck(e.target.value)}}/></label>
 <label>Grid resolution<select aria-label="Takeoff grid" value={tk.settings.delta_m} onChange={e=>{tk.setSettings({...tk.settings,delta_m:Number(e.target.value)})}}>{GRIDS.map(g=><option key={g} value={g}>{g} m</option>)}</select></label>
 {FIELDS.slice(0,5).map(([key,label,help,lo,hi])=><label key={key} title={help}>{label}<input aria-label={label} type="number" step="any" min={lo} max={hi} value={tk.settings[key]} onChange={e=>{const v=Number(e.target.value);if(Number.isFinite(v)){tk.setSettings({...tk.settings,[key]:v})}}}/></label>)}</div>
 <details><summary>Room shape limits</summary><div className="gap-profile-fields">{FIELDS.slice(5).map(([key,label,help,lo,hi])=><label key={key} title={help}>{label}<input aria-label={label} type="number" step="any" min={lo} max={hi} value={tk.settings[key]} onChange={e=>{const v=Number(e.target.value);if(Number.isFinite(v)){tk.setSettings({...tk.settings,[key]:v})}}}/></label>)}</div></details>
 <label>Scale basis<textarea aria-label="Scale basis" value={tk.basis} placeholder={tk.defaultBasis||"Declare the working scale in the review inspector"} maxLength={2000} rows={2} onChange={e=>{tk.setBasis(e.target.value)}}/></label>
 <p className="muted">Rooms follow the deck: each is a grid rectangle clipped by the hull and fixed spaces. Finer grids follow the hull more closely but cost solver time; the solver takes at most 28,000 cells and 64 rooms. Grids are exact binary fractions so solver cells and the independent audit agree to the bit.</p>
 <div className="flex gap-2 flex-wrap items-center"><button className="primary" disabled={!!tk.missing.length||tk.busy||p.disabled} onClick={()=>void tk.build()}>Build concept project</button>{tk.missing.length>0&&<span className="muted">Missing: {tk.missing.join(", ")}</span>}{tk.stale&&<span className="muted">Takeoff changed since the last build.</span>}</div>
 </div></div>
 {c&&r&&<div className="studio-panel" aria-label="Takeoff report"><h2>03 · Concept project and approximation report</h2>
 <div className="takeoff-kpis"><div><small>Rooms</small><b>{r.rooms.length}</b></div><div><small>Grid</small><b>{r.grid.delta_m} m · {r.grid.cells.toLocaleString()} cells</b></div><div><small>Program fill</small><b className={r.program_fill_ratio>.92?"danger":""}>{pct(r.program_fill_ratio)}</b></div><div><small>Usable grid</small><b>{r.areas_m2.usable_grid.toFixed(1)} m²</b></div><div><small>Lost to grid</small><b>{r.areas_m2.lost_to_grid.toFixed(1)} m²</b></div><div><small>Scale check</small><b>{r.scale.printed_area_check?"median "+pct(r.scale.printed_area_check.median_traced_to_printed-1):"no printed areas"}</b></div><div><small>On source vertices</small><b>{r.source_vertex_check?r.source_vertex_check.on_source_vertices+"/"+r.source_vertex_check.traced_vertices:"—"}</b></div><div><small>As-built relations</small><b>{r.relations_from_as_built}</b></div>{r.room_geometry&&<div><small>Room shape</small><b>Follows the deck · fill ≥ {pct(r.room_geometry.min_fill)}</b></div>}</div>
 {r.warnings.length>0&&<ul className="takeoff-warnings">{r.warnings.map(w=><li key={w} className="danger">{w}</li>)}</ul>}
 <table className="phase-table"><thead><tr><th>Room</th><th>Traced (m²)</th><th>Printed (m²)</th><th>Program min (m²)</th>{r.room_geometry&&<><th>Max (m²)</th><th>As-built fill</th></>}<th>Rectangles allowed</th></tr></thead><tbody>{r.rooms.map(x=><tr key={x.id}><td>{x.name}{x.merged.length?" (+ "+x.merged.join(", ")+")":""}</td><td>{x.traced_area_m2.toFixed(2)}</td><td>{x.printed_area_m2??"—"}</td><td>{x.program_min_area_m2.toFixed(2)}</td>{r.room_geometry&&<><td>{x.program_max_area_m2?.toFixed(2)??"—"}</td><td className={x.as_built_fill!=null&&x.as_built_fill<r.room_geometry.min_fill?"danger":""}>{x.as_built_fill!=null?pct(x.as_built_fill):"—"}</td></>}<td>{x.allowed_shapes}</td></tr>)}</tbody></table>
 <p className="muted">{r.scope}</p>
 <div className="flex gap-2 flex-wrap"><button className="primary" disabled={p.disabled} onClick={()=>p.onProject(c.project,r)}>Open in concept editor</button><button onClick={()=>download("concept-project.json",JSON.stringify(c.project,null,2))}>Download concept project</button><button onClick={tk.save}>Download takeoff + report</button></div>
 </div>}
 </section>;
}
