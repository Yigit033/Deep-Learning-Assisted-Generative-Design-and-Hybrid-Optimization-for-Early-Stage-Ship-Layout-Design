import {useEffect,useRef,useState} from "react";
import type {PointerEvent} from "react";
import type {Project} from "./types";
import type {Alternative} from "./resultModel";
import {roomColor} from "./resultModel";
import {bounds,path,labelPoint} from "./geometry";
import type {Room} from "./resultModel";
type View=[number,number,number,number];
const ringPath=(ring:number[][])=>ring.map(([x,y],i)=>(i?"L":"M")+x+" "+(-y)).join(" ")+" Z";
// Where a room's label sits: inside its clipped outline, or the middle of its rectangle.
const anchor=(r:Room)=>r.outline?labelPoint(r.outline):[r.x+r.w/2,r.y+r.h/2];
export function PlanViewer({project,design,selected,onSelect,labels,access}:{project:Project;design:Alternative;selected:string|null;onSelect:(id:string)=>void;labels:boolean;access:boolean}){
 const fit=():View=>{const [x,y,X,Y]=bounds(project.design.boundary.shell),p=Math.max(1,(X-x)*.06);return [x-p,-Y-p,X-x+2*p,Y-y+2*p]};
 const [view,setView]=useState<View>(fit),[mode,setMode]=useState<"select"|"pan">("select"),ref=useRef<SVGSVGElement>(null),drag=useRef<{x:number;y:number;v:View}|null>(null);
 function zoom(f:number){setView(v=>{f=Math.max(.25/v[2],Math.min(10000/v[2],f));return [v[0]+v[2]*(1-f)/2,v[1]+v[3]*(1-f)/2,v[2]*f,v[3]*f]})}
 useEffect(()=>{const el=ref.current;if(!el)return;const wheel=(e:WheelEvent)=>{e.preventDefault();const m=el.getScreenCTM();if(!m||!e.deltaY)return;const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(m.inverse()),n=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?el.clientHeight:1);setView(v=>{const f=Math.max(.25/v[2],Math.min(10000/v[2],Math.exp(Math.max(-.35,Math.min(.35,n*.0015)))));return [p.x+(v[0]-p.x)*f,p.y+(v[1]-p.y)*f,v[2]*f,v[3]*f]})};el.addEventListener("wheel",wheel,{passive:false});return()=>el.removeEventListener("wheel",wheel)},[]);
 function down(e:PointerEvent<SVGSVGElement>){if(mode==="pan"||e.button===1){e.preventDefault();drag.current={x:e.clientX,y:e.clientY,v:view};e.currentTarget.setPointerCapture(e.pointerId)}}
 function move(e:PointerEvent<SVGSVGElement>){if(!drag.current)return;const q=drag.current,r=e.currentTarget.getBoundingClientRect(),s=Math.max(q.v[2]/r.width,q.v[3]/r.height);setView([q.v[0]-(e.clientX-q.x)*s,q.v[1]-(e.clientY-q.y)*s,q.v[2],q.v[3]])}
 return <><div className="viewerbar"><button className={mode==="select"?"pressed":""} onClick={()=>setMode("select")}>Select room</button><button className={mode==="pan"?"pressed":""} onClick={()=>setMode("pan")}>Pan plan</button><button aria-label="Result zoom in" onClick={()=>zoom(.8)}>+</button><button aria-label="Result zoom out" onClick={()=>zoom(1.25)}>−</button><button onClick={()=>setView(fit())}>Fit plan</button><span className="muted">Metric plan · scroll to zoom</span></div>
 <svg ref={ref} aria-label="Computed 2D layout" className={"result-plan "+mode} viewBox={view.join(" ")} onPointerDown={down} onPointerMove={move} onPointerUp={()=>drag.current=null} onPointerCancel={()=>drag.current=null}>
 <path d={path(project.design.boundary)} fill="#233749" stroke="#a3bacc" fillRule="evenodd" vectorEffect="non-scaling-stroke"/>
 <path d={path(project.design.circulation)} fill="#657d90" stroke="#91a7ba" fillRule="evenodd" vectorEffect="non-scaling-stroke"/>
 {project.design.exclusions.map((g,i)=><path key={i} d={path(g)} fill="#995e46" stroke="#d59f82" fillRule="evenodd" vectorEffect="non-scaling-stroke"/>)}
 {design.rooms.map(r=>{const look={fill:roomColor(r.zone),fillOpacity:selected===r.id?.95:.46,stroke:selected===r.id?"#ffffff":roomColor(r.zone),strokeWidth:selected===r.id?2:1,vectorEffect:"non-scaling-stroke" as const,onClick:()=>mode==="select"&&onSelect(r.id)},[lx,ly]=anchor(r);return <g key={r.id}>{r.outline?<>{selected===r.id&&<rect data-grid-rect={r.id} x={r.x} y={-r.y-r.h} width={r.w} height={r.h} fill="none" stroke="#d9e8f2" strokeOpacity={.55} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" pointerEvents="none"/>}<path data-room={r.id} data-clipped="true" aria-label={`Room ${r.id}, follows the deck, ${Math.round((r.fill??1)*100)}% of its rectangle`} d={ringPath(r.outline)} {...look}/></>:<rect data-room={r.id} aria-label={"Room "+r.id} x={r.x} y={-r.y-r.h} width={r.w} height={r.h} {...look}/>}{labels&&<text x={lx} y={-ly} fontSize={Math.min(r.h*.24,r.w/(r.id.length*.57+1),.65)} textAnchor="middle" dominantBaseline="central" fill="#eef6fa" pointerEvents="none">{r.id}</text>}{access&&<circle cx={r.access[0]} cy={-r.access[1]} r={Math.min(project.design.delta_m*.22,.15)} fill="#b8ffe3" pointerEvents="none"/>}</g>})}
 </svg><div className="viewerlegend"><span>Deck boundary</span><span>Corridor</span><span>Fixed exclusion</span><span>Room footprint (zone color)</span>{design.rooms.some(r=>r.outline)&&<span>Room clipped to the deck (selected: dashed grid rectangle)</span>}<span>Access cell center</span></div></>
}
