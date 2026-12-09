"""Bounded, local, review-only GAP diagnostics. No semantic or solver admission."""
import argparse,hashlib,json,math
from pathlib import Path
from collections import Counter
from .cad_import import MAX_BYTES,UNITS
from .cad_topology import collect,reconstruct
from .cad_semantics import text_rows

MAX_MODELSPACE=40000
MAX_PREVIEW_VERTICES=30000
MAX_PREVIEW_FACES=300
MAX_LABELS=500
MAX_REFS=10000

def review(path):
    import ezdxf
    from shapely.geometry import Point
    path=Path(path)
    if not 0<path.stat().st_size<=MAX_BYTES:raise ValueError("CAD file is empty or exceeds 64 MiB")
    doc=ezdxf.readfile(path)
    model=doc.modelspace()
    if len(model)>MAX_MODELSPACE:raise ValueError("GAP review entity limit exceeded; export one deck")
    records,stats=collect(doc)
    faces,diagnostics=reconstruct(records)
    all_labels=text_rows(doc)
    labels=[{**r,"text":r["text"][:160]} for r in all_labels[:MAX_LABELS]]
    used=0;refs_used=0;preview=[];lines=[]
    for row,g in faces:
        size=len(row["ring"])+sum(len(h) for h in row["holes"])
        if len(preview)>=MAX_PREVIEW_FACES or used+size>MAX_PREVIEW_VERTICES or refs_used+len(row["source_line_ids"])>MAX_REFS:continue
        matches=[r["handle"] for r in labels if abs(r["z"]-row["z"])<1e-6 and g.covers(Point(r["xy"]))]
        preview.append({"id":row["handle"],"layer":row["layer"],"z":row["z"],"polygon":{"shell":row["ring"],"holes":row["holes"]},"native_area":row["native_area"],"source_line_ids":row["source_line_ids"],"label_candidates":matches,"status":"REVIEW_REQUIRED"})
        used+=size;refs_used+=len(row["source_line_ids"])
    for r,_ in records:
        if used+len(r["xy"])>MAX_PREVIEW_VERTICES:continue
        lines.append(r);used+=len(r["xy"])
    result={"schema":"gap-review-v1","sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
        "dxf_version":doc.dxfversion,"insunits":doc.units,"meters_per_unit":UNITS.get(doc.units),
        "entity_count":len(model),"entity_types":dict(Counter(e.dxftype() for e in model)),
        "linework_count":len(records),"face_count":len(faces),"label_count":len(all_labels),
        "lines":lines,"faces":preview,"labels":labels,"topology_stats":stats,
        "diagnostics":diagnostics,"preview_truncated":len(lines)<len(records) or len(preview)<len(faces) or len(labels)<len(all_labels),
        "engineering_approved":False,"optimization_eligible":False,"training_eligible":False,
        "scope":"Modelspace only. Exact layer/elevation polygonization; curves flattened. No wall/room/portal classification. Preview may omit entities; unknown geometry is not free space."}
    # Strict JSON and a bounded response. Do not publish incomplete evidence as full geometry.
    payload=json.dumps(result,allow_nan=False,separators=(",",":")).encode()
    if len(payload)>8*1024*1024:raise ValueError("GAP review output limit exceeded; export one deck with fewer layers")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    try:a.output.write_text(json.dumps(review(a.source),allow_nan=False,separators=(",",":")),encoding="utf-8")
    except Exception as e:
        a.output.write_text(json.dumps({"error":str(e)[:350]}),encoding="utf-8");raise SystemExit(2)
if __name__=="__main__":main()
