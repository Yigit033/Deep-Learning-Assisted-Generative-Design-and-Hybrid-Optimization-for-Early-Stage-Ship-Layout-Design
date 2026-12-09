"""Source-only CAD/PDF observations: actual curved edges, room labels and portal symbols.
No inferred wall closure, synthetic cases, training or third-party geometry export.
"""
import hashlib,json,math,urllib.request
from pathlib import Path
import pymupdf
from shapely import union_all, normalize, to_wkb
from shapely.geometry import LineString,Point
from shapely.ops import polygonize
from shapely.strtree import STRtree
from reconstruct_real_room_boundaries import acquire
from extract_real_geometry import rect
from probe_real_vessel_sources import inspect as probe
SCALE=100*.0254/72
GRIDS=(.02,.08,.20)
def sha(p):return hashlib.sha256(to_wkb(normalize(p),byte_order=1)).hexdigest()
def bezier(points,t):
    a,b,c,d=points;u=1-t
    return (u**3*a[0]+3*u*u*t*b[0]+3*u*t*t*c[0]+t**3*d[0],u**3*a[1]+3*u*u*t*b[1]+3*u*t*t*c[1]+t**3*d[1])
def source_paths(page,crop):
    lines=[];curves=[];raw_lines=[]
    def xy(p):
        p=p*page.rotation_matrix;return (p.x,p.y)
    def add(points,ref,is_curve=False):
        ln=LineString(points)
        if ln.length<.10 or not crop.intersects(pymupdf.Rect(*ln.bounds)):return
        if not all(crop.contains(pymupdf.Point(*v)) for v in points):return
        lines.append(ln)
        (curves if is_curve else raw_lines).append((ref,ln))
    for pi,path in enumerate(page.get_drawings()):
        if not crop.intersects(path["rect"]*page.rotation_matrix) and not crop.contains(path["rect"]*page.rotation_matrix):continue
        for ii,item in enumerate(path["items"]):
            ref=f"{pi}:{ii}"
            if item[0]=="l":add([xy(item[1]),xy(item[2])],ref)
            elif item[0]=="c":
                pp=[xy(p) for p in item[1:]]
                n=max(8,min(64,math.ceil(sum(math.dist(a,b) for a,b in zip(pp,pp[1:]))/.5)))
                add([bezier(pp,t/n) for t in range(n+1)],ref,True)
            elif item[0] in ("re","qu"):
                r=item[1]
                ps=[r.tl,r.tr,r.br,r.bl,r.tl] if item[0]=="re" else [r.ul,r.ur,r.lr,r.ll,r.ul]
                for j,(a,b) in enumerate(zip(ps,ps[1:])):add([xy(a),xy(b)],ref+":"+str(j))
    return lines,curves,raw_lines
def circle(a,b,c):
    x1,y1=a;x2,y2=b;x3,y3=c
    d=2*(x1*(y2-y3)+x2*(y3-y1)+x3*(y1-y2))
    if abs(d)<1e-8:return None
    s1=x1*x1+y1*y1;s2=x2*x2+y2*y2;s3=x3*x3+y3*y3
    o=((s1*(y2-y3)+s2*(y3-y1)+s3*(y1-y2))/d,(s1*(x3-x2)+s2*(x1-x3)+s3*(x2-x1))/d)
    return o,math.dist(a,o)
def portal_symbols(curves,raw):
    geoms=[l for _,l in raw];tree=STRtree(geoms);out=[]
    for ref,l in curves:
        pts=list(l.coords);a,b=pts[0],pts[-1]
        fit=circle(a,pts[len(pts)//2],b)
        if not fit:continue
        o,r=fit
        if not .4<=r*SCALE<=1.5:continue
        angle=math.degrees(2*math.asin(min(1,math.dist(a,b)/(2*r))))
        err=max(abs(math.dist(p,o)-r) for p in pts)
        if not 75<=angle<=105 or err>max(.08,r*.01):continue
        # A radial straight source edge matching hinge and arc end.
        leaves=[]
        for end,closed in [(a,b),(b,a)]:
            for i in tree.query(Point(o).buffer(.6)):
                i=int(i);p,q=list(geoms[i].coords)
                delta=min(max(math.dist(o,p),math.dist(end,q)),max(math.dist(o,q),math.dist(end,p)))
                if delta>.6:continue
                dx,dy=closed[0]-o[0],closed[1]-o[1]
                if min(abs(dx),abs(dy))>.6:continue
                axis=0 if abs(dx)>abs(dy) else 1;other=1-axis
                lo,hi=sorted([o[axis],closed[axis]])
                # Source wall segments extending away from each opening end;
                # no assumption that the indicated opening is passable.
                nearby=tree.query(LineString([o,closed]).buffer(1.0))
                left=[];right=[]
                for j in nearby:
                    j=int(j);u,v=list(geoms[j].coords)
                    if max(abs(u[other]-o[other]),abs(v[other]-o[other]))>.6:continue
                    mn,mx=sorted([u[axis],v[axis]])
                    if abs(mx-lo)<=.8 and lo-mn>=2:left.append(raw[j][0])
                    if abs(mn-hi)<=.8 and mx-hi>=2:right.append(raw[j][0])
                leaves.append({"leaf_ref":raw[i][0],"leaf_endpoint_error_pt":delta,"closed_side_wall_support":[len(left),len(right)],"wall_refs":left+right})
        if leaves:
            best=max(leaves,key=lambda k:(sum(n>0 for n in k["closed_side_wall_support"]),-k["leaf_endpoint_error_pt"]))
            out.append({"curve_ref":ref,"swing_angle_deg":angle,"radius_m_working":r*SCALE,"circle_residual_pt":err,**best,
                        "two_sided_wall_evidence":all(best["closed_side_wall_support"]),"verified_portal":False})
    return out
def aurora():
    out={"id":"aurora","source_sha256":hashlib.sha256(raw:=acquire("aurora")).hexdigest(),"views":[]}
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
        p=doc[0]
        for name,bounds,labels in [
          ("below_main",[90,570,598,743],["6,4 m²","4,5 m²","6,5 m²","7,9 m²","6,9 m²","4,6 m²","3,2 m²"]),
          ("below_tanktop",[135,760,600,937],["Fuel Oil tank PS","Fuel Oil tank SB","F.W. Tank PS","F.W. Tank SB","Sewage Buffer Tank"])]:
            crop=rect(p,[bounds[0]/1496,bounds[1]/1024,bounds[2]/1496,bounds[3]/1024])
            lines,curves,raw_lines=source_paths(p,crop)
            sets=[]
            for g in GRIDS:
                n=union_all(lines,grid_size=g)
                polys=[f for f in polygonize(list(getattr(n,"geoms",[n]))) if f.is_valid and f.area>=100]
                sets.append((polys,STRtree(polys)))
            rooms=[]
            for label in labels:
                hits=[r*p.rotation_matrix for r in p.search_for(label) if crop.contains(r*p.rotation_matrix)]
                row={"label":label,"text_hits":len(hits),"approved":False}
                if "m²" in label and len(hits)==1:row["printed_area_m2"]=float(label.split()[0].replace(",","."))
                if len(hits)==1:
                    r=hits[0];point=Point((r.x0+r.x1)/2,(r.y0+r.y1)/2)
                    ms=[[fs[int(i)] for i in t.query(point,predicate="covered_by")] for fs,t in sets]
                    row["matches"]=[len(m) for m in ms]
                    if all(len(m)==1 for m in ms):
                        a=ms[1][0];iou=min(a.intersection(m[0]).area/a.union(m[0]).area for m in ms)
                        row.update(face_hash=sha(a),area_m2_working=a.area*SCALE**2,min_iou=iou,perimeter_m_working=a.length*SCALE,interior_rings=len(a.interiors),vertices=len(a.exterior.coords)-1)
                        if "printed_area_m2" in row:row["area_relative_error"]=(row["area_m2_working"]/row["printed_area_m2"]-1)
                rooms.append(row)
            out["views"].append({"id":name,"source_line_count":len(raw_lines),"source_curve_count":len(curves),"closed_faces_by_grid":[len(f) for f,_ in sets],"rooms":rooms,"door_symbol_candidates":portal_symbols(curves,raw_lines) if name=="below_main" else []})
    return out
def gould():
    raw=acquire("laurence_gould")
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
        p=doc[0]
        # Presence of actual label only; no adjacency, geometry or mobility inference.
        labels=["Wet Lab","Hydro Lab","Dry Lab","Electronics Lab","Aquarium Room","Environmental Room","Changing Room","Laundry","Galley","Mess","Gymnasium","Lounge","Curtain/Portable Wall"]
        return {"id":"laurence_gould","source_sha256":hashlib.sha256(raw).hexdigest(),"labels":[{"label":l,"exact_search_hits":len(p.search_for(l))} for l in labels],"verified_portals":0,"training_eligible":False}
def main():
    out={"schema":"real-only-source-observation-v1","synthetic_generated":0,"training_admissions":0,"aurora":aurora(),"gould":gould()}
    urls=[("gould_guide","https://www.usap.gov/vesselScienceAndOperations/documents/LMG_Guide.pdf"),("gould_science","https://www.usap.gov/USAPgov/vesselScienceAndOperations/documents/LMG_ShipScienceSystems.pdf"),("armstrong_profile","https://www.whoi.edu/wp-content/uploads/2019/02/SAR0001_decks_for_web_DCI_AGOR_AGOR-2_A027-04_1_F_dwg801-01_F_sh1-7_GA1_241304.pdf"),("armstrong_lab","https://www.whoi.edu/wp-content/uploads/2019/02/Lab_Layouts_241324.pdf")]
    out["new_sources"]=[probe({"id":k,"url":u,"format":"pdf","license":"unverified; no redistribution or training admission"}) for k,u in urls]
    Path("real_observation_report.json").write_text(json.dumps(out,indent=2))
    print("REAL_OBSERVATION "+json.dumps(out,separators=(",",":")),flush=True)
    assert len(out["aurora"]["views"])==2
if __name__=="__main__":main()
