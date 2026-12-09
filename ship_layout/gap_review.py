"""Bounded, local, review-only GAP diagnostics. No semantic or solver admission."""
import argparse,hashlib,json,math,re
from pathlib import Path
from collections import Counter
from .cad_import import MAX_BYTES,UNITS
from .cad_topology import collect,reconstruct
from .cad_semantics import text_rows

MAX_MODELSPACE=40000
MAX_FACE_VERTICES=200000
MAX_PREVIEW_FACES=15000
MAX_LABELS=2000
MAX_REFS=100000
MAX_REVIEW_BYTES=32*1024*1024

def deck_candidates(labels,records):
    """Recognize explicit title text; suggest spatial navigation, never a deck boundary."""
    title=re.compile(r"^(?:(?:[a-z]|[0-9]{1,2}|main|upper|lower|weather|boat|bridge|promenade|sun|shelter|forecastle|poop|below [0-9]{1,2}) deck|deck (?:[a-z]|[0-9]{1,2})|wheelhouse|tank top|tween deck|bridge)$",re.I)
    found=[]
    for t in labels:
        s=re.sub(r"[^a-zA-Z0-9]+"," ",t["text"]).strip()
        if title.fullmatch(s):
            found.append({"id":t["handle"],"title":t["text"],"xy":t["xy"],"z":t["z"],"status":"TITLE_HYPOTHESIS"})
    if not records:return found
    # A title is an anchor only. Where titles form a clear row or column,
    # midpoint bands suggest a view; otherwise use a local focus window.
    bounds=[g.bounds for _,g in records]
    x0=min(b[0] for b in bounds);y0=min(b[1] for b in bounds)
    x1=max(b[2] for b in bounds);y1=max(b[3] for b in bounds)
    for t in found:
        x,y=t["xy"]; peers=[v for v in found if v is not t and abs(v["z"]-t["z"])<1e-6]
        xs=[x]+[v["xy"][0] for v in peers];ys=[y]+[v["xy"][1] for v in peers]
        sx=max(xs)-min(xs);sy=max(ys)-min(ys)
        w=max((x1-x0)*.25,1e-6);h=max((y1-y0)*.25,1e-6)
        if peers and sy>3*max(sx,1e-9) and len(set(ys))==len(ys):
            lo=max((v for v in ys if v<y),default=None);hi=min((v for v in ys if v>y),default=None)
            b=[min(x0,x),min(y-h/2,y0) if lo is None else (lo+y)/2,max(x1,x),max(y+h/2,y1) if hi is None else (hi+y)/2]
            method="title_column_midpoints"
        elif peers and sx>3*max(sy,1e-9) and len(set(xs))==len(xs):
            lo=max((v for v in xs if v<x),default=None);hi=min((v for v in xs if v>x),default=None)
            b=[min(x-w/2,x0) if lo is None else (lo+x)/2,min(y0,y),max(x+w/2,x1) if hi is None else (hi+x)/2,max(y1,y)]
            method="title_row_midpoints"
        else:
            b=[x-w/2,y-h/2,x+w/2,y+h/2];method="title_local_focus"
        t.update(focus_bounds=b,focus_method=method)
    return found

def review(path):
    import ezdxf
    from shapely.geometry import Point
    from shapely.strtree import STRtree
    path=Path(path)
    if not 0<path.stat().st_size<=MAX_BYTES:raise ValueError("CAD file is empty or exceeds 64 MiB")
    doc=ezdxf.readfile(path)
    model=doc.modelspace()
    if len(model)>MAX_MODELSPACE:raise ValueError("GAP review entity limit exceeded; export one deck")
    records,stats=collect(doc)
    faces,diagnostics=reconstruct(records)
    all_labels=text_rows(doc)
    labels=[{**r,"text":r["text"][:160]} for r in all_labels[:MAX_LABELS]]
    used=0;refs_used=0;preview=[]
    # Keep ALL accepted source linework, independent of the face overlay budget.
    lines=[r for r,_ in records]
    index=STRtree([Point(r["xy"]) for r in labels])
    ranked=[]
    for row,g in faces:
        matches=[labels[int(i)]["handle"] for i in index.query(g,predicate="covers") if abs(labels[int(i)]["z"]-row["z"])<1e-6]
        ranked.append((row,g,matches))
    # Candidate ordering is for review only, never automatic room recognition.
    ranked.sort(key=lambda item:(not bool(item[2]),-item[1].area,item[0]["handle"]))
    for row,g,matches in ranked:
        size=len(row["ring"])+sum(len(h) for h in row["holes"])
        if len(preview)>=MAX_PREVIEW_FACES or used+size>MAX_FACE_VERTICES or refs_used+len(row["source_line_ids"])>MAX_REFS:continue
        preview.append({"id":row["handle"],"layer":row["layer"],"z":row["z"],"polygon":{"shell":row["ring"],"holes":row["holes"]},"native_area":row["native_area"],"source_line_ids":row["source_line_ids"],"label_candidates":sorted(matches),"status":"REVIEW_REQUIRED"})
        used+=size;refs_used+=len(row["source_line_ids"])
    titles=deck_candidates(labels,records)
    result={"schema":"gap-review-v1","sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
        "dxf_version":doc.dxfversion,"insunits":doc.units,"meters_per_unit":UNITS.get(doc.units),
        "entity_count":len(model),"entity_types":dict(Counter(e.dxftype() for e in model)),
        "linework_count":len(records),"face_count":len(faces),"label_count":len(all_labels),
        "lines":lines,"faces":preview,"labels":labels,"deck_candidates":titles,"topology_stats":stats,
        "diagnostics":diagnostics,"preview_truncated":len(preview)<len(faces) or len(labels)<len(all_labels),
        "source_linework_complete":len(lines)==len(records),"face_preview_count":len(preview),
        "engineering_approved":False,"optimization_eligible":False,"training_eligible":False,
        "scope":"Modelspace only; all accepted collector linework, not all CAD entities. Curves flattened; blocks and unsupported entities may be omitted. Exact layer/elevation polygonization. Deck titles and focus bands are unverified navigation hypotheses. No wall/room/portal classification; unknown geometry is not free space."}
    # Strict JSON and a bounded response. Do not publish incomplete evidence as full geometry.
    payload=json.dumps(result,allow_nan=False,separators=(",",":")).encode()
    if len(payload)>MAX_REVIEW_BYTES:raise ValueError("GAP review output limit exceeded; export one deck with fewer layers")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    try:a.output.write_text(json.dumps(review(a.source),allow_nan=False,separators=(",",":")),encoding="utf-8")
    except Exception as e:
        a.output.write_text(json.dumps({"error":str(e)[:350]}),encoding="utf-8");raise SystemExit(2)
if __name__=="__main__":main()
