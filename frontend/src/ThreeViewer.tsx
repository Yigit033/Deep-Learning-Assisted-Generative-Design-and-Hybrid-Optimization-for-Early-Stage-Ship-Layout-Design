import {useEffect,useRef,useState} from "react";
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import type {Project,Polygon} from "./types";
import type {Alternative} from "./resultModel";
import {roomColor} from "./resultModel";
import {bounds} from "./geometry";
type Props={project:Project;design:Alternative;selected:string|null;onSelect:(id:string)=>void;access:boolean;height:number};
export default function ThreeViewer({project,design,selected,onSelect,access,height}:Props){
 const host=useRef<HTMLDivElement>(null),selection=useRef(selected),callback=useRef(onSelect),refresh=useRef<(()=>void)|null>(null),reset=useRef<(()=>void)|null>(null);
 const [error,setError]=useState(""),[ready,setReady]=useState(false);
 useEffect(()=>{selection.current=selected;callback.current=onSelect;refresh.current?.()},[selected,onSelect]);
 useEffect(()=>{
  const el=host.current;if(!el)return;setError("");setReady(false);
  let renderer:THREE.WebGLRenderer;
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:false})}catch{setError("WebGL unavailable. Use the metric 2D plan instead.");return}
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));renderer.setClearColor(0x101d2a);
  renderer.domElement.setAttribute("aria-label","Computed 3D layout");el.appendChild(renderer.domElement);
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(42,1,.01,100000),controls=new OrbitControls(camera,renderer.domElement);
  const [x,y,X,Y]=bounds(project.design.boundary.shell),cx=(x+X)/2,cy=(y+Y)/2,size=Math.max(X-x,Y-y,1);
  camera.near=Math.max(.005,size/10000);camera.far=size*200+100;
  controls.enableDamping=false;controls.minDistance=size*.04;controls.maxDistance=size*12;controls.maxPolarAngle=Math.PI*.495;
  const roomMeshes:THREE.Mesh<THREE.BufferGeometry,THREE.MeshStandardMaterial>[]=[];
  function surface(p:Polygon,color:number,level:number){
    const ring=(pts:number[][],target:THREE.Path)=>{pts.forEach(([a,b],i)=>i?target.lineTo(a-cx,b-cy):target.moveTo(a-cx,b-cy));target.closePath();return target};
    const shape=ring(p.shell,new THREE.Shape()) as THREE.Shape;for(const h of p.holes)shape.holes.push(ring(h,new THREE.Path()));
    const mesh=new THREE.Mesh(new THREE.ShapeGeometry(shape),new THREE.MeshStandardMaterial({color,side:THREE.DoubleSide,roughness:1}));
    mesh.rotation.x=-Math.PI/2;mesh.position.y=level;scene.add(mesh);
  }
  surface(project.design.boundary,0x314759,0);surface(project.design.circulation,0x8398aa,.01);project.design.exclusions.forEach(g=>surface(g,0x9e6c51,.02));
  scene.add(new THREE.HemisphereLight(0xe8f5ff,0x39485b,2.4));const light=new THREE.DirectionalLight(0xfff3df,2.1);light.position.set(size,size*1.5,size*.7);scene.add(light);
  for(const r of design.rooms){
    const material=new THREE.MeshStandardMaterial({color:roomColor(r.zone),roughness:.78});let geometry:THREE.BufferGeometry,mesh:THREE.Mesh<THREE.BufferGeometry,THREE.MeshStandardMaterial>;
    if(r.outline){
      // A room that follows the deck: extrude its clipped outline (shape y maps to -z after the rotation).
      const shape=new THREE.Shape();r.outline.forEach(([a,b],i)=>i?shape.lineTo(a-cx,b-cy):shape.moveTo(a-cx,b-cy));shape.closePath();
      geometry=new THREE.ExtrudeGeometry(shape,{depth:height,bevelEnabled:false});mesh=new THREE.Mesh(geometry,material);mesh.rotation.x=-Math.PI/2;mesh.position.y=.025;
    }else{geometry=new THREE.BoxGeometry(r.w,height,r.h);mesh=new THREE.Mesh(geometry,material);mesh.position.set(r.x+r.w/2-cx,height/2+.025,-(r.y+r.h/2-cy))}
    mesh.userData.roomId=r.id;scene.add(mesh);roomMeshes.push(mesh);
    const outline=new THREE.LineSegments(new THREE.EdgesGeometry(geometry),new THREE.LineBasicMaterial({color:0x253f4c}));mesh.add(outline);
    if(access){const mark=new THREE.Mesh(new THREE.SphereGeometry(Math.min(project.design.delta_m*.20,.12),10,8),new THREE.MeshBasicMaterial({color:0x94ffd4}));mark.position.set(r.access[0]-cx,.08,-(r.access[1]-cy));scene.add(mark)}
  }
  function draw(){renderer.render(scene,camera)}
  function updateSelection(){for(const m of roomMeshes){m.material.emissive.set(m.userData.roomId===selection.current?0x597c84:0x000000);m.material.emissiveIntensity=.65}draw()}
  refresh.current=updateSelection;
  function fit(){camera.position.set(size*.65,size*.8,size*.85);controls.target.set(0,0,0);controls.update();draw()}
  reset.current=fit;
  function resize(){const w=Math.max(1,el!.clientWidth),h=Math.max(1,el!.clientHeight);renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();draw()}
  const observer=new ResizeObserver(resize);observer.observe(el);
  controls.addEventListener("change",draw);resize();fit();updateSelection();setReady(true);
  const ray=new THREE.Raycaster();let start:{x:number;y:number}|null=null;
  const down=(e:globalThis.PointerEvent)=>{start=e.button===0?{x:e.clientX,y:e.clientY}:null};
  const up=(e:globalThis.PointerEvent)=>{const s=start;start=null;if(!s||Math.hypot(e.clientX-s.x,e.clientY-s.y)>5)return;const b=renderer.domElement.getBoundingClientRect();ray.setFromCamera(new THREE.Vector2((e.clientX-b.left)/b.width*2-1,-(e.clientY-b.top)/b.height*2+1),camera);const hit=ray.intersectObjects(roomMeshes,false)[0];if(hit)callback.current(hit.object.userData.roomId)};
  const lost=(e:Event)=>{e.preventDefault();setError("WebGL context lost. Switch to 2D and reopen 3D.");setReady(false)};
  const wheel=(e:WheelEvent)=>e.preventDefault();
  const canvas=renderer.domElement;canvas.addEventListener("pointerdown",down);canvas.addEventListener("pointerup",up);canvas.addEventListener("wheel",wheel,{passive:false});canvas.addEventListener("webglcontextlost",lost);
  return()=>{observer.disconnect();controls.removeEventListener("change",draw);controls.dispose();canvas.removeEventListener("pointerdown",down);canvas.removeEventListener("pointerup",up);canvas.removeEventListener("wheel",wheel);canvas.removeEventListener("webglcontextlost",lost);refresh.current=null;reset.current=null;scene.traverse(o=>{if(o instanceof THREE.Mesh||o instanceof THREE.LineSegments){o.geometry.dispose();for(const m of Array.isArray(o.material)?o.material:[o.material])m.dispose()}});renderer.dispose();canvas.remove()};
 },[project,design,access,height]);
 return <><div className="viewerbar"><button disabled={!ready} onClick={()=>reset.current?.()}>Reset 3D camera</button><span className="muted">Drag to orbit · right drag to pan · scroll to zoom · click room</span><span data-testid="webgl-status">{ready?"3D ready":"3D unavailable"}</span></div><div className="three-host" ref={host}/>{error&&<p role="alert" className="danger">{error}</p>}<p className="muted">Actual metric footprints; {height.toFixed(1)} m illustrative extrusion only. Not a ship hull, wall structure or certified 3D CAD model.</p></>
}
