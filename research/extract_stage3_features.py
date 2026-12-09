"""Stage 3: source-bound semantic geometry features, not fabricated rooms.
Only non-coordinate measurements and exact source locators are exported.
"""
import hashlib,json,math,urllib.request,collections
from pathlib import Path
import pymupdf
from shapely import union_all,normalize,to_wkb
from shapely.geometry import LineString,Point
from shapely.ops import polygonize
from shapely.strtree import STRtree
ROOT=Path(__file__).parent
E=json.loads((ROOT/"real_vessel_source_evidence.json").read_text())
S={r["id"]:r for r in E["results"] if r.get("sha256")}
GRIDS=(.02,.08,.20)
def source(key):
    r=S[key]
    req=urllib.request.Request(r["url"],headers={"User-Agent":"Academic vessel drawing inventory / source verification"})
    with urllib.request.urlopen(req,timeout=30) as f:raw=f.read(32*1024*1024+1)
    if len(raw)>32*1024*1024 or hashlib.sha256(raw).hexdigest()!=r["sha256"]:raise ValueError("source integrity")
    return pymupdf.open(stream=raw,filetype="pdf")
def straight_lines(p):
    out=[];refs=[]
    def add(a,b,ref):
        a=a*p.rotation_matrix;b=b*p.rotation_matrix
        if a.distance_to(b)<.10:return
        out.append(LineString([(a.x,a.y),(b.x,b.y)]));refs.append(ref)
    for i,path in enumerate(p.get_drawings()):
        for j,item in enumerate(path["items"]):
            k=item[0];ref=f"{i}:{j}"
            if k=="l":add(item[1],item[2],ref)
            elif k in ("re","qu"):
                r=item[1]
                pts=[r.tl,r.tr,r.br,r.bl,r.tl] if k=="re" else [r.ul,r.ur,r.lr,r.ll,r.ul]
                for n,(a,b) in enumerate(zip(pts,pts[1:])):add(a,b,ref+":"+str(n))
    return out,refs
def geom_id(g):return hashlib.sha256(to_wkb(normalize(g),byte_order=1)).hexdigest()
def extract(key,index,labels):
    with source(key) as d:
        p=d[index];lines,refs=straight_lines(p)
        hits=[]
        for name,terms,area in labels:
            rs=[r*p.rotation_matrix for r in p.search_for(terms)]
            hits.append((name,terms,area,rs))
        rec={"source_id":key,"source_sha256":S[key]["sha256"],"page":index+1,"straight_segments":len(lines),"text_words":len(p.get_text("words")),"labels":[],"scale_m_per_pt":None,"approved_rooms":0,"training_eligible":False}
        if not lines or not any(len(rs)==1 for _,_,_,rs in hits):
            rec["status"]="no_semantic_vector_join"
            rec["labels"]=[{"name":name,"query":term,"hits":len(rs),"published_area_m2":area,"face":None} for name,term,area,rs in hits]
            return rec
        sets=[]
        for g in GRIDS:
            u=union_all(lines,grid_size=g)
            fs=[q for q in polygonize(list(getattr(u,"geoms",[u]))) if q.is_valid and q.area>=40]
            sets.append((fs,STRtree(fs)))
        tree=STRtree(lines)
        for name,term,area,rs in hits:
            r={"name":name,"query":term,"hits":len(rs),"published_area_m2":area,"face":None}
            if len(rs)==1:
                box=rs[0];point=Point((box.x0+box.x1)/2,(box.y0+box.y1)/2)
                matches=[[fs[int(i)] for i in t.query(point,predicate="covered_by")] for fs,t in sets]
                r["matches_by_grid"]=[len(h) for h in matches]
                if all(len(h)==1 for h in matches):
                    a=matches[1][0]
                    iou=min(a.intersection(h[0]).area/a.union(h[0]).area for h in matches)
                    # Recover source entity references supporting the observed boundary.
                    # Buffer tolerance is PDF point diagnostic, not a physical clearance.
                    boundary=a.boundary
                    ids=[int(i) for i in tree.query(boundary.buffer(.15)) if lines[int(i)].intersection(boundary.buffer(.15)).length>.1]
                    u=union_all([lines[i] for i in ids]) if ids else None
                    support=boundary.intersection(u.buffer(.15)).length/boundary.length if u is not None else 0
                    r["face"]={"geometry_sha256":geom_id(a),"area_pt2":a.area,"perimeter_pt":a.length,"compactness":4*math.pi*a.area/a.length**2,"vertices":len(a.exterior.coords)-1,"holes":len(a.interiors),"min_iou":iou,"boundary_support_fraction":support,"support_entity_count":len(ids),"support_refs_sha256":hashlib.sha256(json.dumps(sorted(refs[i] for i in ids)).encode()).hexdigest(),"stable":iou>=.95,"metric_area_m2":None,"room_verified":False}
            rec["labels"].append(r)
        rec["status"]="source_label_face_diagnostics"
        rec["faces_by_grid"]=[len(f) for f,_ in sets]
        groups=collections.defaultdict(list)
        for r in rec["labels"]:
            if r["face"]:groups[r["face"]["geometry_sha256"]].append(r["name"])
        rec["shared_face_labels"]=[v for v in groups.values() if len(v)>1]
        return rec
def main():
    # Actual operator area values from the previously verified science system sheet.
    g=[("Wet Lab","Wet Lab",425),("Hydro Lab","Hydro Lab",526),("Dry Lab","Dry Lab",356),("Electronics Lab","Electronics Lab",460),("Aquarium Room","Aquarium Room",270),("Environmental Room","Environmental Room",48),("Changing Room","Changing Room",58),("Baltic Room","Baltic Room",427),("Lounge","Lounge",670),("Gymnasium","Gymnasium",196)]
    g=[(a,b,c*.09290304) for a,b,c in g]
    e=[(x,x,None) for x in ["Hospital","Sick Bay","Gymnasium","Radio Room","Galley","Mess Room","Dry Provisions","Store","Bridge"]]
    jobs=[("laurence_gould",0,g),("ogs_explora_brochure",2,e)]
    rows=[]
    for key,index,labels in jobs:
        try:r=extract(key,index,labels)
        except Exception as exc:r={"source_id":key,"error":type(exc).__name__+": "+str(exc)[:180]}
        rows.append(r);print("STAGE3 "+json.dumps(r,separators=(",",":")),flush=True)
    # Check original page evidence for other actual GA sources. No contour-to-room guessing.
    inventory=[]
    for key in ("rcrv_glosten_ga","sikuliaq_ga"):
        with source(key) as d:
            ps=[{"page":p.number+1,"word_count":len(p.get_text("words")),"vector_paths":len(p.get_drawings()),"image_count":len(p.get_images())} for p in d]
        inventory.append({"source_id":key,"source_sha256":S[key]["sha256"],"pages":ps,"admitted_rooms":0})
    print("STAGE3_INVENTORY "+json.dumps(inventory,separators=(",",":")),flush=True)
    result={"schema":"real-stage3-source-features-v1","results":rows,"inventory":inventory,"approved_decks":0,"training_admissions":0,"synthetic_generated":0}
    Path("stage3_source_features.json").write_text(json.dumps(result,indent=2))
    assert all("error" not in r for r in rows)
if __name__=="__main__":main()
