"""Real-only view/plane and scale evidence. No new geometry is invented.
Only factual measurements and diagnostic counts leave the runner.
"""
import collections, concurrent.futures, hashlib, json, math, os, pathlib, re, statistics, subprocess, tempfile, urllib.request
import ezdxf
import pymupdf
from shapely import union_all, normalize, to_wkb
from shapely.geometry import LineString, Point
from shapely.ops import polygonize
from shapely.strtree import STRtree
from probe_native_real_cad import PATTERNS, normalized
from extract_real_geometry import analyse_view, frame_scale, rect

ROOT=pathlib.Path(__file__).parent
E=json.loads((ROOT/"real_vessel_source_evidence.json").read_text())
S={r["id"]:r for r in E["results"] if r["acquisition"]!="failed"}
LIMIT=32*1024*1024

def get(key):
    r=S[key]
    with urllib.request.urlopen(r["url"],timeout=30) as response:
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT or hashlib.sha256(raw).hexdigest()!=r["sha256"]:
        raise ValueError("source digest mismatch")
    return raw

def faces(lines,grid):
    g=union_all(lines,grid_size=grid)
    return [p for p in polygonize(list(getattr(g,"geoms",[g]))) if p.is_valid and p.area>0]

def native(key):
    raw=get(key)
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp);src=p/"input.dwg";dst=p/"output.dxf";src.write_bytes(raw)
        proc=subprocess.run([os.environ["DWG2DXF"],"-o",str(dst),str(src)],capture_output=True,timeout=120)
        if proc.returncode or not dst.exists():raise RuntimeError("conversion failed")
        doc=ezdxf.readfile(dst);audit=doc.audit();m=doc.modelspace()
        groups=collections.defaultdict(list);labels=[];numeric=[];excluded=collections.Counter()
        for e in m:
            typ=e.dxftype()
            if typ=="LINE":
                a,b=e.dxf.start,e.dxf.end
                if abs(a.z-b.z)>1e-6:excluded["nonplanar"]+=1;continue
                l=LineString([(a.x,a.y),(b.x,b.y)])
                if l.length<=1e-9:excluded["zero_xy_length"]+=1;continue
                groups[round(a.z,6)].append(l)
            if typ in ("TEXT","MTEXT"):
                txt=e.plain_text() if typ=="MTEXT" else e.dxf.text
                if typ=="TEXT":
                    if tuple(e.dxf.get("extrusion",(0,0,1)))!=(0,0,1):continue
                    _,pos,_=e.get_placement()
                else:pos=e.dxf.insert
                kinds=[k for k,v in PATTERNS.items() if re.search(v,normalized(txt))]
                if kinds:labels.append((str(e.dxf.handle),kinds,round(pos.z,6),Point(pos.x,pos.y)))
                if re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?",txt.strip()):numeric.append(float(txt.strip().replace(",",".")))
        report={"id":key,"sha256":S[key]["sha256"],"dxf_sha256":hashlib.sha256(dst.read_bytes()).hexdigest(),"insunits":doc.header.get("$INSUNITS",0),
                "entity_count":len(m),"audit_errors":len(audit.errors),"audit_fixes":len(audit.fixes),"excluded_lines":dict(excluded),
                "numeric_text_count":len(numeric),"reference_number_occurrences":{str(v):numeric.count(v) for v in [17,15.45,5.25,17000,15450,5250]},
                "planes":[],"label_count":len(labels),"approved_decks":0,"training_eligible":False}
        for z,lines in sorted(groups.items()):
            median=statistics.median(l.length for l in lines)
            grids=[median*k for k in (1e-6,1e-5,1e-4)]
            fs=[faces(lines,g) for g in grids];trees=[STRtree(f) for f in fs]
            matches=[]
            for handle,kinds,zz,point in labels:
                if zz!=z:continue
                hits=[[f[int(i)] for i in t.query(point,predicate="covered_by")] for f,t in zip(fs,trees)]
                rec={"handle":handle,"classes":kinds,"face_counts":[len(h) for h in hits]}
                if all(len(h)==1 for h in hits):
                    a=hits[1][0];iou=min(a.intersection(h[0]).area/a.union(h[0]).area for h in hits)
                    rec.update(min_iou=iou,stable=iou>=.95,native_area=a.area,face_hash=hashlib.sha256(to_wkb(normalize(a),byte_order=1)).hexdigest())
                matches.append(rec)
            # Native source lengths matching nominal values are only possible anchors,
            # not certified dimensions or evidence of unit convention.
            lengths=[l.length for l in lines]
            anchors={str(v):sum(abs(l-v)<=v*.005 for l in lengths) for v in [17000,15450,5250]}
            report["planes"].append({"z_native":z,"line_count":len(lines),"grid_native":grids,"face_counts":[len(f) for f in fs],
                 "same_plane_labels":matches,"stable_unique_faces":len({r["face_hash"] for r in matches if r.get("stable")}),
                 "nominal_mm_length_hits_diagnostic":anchors,"view_identity_verified":False})
        report["unmatched_label_planes"]=sum(z not in groups for _,_,z,_ in labels)
        return report

# Eight view crops manually read from the source screenshot (1496x1024).
# Separate view rectangles do not claim exact usable deck boundaries.
AURORA_VIEWS=[
("inboard_profile",[50,305,600,544],True,[]),
("outboard_profile",[610,194,1150,550],True,[]),
("forward_elevation",[1170,194,1410,550],False,[]),
("below_main",[90,570,598,743],True,["Engine room","Laundry","Hall","6,4 m²","4,5 m²","6,5 m²","7,9 m²","6,9 m²","4,6 m²","3,2 m²"]),
("forecastle",[645,570,1148,743],True,["Wheel House"]),
("wheelhouse_top",[1160,570,1410,752],True,[]),
("below_tanktop",[135,760,600,937],True,["Sewage Buffer Tank","Sewage Tank","Fuel Oil tank PS","Fuel Oil tank SB","F.W. Tank PS","F.W. Tank SB"]),
("main",[645,765,1148,950],True,["Wet lab.","Dry lab.","Day room/class room","Galley"])]
def dimension_probe(page,crop,scale):
    # 5600 printed in the original plan. Inspect nearest parallel source lines
    # independently of expected length. No guessed endpoints or selected scale.
    hits=[r*page.rotation_matrix for r in page.search_for("5600") if crop.contains(r*page.rotation_matrix)]
    if len(hits)!=1:return {"text_hits":len(hits),"verified":False}
    r=hits[0];horizontal=r.width>=r.height;cx=(r.x0+r.x1)/2;cy=(r.y0+r.y1)/2
    candidates=[]
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0]!="l":continue
            a,b=item[1]*page.rotation_matrix,item[2]*page.rotation_matrix
            if not (crop.contains(a) and crop.contains(b)):continue
            dx,dy=abs(a.x-b.x),abs(a.y-b.y)
            if horizontal and dy<.15 and dx>10 and min(a.x,b.x)<=cx<=max(a.x,b.x):
                distance=abs((a.y+b.y)/2-cy);length=dx
            elif not horizontal and dx<.15 and dy>10 and min(a.y,b.y)<=cy<=max(a.y,b.y):
                distance=abs((a.x+b.x)/2-cx);length=dy
            else:continue
            if distance<=15:candidates.append((distance,length))
    candidates=sorted(set((round(d,4),round(l,4)) for d,l in candidates))[:8]
    return {"text_hits":1,"text_axis":"x" if horizontal else "y","printed_mm":5600,
            "nearest_parallel_segments":[{"offset_pt":d,"length_pt":l,"nominal_m":l*100*.0254/72,"longitudinal_fit_m":l*scale["m_per_pt"] if scale else None} for d,l in candidates],
            "verified":False,"reason":"dimension endpoint/extension-line semantics require visual confirmation; no second anchor declared"}

def aurora():
    raw=get("aurora")
    out={"id":"aurora","sha256":S["aurora"]["sha256"],"views":[],"approved_decks":0,"training_eligible":False}
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
        p=doc[0]
        for name,crop,frame,labels in AURORA_VIEWS:
            config={"id":name,"crop":[crop[0]/1496,crop[1]/1024,crop[2]/1496,crop[3]/1024],"frame":frame,"labels":labels}
            if name in ("inboard_profile","outboard_profile","forward_elevation","wheelhouse_top"):
                c=rect(p,config["crop"])
                row={"view":name,"longitudinal_scale_candidate":frame_scale(p,c) if frame else None,"classification":"profile_or_elevation" if name!="wheelhouse_top" else "roof_plan"}
            else:
                row=analyse_view(p,config);row["classification"]="horizontal_plan_candidate"
                if name=="main":row["dimension_5600"]=dimension_probe(p,rect(p,config["crop"]),row.get("longitudinal_scale_candidate"))
            out["views"].append(row)
    return out

def main():
    result={"schema":"real-only-metric-view-diagnostic-v1","synthetic_generated":0,"approved_decks":0,"training_eligible":False,"native":[],"pdf":[]}
    for key in ["diplodus_dwg","diplodus_lines_dwg","ipma_diplodus_aux_2"]:
        try:r=native(key)
        except Exception as e:r={"id":key,"error":type(e).__name__+": "+str(e)[:180]}
        result["native"].append(r);print("METRIC_NATIVE "+json.dumps(r,separators=(",",":")),flush=True)
    try:r=aurora()
    except Exception as e:r={"id":"aurora","error":type(e).__name__+": "+str(e)[:180]}
    result["pdf"].append(r);print("METRIC_PDF "+json.dumps(r,separators=(",",":")),flush=True)
    pathlib.Path("metric_view_report.json").write_text(json.dumps(result,indent=2))
    assert any("planes" in r for r in result["native"]) and "views" in result["pdf"][0]
if __name__=="__main__":main()
