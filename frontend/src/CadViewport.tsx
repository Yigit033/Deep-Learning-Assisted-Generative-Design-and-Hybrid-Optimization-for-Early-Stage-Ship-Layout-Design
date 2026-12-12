import {useEffect,useLayoutEffect,useMemo,useRef,useState} from "react";
import type {PointerEvent as ReactPointer} from "react";
import type {Point,Polygon} from "./types";
export type Bounds=[number,number,number,number];
type Line={id:string;layer:string;xy:Point[]};
type Face={id:string;polygon:Polygon;bounds:Bounds};
type Label={handle:string;text:string;xy:Point};
type Camera={x:number;y:number;s:number};
// Takeoff overlay: traced spaces in native coordinates, drawn above the source.
export type Mark={id:string;kind:"room"|"part"|"corridor"|"fixed"|"outline"|"access"|"proposal";label:string;ring?:Point[];xy?:Point;active?:boolean};
// A pick request from a panel: the viewport hands back one point or one rectangle.
// "polygon": click vertices; click the first vertex again, double-click or press Enter to close; Backspace undoes, Escape clears.
export type Pick={kind:"point"|"rect"|"polygon";prompt:string;onPoint?:(q:Point)=>void;onRect?:(b:Bounds)=>void;onPolygon?:(ring:Point[])=>void};
// A scanned sheet drawn under everything else, in native units.
export type Underlay={src:string;bounds:Bounds};
const MARK:Record<Mark["kind"],{fill:string;stroke:string;dash?:number[]}>={room:{fill:"rgba(103,223,176,.20)",stroke:"#67dfb0"},part:{fill:"rgba(103,223,176,.12)",stroke:"#67dfb0",dash:[4,3]},corridor:{fill:"rgba(104,170,236,.24)",stroke:"#7ab8f2"},fixed:{fill:"rgba(214,140,96,.24)",stroke:"#e09a6c"},outline:{fill:"rgba(0,0,0,0)",stroke:"#eef3f7",dash:[10,5]},access:{fill:"#81d9b8",stroke:"#0e1a26"},proposal:{fill:"rgba(241,196,119,.22)",stroke:"#f1c477",dash:[6,3]}};
type Props={visible:boolean;lines:Line[];faces:Face[];labels:Label[];showLines:boolean;showFaces:boolean;showLabels:boolean;active:string;onSelect:(id:string)=>void;focus:Bounds|null;region:Bounds|null;onRegion:(b:Bounds)=>void;scale:number|null;sourceKey:string;titleAnchor?:{xy:Point;title:string};fitRequest:number;revision?:{id:string;polygon:Polygon}[];lockedLineIds?:string[];marks?:Mark[];pick?:Pick|null;image?:Underlay};
export function extentOf(points:Point[]):Bounds{
 let x=Infinity,y=Infinity,X=-Infinity,Y=-Infinity;
 for(const p of points){x=Math.min(x,p[0]);y=Math.min(y,p[1]);X=Math.max(X,p[0]);Y=Math.max(Y,p[1])}
 return points.length?[x,y,X,Y]:[0,0,1,1];
}
export function intersects(a:Bounds,b:Bounds){return a[0]<=b[2]&&a[2]>=b[0]&&a[1]<=b[3]&&a[3]>=b[1]}
function merged(boxes:Bounds[]):Bounds{return boxes.length?extentOf(boxes.flatMap(b=>[[b[0],b[1]],[b[2],b[3]]] as Point[])):[0,0,1,1]}
// Optional robust display fit, not a geometric crop or admission. All records remain in the scene.
function contentBounds(lines:Line[],fallback:Bounds):Bounds{
 const points=lines.flatMap(l=>l.xy);
 if(points.length<100)return fallback;
 const xs=points.map(q=>q[0]).sort((a,b)=>a-b),ys=points.map(q=>q[1]).sort((a,b)=>a-b);
 const lo=Math.floor((points.length-1)*.01),hi=Math.ceil((points.length-1)*.99);
 const b:Bounds=[xs[lo],ys[lo],xs[hi],ys[hi]];
 return b[2]>b[0]&&b[3]>b[1]?b:fallback;
}
function fit(b:Bounds,w:number,h:number):Camera{return {x:(b[0]+b[2])/2,y:(b[1]+b[3])/2,s:Math.max(1e-12,Math.min(w/Math.max(b[2]-b[0],1e-9),h/Math.max(b[3]-b[1],1e-9))*.9)}}
type Tool="pan"|"select"|"measure"|"region"|"pick";
const TOOLS:Tool[]=["pan","select","measure","region","pick"];
export function CadViewport(p:Props){
 const canvas=useRef<HTMLCanvasElement>(null),host=useRef<HTMLDivElement>(null),viewport=useRef<HTMLDivElement>(null),drag=useRef<{x:number;y:number;camera:Camera;start:Point;kind:string}|null>(null);
 const [poly,setPoly]=useState<Point[]>([]),[img,setImg]=useState<HTMLImageElement|null>(null);
 useEffect(()=>{setImg(null);if(!p.image)return;const el=new Image();let live=true;el.onload=()=>{if(live)setImg(el)};el.src=p.image.src;return()=>{live=false}},[p.image?.src]);
 const [size,setSize]=useState({w:1,h:1,dpr:1}),[camera,setCamera]=useState<Camera>({x:0,y:0,s:1}),[tool,setTool]=useState<Tool>("pan"),[cursor,setCursor]=useState<Point>([0,0]),[measure,setMeasure]=useState<Point[]>([]),[rubber,setRubber]=useState<Bounds|null>(null);
 // A panel asking for a pick switches the tool; withdrawing it returns to pan.
 const pickKey=p.pick?p.pick.kind+"|"+p.pick.prompt:"";
 useEffect(()=>{setRubber(null);setPoly([]);setTool(t=>pickKey?"pick":t==="pick"?"pan":t)},[pickKey]);
 const indexed=useMemo(()=>p.lines.map(l=>({...l,bounds:extentOf(l.xy)})),[p.lines]);
 const all=useMemo(()=>merged([...indexed.map(l=>l.bounds),...p.faces.map(f=>f.bounds),...p.labels.map(l=>extentOf([l.xy])),...(p.image?[p.image.bounds]:[])]),[indexed,p.faces,p.labels,p.image]);
 const dense=useMemo(()=>contentBounds(p.lines,all),[p.lines,all]);
 const fitRef=useRef(all);fitRef.current=all;
 const appliedFit=useRef<{source:string;focus:Bounds|null;request:number}|null>(null);
 useLayoutEffect(()=>{const node=host.current;if(!node)return;const r=new ResizeObserver(()=>{const b=node.getBoundingClientRect();if(b.width>0&&b.height>0){const next={w:Math.round(b.width),h:Math.round(b.height),dpr:Math.min(window.devicePixelRatio||1,2)};setSize(old=>old.w===next.w&&old.h===next.h&&old.dpr===next.dpr?old:next)}});r.observe(node);return()=>r.disconnect()},[]);
 // Canvas resizing is not a camera command. Preserve world center and pixels/native
 // unit on resize, selection, inspector edits and mode switches. Only a new source
 // or an explicit navigation request can initialize/refit the camera.
 useLayoutEffect(()=>{
   if(!p.visible||size.w<=1||size.h<=1)return;
   const old=appliedFit.current;
   if(old&&old.source===p.sourceKey&&old.focus===p.focus&&old.request===p.fitRequest)return;
   appliedFit.current={source:p.sourceKey,focus:p.focus,request:p.fitRequest};
   setCamera(fit(p.focus??fitRef.current,size.w,size.h));
   if(!old||old.source!==p.sourceKey){setMeasure([]);setRubber(null)}
 },[p.sourceKey,p.focus,p.fitRequest,size.w,size.h,p.visible]);
 const screen=(q:Point,c=camera):Point=>[(q[0]-c.x)*c.s+size.w/2,(c.y-q[1])*c.s+size.h/2];
 const world=(x:number,y:number,c=camera):Point=>[c.x+(x-size.w/2)/c.s,c.y-(y-size.h/2)/c.s];
 function zoom(f:number,x=size.w/2,y=size.h/2){setCamera(c=>{const s=Math.max(1e-12,Math.min(1e9,c.s*f));const q=world(x,y,c);return {s,x:q[0]-(x-size.w/2)/s,y:q[1]+(y-size.h/2)/s}})}
 // Own wheel input across the entire CAD viewport, including toolbar/empty space.
 // Outside this viewport the browser keeps its normal scrolling behavior.
 useLayoutEffect(()=>{
   const el=viewport.current;if(!el||!p.visible)return;
   const listener=(e:WheelEvent)=>{
     e.preventDefault();e.stopPropagation();
     const r=canvas.current?.getBoundingClientRect();if(!r||!Number.isFinite(e.deltaY)||!e.deltaY)return;
     const inside=e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom;
     const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?size.h:1);
     zoom(Math.exp(-Math.max(-.4,Math.min(.4,delta*.0015))),inside?e.clientX-r.left:size.w/2,inside?e.clientY-r.top:size.h/2);
   };
   el.addEventListener("wheel",listener,{passive:false,capture:true});
   return()=>el.removeEventListener("wheel",listener,true);
 },[size,p.visible]);
 useEffect(()=>{
  if(!p.visible)return;const el=canvas.current,ctx=el?.getContext("2d");if(!el||!ctx)return;
  const id=requestAnimationFrame(()=>{
   const {w,h,dpr}=size;ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);ctx.fillStyle="#0e1a26";ctx.fillRect(0,0,w,h);
   const a=world(0,h),b=world(w,0),visible:Bounds=[a[0],a[1],b[0],b[1]];
   const ring=(r:Point[])=>{r.forEach((q,i)=>{const [x,y]=screen(q);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)});ctx.closePath()};
   if(img&&p.image&&p.showLines){const b=p.image.bounds,[x,y]=screen([b[0],b[3]]),[X,Y]=screen([b[2],b[1]]);ctx.imageSmoothingEnabled=true;ctx.drawImage(img,x,y,X-x,Y-y)}
   if(p.showLines){ctx.strokeStyle="#a4bacb";ctx.lineWidth=.8;ctx.beginPath();for(const l of indexed){if(!intersects(l.bounds,visible))continue;l.xy.forEach((q,i)=>{const [x,y]=screen(q);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)})}ctx.stroke()}
   for(const f of p.faces){if((!p.showFaces&&f.id!==p.active)||!intersects(f.bounds,visible))continue;ctx.beginPath();ring(f.polygon.shell);for(const r of f.polygon.holes)ring(r);ctx.fillStyle=f.id===p.active?"rgba(75,177,222,.32)":"rgba(86,156,138,.10)";ctx.fill("evenodd");ctx.strokeStyle=f.id===p.active?"#81d7ff":"#65a697";ctx.lineWidth=f.id===p.active?2:.6;ctx.stroke()}
   if(p.lockedLineIds?.length){const ids=new Set(p.lockedLineIds);ctx.strokeStyle="#f3a77d";ctx.lineWidth=2.5;ctx.beginPath();for(const l of indexed){if(!ids.has(l.id)||!intersects(l.bounds,visible))continue;l.xy.forEach((q,i)=>{const [x,y]=screen(q);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)})}ctx.stroke()}
   for(const [i,f] of (p.revision??[]).entries()){ctx.beginPath();ring(f.polygon.shell);for(const r of f.polygon.holes)ring(r);ctx.fillStyle=i===0?"rgba(82,210,163,.22)":"rgba(236,183,99,.17)";ctx.fill("evenodd");ctx.strokeStyle=i===0?"#67dfb0":"#efc077";ctx.lineWidth=2;ctx.setLineDash([6,3]);ctx.stroke();ctx.setLineDash([])}
   for(const m of p.marks??[]){
     const st=MARK[m.kind];
     if(m.ring&&m.ring.length>2){ctx.beginPath();ring(m.ring);ctx.fillStyle=st.fill;ctx.fill();ctx.strokeStyle=m.active?"#ffffff":st.stroke;ctx.lineWidth=m.active?2.5:1.6;ctx.setLineDash(st.dash??[]);ctx.stroke();ctx.setLineDash([]);
       if(m.label&&m.kind!=="outline"){let x=0,y=0;const n=m.ring.length-1||1;for(const q of m.ring.slice(0,n)){x+=q[0];y+=q[1]}const [sx,sy]=screen([x/n,y/n]);ctx.font="600 11px system-ui";ctx.textAlign="center";ctx.fillStyle="#0e1a26";ctx.fillText(m.label,sx+1,sy+1);ctx.fillStyle=st.stroke;ctx.fillText(m.label,sx,sy);ctx.textAlign="start"}}
     if(m.xy){const [x,y]=screen(m.xy);ctx.beginPath();ctx.arc(x,y,m.active?7:5.5,0,Math.PI*2);ctx.fillStyle=st.fill;ctx.fill();ctx.strokeStyle=m.active?"#ffffff":st.stroke;ctx.lineWidth=2;ctx.stroke();if(m.label){ctx.font="600 11px system-ui";ctx.fillStyle=st.fill;ctx.fillText(m.label,x+9,y-7)}}
   }
   if(p.showLabels){ctx.font="11px system-ui";ctx.fillStyle="#e6bb81";let count=0;for(const l of p.labels){const [x,y]=screen(l.xy);if(x<0||x>w||y<0||y>h)continue;ctx.fillRect(x-1,y-1,3,3);if(count++<150&&camera.s>fit(all,w,h).s*1.7)ctx.fillText(l.text.slice(0,48),x+4,y-4)}}
   if(p.region){
     const [x,y]=screen([p.region[0],p.region[3]]),[X,Y]=screen([p.region[2],p.region[1]]);
     ctx.beginPath();ctx.rect(0,0,w,h);ctx.rect(x,y,X-x,Y-y);ctx.fillStyle="rgba(8,16,24,.55)";ctx.fill("evenodd");
   }
   if(p.titleAnchor){
     const [x,y]=screen(p.titleAnchor.xy);
     ctx.strokeStyle="#f1c477";ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(x,y,7,0,Math.PI*2);ctx.stroke();
     ctx.font="12px system-ui";ctx.fillStyle="#f1c477";ctx.fillText(p.titleAnchor.title+" · text anchor",x+11,y-10);
   }
   for(const r of [p.region,rubber])if(r){const [x,y]=screen([r[0],r[3]]),[X,Y]=screen([r[2],r[1]]);ctx.strokeStyle="#e2b86f";ctx.setLineDash([6,4]);ctx.strokeRect(x,y,X-x,Y-y);ctx.setLineDash([])}
   if(poly.length){ctx.strokeStyle="#f1c477";ctx.lineWidth=2;ctx.setLineDash([5,3]);ctx.beginPath();[...poly,cursor].forEach((q,i)=>{const [x,y]=screen(q);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)});ctx.stroke();ctx.setLineDash([]);ctx.fillStyle="#f1c477";for(const q of poly){const [x,y]=screen(q);ctx.fillRect(x-3,y-3,6,6)}}
   if(measure.length){const [x,y]=screen(measure[0]);ctx.fillStyle="#f1d38c";ctx.fillRect(x-3,y-3,6,6);if(measure.length===2){const [X,Y]=screen(measure[1]);ctx.strokeStyle="#f1d38c";ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.stroke();ctx.fillRect(X-3,Y-3,6,6)}}
  });return()=>cancelAnimationFrame(id)
 },[p,indexed,camera,size,measure,rubber,all,poly,cursor,img]);
 // Closing a traced polygon: at least three distinct vertices.
 function closePoly(pts:Point[]){if(pts.length>=3&&p.pick?.kind==="polygon"){p.pick.onPolygon?.([...pts,pts[0]]);setPoly([])}}
 useEffect(()=>{if(p.pick?.kind!=="polygon"||!p.visible)return;const key=(e:KeyboardEvent)=>{const t=e.target as HTMLElement|null;if(t&&/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))return;if(e.key==="Enter"){e.preventDefault();closePoly(poly)}else if(e.key==="Backspace"){e.preventDefault();setPoly(v=>v.slice(0,-1))}else if(e.key==="Escape")setPoly([])};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key)});
 function local(e:ReactPointer<HTMLCanvasElement>):Point{const r=e.currentTarget.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
 function down(e:ReactPointer<HTMLCanvasElement>){if(e.button!==0&&e.button!==1)return;e.preventDefault();const [x,y]=local(e),q=world(x,y);if(tool==="measure"&&e.button===0){setMeasure(m=>m.length===1?[m[0],q]:[q]);return}if(tool==="pick"&&e.button===0&&!p.pick)return;drag.current={x,y,camera,start:q,kind:e.button===1?"pan":tool};e.currentTarget.setPointerCapture(e.pointerId)}
 function move(e:ReactPointer<HTMLCanvasElement>){const [x,y]=local(e),q=world(x,y);setCursor(q);const d=drag.current;if(!d)return;if(d.kind==="pan"&&Math.hypot(x-d.x,y-d.y)>2)setCamera({...d.camera,x:d.camera.x-(x-d.x)/d.camera.s,y:d.camera.y+(y-d.y)/d.camera.s});if(d.kind==="region"||(d.kind==="pick"&&p.pick?.kind==="rect"))setRubber(extentOf([d.start,q]))}
 function up(e:ReactPointer<HTMLCanvasElement>){const d=drag.current;drag.current=null;if(!d)return;const [x,y]=local(e),q=world(x,y),moved=Math.hypot(x-d.x,y-d.y);if(d.kind==="pick"&&p.pick){if(p.pick.kind==="polygon"&&moved<5){const near=(a:Point|undefined)=>{if(!a)return false;const [u,v]=screen(a),[s,t]=screen(q);return Math.hypot(u-s,v-t)<9};if(poly.length>=3&&near(poly[0]))closePoly(poly);else if(!near(poly[poly.length-1]))setPoly(v=>[...v,q])}if(p.pick.kind==="point"&&moved<5)p.pick.onPoint?.(q);if(p.pick.kind==="rect"&&Math.abs(x-d.x)>5&&Math.abs(y-d.y)>5)p.pick.onRect?.(extentOf([d.start,q]))}if(d.kind==="region"&&Math.abs(x-d.x)>5&&Math.abs(y-d.y)>5)p.onRegion(extentOf([d.start,q]));if(d.kind==="select"&&Math.hypot(x-d.x,y-d.y)<5){const inside=(r:Point[])=>{let hit=false;for(let i=0,j=r.length-1;i<r.length;j=i++){const a=r[i],b=r[j];if((a[1]>q[1])!==(b[1]>q[1])&&q[0]<(b[0]-a[0])*(q[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit}return hit};const hits=p.faces.filter(f=>intersects(f.bounds,[q[0],q[1],q[0],q[1]])&&inside(f.polygon.shell)&&!f.polygon.holes.some(inside)).sort((a,b)=>(a.bounds[2]-a.bounds[0])*(a.bounds[3]-a.bounds[1])-(b.bounds[2]-b.bounds[0])*(b.bounds[3]-b.bounds[1]));p.onSelect(hits.length?(hits[(hits.findIndex(f=>f.id===p.active)+1)%hits.length].id):"")}setRubber(null)}
 const distance=measure.length===2?Math.hypot(measure[1][0]-measure[0][0],measure[1][1]-measure[0][1]):null;
 return <div ref={viewport} className="cad-viewport" data-camera-scale={camera.s} data-camera-x={camera.x} data-camera-y={camera.y}><div className="canvasbar"><div><b>{p.image?"SOURCE SCAN / WORKING PIXELS":"SOURCE CAD / MODELSPACE"}</b><small>{p.image?"Ink on the scanned sheet · native coordinates, y up":"Supported source entities · native coordinates"}</small></div><div className="flex flex-wrap gap-1">{(p.pick?TOOLS:TOOLS.slice(0,4)).map(t=><button key={t} aria-pressed={tool===t} className={tool===t?"pressed":""} onClick={()=>{setTool(t);setRubber(null);if(t==="measure")setMeasure([])}}>{t[0].toUpperCase()+t.slice(1)}</button>)}<button aria-label="GAP zoom in" onClick={()=>zoom(1.25)}>+</button><button aria-label="GAP zoom out" onClick={()=>zoom(.8)}>−</button><button onClick={()=>setCamera(fit(p.focus??all,size.w,size.h))}>Fit</button><button onClick={()=>setCamera(fit(all,size.w,size.h))}>Fit all</button><button title="Fit the central 98% of source coordinates; outlying geometry remains available with Fit all" onClick={()=>setCamera(fit(dense,size.w,size.h))}>Fit content</button></div></div><div className="gap-canvas-host" ref={host}><canvas ref={canvas} aria-label="GAP source preview" width={Math.max(1,Math.round(size.w*size.dpr))} height={Math.max(1,Math.round(size.h*size.dpr))} className={"gap-canvas "+tool} onMouseDown={e=>{if(e.button===1)e.preventDefault()}} onAuxClick={e=>{if(e.button===1)e.preventDefault()}} onPointerDown={down} onPointerMove={move} onPointerUp={up} onDoubleClick={()=>{if(tool==="pick"&&p.pick?.kind==="polygon")closePoly(poly)}} onPointerCancel={()=>{drag.current=null;setRubber(null)}}/></div><div className="canvasfoot"><span>X {cursor[0].toFixed(2)} · Y {cursor[1].toFixed(2)} native</span><span>{distance===null?(tool==="pick"&&p.pick?p.pick.prompt:tool==="measure"?"Pick two points (no snapping)":tool==="region"?"Drag a rectangle to focus":tool==="select"?"Click to select · repeat click cycles overlapping faces":"Wheel zoom · drag to pan"):"Distance: "+(p.scale===null?distance.toFixed(3)+" native":(distance*p.scale).toFixed(3)+" m (working)")}</span>{measure.length>0&&<button onClick={()=>setMeasure([])}>Clear measure</button>}</div></div>
}
