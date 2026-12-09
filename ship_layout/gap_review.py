"""Bounded, local, review-only GAP diagnostics. No semantic or solver admission."""
import argparse,hashlib,json,math,re
from pathlib import Path
from collections import Counter
from .cad_import import MAX_BYTES,UNITS
from .cad_topology import collect,reconstruct
from .cad_semantics import text_rows
from .gap_evidence import semantic_kind,face_evidence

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
    # Use robust central record centers for navigation scale, avoiding remote
    # sheet artifacts. A title may be in a profile; never propose deck extents.
    centers=[((g.bounds[0]+g.bounds[2])/2,(g.bounds[1]+g.bounds[3])/2) for _,g in records]
    xs=sorted(x for x,_ in centers);ys=sorted(y for _,y in centers)
    lo=int((len(centers)-1)*.02);hi=math.ceil((len(centers)-1)*.98)
    w=max(xs[hi]-xs[lo],1e-6)*.65
    h=max(ys[hi]-ys[lo],1e-6)*.24
    for t in found:
        x,y=t["xy"]
        t.update(focus_bounds=[x-w/2,y-h/2,x+w/2,y+h/2],focus_method="title_anchor_navigation",region_verified=False)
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
    labels=[{**r,"text":r["text"][:160],"semantic_kind":semantic_kind(r)} for r in all_labels[:MAX_LABELS]]
    label_map={r["handle"]:r for r in labels}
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
        preview.append({"id":row["handle"],"layer":row["layer"],"z":row["z"],"polygon":{"shell":row["ring"],"holes":row["holes"]},"native_area":row["native_area"],"source_line_ids":row["source_line_ids"],"label_candidates":sorted(matches),"semantic_evidence":face_evidence(row,g,[label_map[i] for i in matches]),"status":"REVIEW_REQUIRED"})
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
        "scope":"Modelspace only; all accepted collector linework, not all CAD entities. Curves flattened; blocks and unsupported entities may be omitted. Exact layer/elevation polygonization. Deck titles are text anchors; focus windows are navigation only, never deck boundaries. Lexical room/access text hypotheses only; no physical wall/room/portal confirmation. Unknown geometry is not free space."}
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
