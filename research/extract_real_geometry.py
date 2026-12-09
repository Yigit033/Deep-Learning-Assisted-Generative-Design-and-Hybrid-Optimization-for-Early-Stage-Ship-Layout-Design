"""Real-source-only closed-face diagnostic. No geometry fabrication or training.
All drawing content stays in memory. Export only aggregate counts, selected
factual label identifiers, area diagnostics and admission flags.
"""
import hashlib,json,math,statistics,urllib.request,concurrent.futures
from pathlib import Path
import pymupdf
from shapely import set_precision, union_all
from shapely.geometry import LineString,Point
from shapely.ops import polygonize
ROOT=Path(__file__).parent
GRID=(.02,.08,.20)
LIMIT=32*1024*1024
CONFIG=json.loads((ROOT/"real_geometry_views.json").read_text())
SOURCES={r["id"]:r for r in json.loads((ROOT/"real_vessel_sources.json").read_text())}

def acquire(key,expected):
    with urllib.request.urlopen(SOURCES[key]["url"],timeout=25) as response:
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT or not raw.startswith(b"%PDF-") or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("source digest or format mismatch")
    return raw

def rect(page,values):
    w,h=page.rect.width,page.rect.height
    x,y,X,Y=values
    return pymupdf.Rect(x*w,y*h,X*w,Y*h)

def linework(page,crop):
    segments=[];counts={}
    def add(a,b):
        if not crop.contains(a) or not crop.contains(b):return
        if a.distance_to(b)<.10:return
        segments.append(LineString([(a.x,a.y),(b.x,b.y)]))
    for path in page.get_drawings():
        if not crop.intersects(path["rect"]) and not crop.contains(path["rect"]):continue
        # PDF filled glyphs are excluded. Keep stroked geometry only.
        if "s" not in path["type"]:continue
        for item in path["items"]:
            k=item[0];counts[k]=counts.get(k,0)+1
            if k=="l":add(item[1],item[2])
            elif k=="re":
                r=item[1];p=[r.tl,r.tr,r.br,r.bl,r.tl]
                for a,b in zip(p,p[1:]):add(a,b)
            elif k=="qu":
                q=item[1];p=[q.ul,q.ur,q.lr,q.ll,q.ul]
                for a,b in zip(p,p[1:]):add(a,b)
            # Do not invent straight closures across curved walls or doors.
    return segments,counts

def frame_scale(page,crop):
    # Number labels near centreline: consecutive 5-frame ticks, 0.5m/frame.
    words=page.get_text("words",clip=crop)
    centre=crop.y0+.45*crop.height
    candidates=[]
    for x0,y0,x1,y1,s,*_ in words:
        if s.isdigit() and int(s) in range(0,51,5):
            candidates.append((int(s),(x0+x1)/2,(y0+y1)/2))
    best=None
    for _,_,y in candidates:
        row=[(n,x) for n,x,Y in candidates if abs(Y-y)<2.5]
        groups={}
        for n,x in row:groups.setdefault(n,[]).append(x)
        row=sorted((n,xs[0]) for n,xs in groups.items() if len(xs)==1)
        if len(row)<6:continue
        # least squares fit x = a*frame+b
        nbar=statistics.mean(n for n,x in row);xbar=statistics.mean(x for n,x in row)
        a=sum((n-nbar)*(x-xbar) for n,x in row)/sum((n-nbar)**2 for n,x in row)
        b=xbar-a*nbar
        err=max(abs(x-(a*n+b)) for n,x in row)
        if a<=0 or err>2:continue
        m=.5/a;nominal=100*.0254/72
        if abs(m/nominal-1)>.03:continue
        score=(len(row),-err)
        if best is None or score>best[0]:best=(score,{"label_count":len(row),"frame_span":row[-1][0]-row[0][0],"m_per_pt":m,"max_fit_residual_pt":err,"nominal_m_per_pt":nominal,"nominal_relative_difference":m/nominal-1})
    return None if best is None else best[1]

def analyse_view(page,v):
    crop=rect(page,v["crop"])
    seg,counts=linework(page,crop)
    if not seg:raise ValueError("empty stroked linework")
    scale=frame_scale(page,crop) if v.get("frame") else None
    anchors=[]
    for label in v.get("labels",[]):
        hits=[r for r in page.search_for(label,clip=crop) if crop.contains(r)]
        if len(hits)==1:
            r=hits[0];anchors.append((label,Point((r.x0+r.x1)/2,(r.y0+r.y1)/2),"pdf_text"))
        else:anchors.append((label,None,"missing_or_ambiguous_text"))
    for label,x,y in v.get("visual_labels",[]):
        anchors.append((label,Point(x*page.rect.width,y*page.rect.height),"manual_visual_seed"))
    facesets=[];stats=[]
    for g in GRID:
        noded=union_all(seg,grid_size=g)
        faces=[p for p in polygonize(noded.geoms if hasattr(noded,"geoms") else [noded]) if p.is_valid and p.area>=100]
        facesets.append(faces)
        stats.append({"grid_pt":g,"faces_ge_100pt2":len(faces),"total_face_area_pt2":sum(p.area for p in faces)})
    results=[]
    for label,p,kind in anchors:
        rec={"label":label,"anchor":kind,"status":"unresolved","area_pt2_by_grid":[]}
        if p is not None:
            matches=[[f for f in fs if f.covers(p)] for fs in facesets]
            rec["matches_by_grid"]=[len(m) for m in matches]
            if all(len(m)==1 for m in matches):
                shapes=[m[0] for m in matches]
                a=shapes[1]
                rec["area_pt2_by_grid"]=[f.area for f in shapes]
                rec["min_iou"]=min(a.intersection(f).area/a.union(f).area for f in shapes)
                if rec["min_iou"]>=.95:
                    rec["status"]="stable_closed_face_candidate"
                    if scale:rec["area_m2_working"]=a.area*scale["m_per_pt"]**2
                    rec["shared_with_other_seeds"]=[other for other,q,_ in anchors if other!=label and q is not None and a.covers(q)]
        results.append(rec)
    return {"view":v["id"],"straight_segments":len(seg),"source_item_counts":counts,
            "grid_stats":stats,"longitudinal_scale_candidate":scale,"second_nonparallel_anchor_verified":False,
            "labels":results,"approved_rooms":0,"approved_portals":0,"optimization_eligible":False,"training_eligible":False}

def inspect(key,cfg):
    result={"id":key,"sha256":cfg["sha256"],"views":[]}
    try:
        raw=acquire(key,cfg["sha256"])
        with pymupdf.open(stream=raw,filetype="pdf") as doc:
            for v in cfg["views"]:
                try:result["views"].append(analyse_view(doc[0],v))
                except Exception as e:result["views"].append({"view":v["id"],"error":type(e).__name__+": "+str(e)[:180]})
    except Exception as e:result["error"]=type(e).__name__+": "+str(e)[:180]
    return result
def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda kv:inspect(*kv),CONFIG.items()))
    report={"schema":"real-only-geometry-diagnostics-v1","source_count":len(results),"synthetic_generated":0,"approved_decks":0,"results":results}
    Path("real_geometry_report.json").write_text(json.dumps(report,indent=2))
    for r in results:print("REAL_GEOM "+json.dumps(r,separators=(",",":")),flush=True)
    # Fail if no actual source view was processed. Never promote candidates.
    assert any("grid_stats" in v for r in results for v in r["views"])
if __name__=="__main__":main()
