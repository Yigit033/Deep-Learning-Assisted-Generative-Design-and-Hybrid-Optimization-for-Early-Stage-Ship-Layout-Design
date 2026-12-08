"""Diagnose cited-line omissions using the actual pinned CAD linework.
Geometric support is not semantic room identification or deck admission.
"""
import argparse,json
from pathlib import Path
from .real_geometry_gate import boundary_support,LINE_TOLERANCE_M,MAX_UNSUPPORTED_FRACTION
from .deck_review import prepare,DOCUMENTED_SCALE
from .real_sources import acquire,REVISION
from .metric_geometry import polygon

def reconcile(packet):
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    lines={r["id"]:r for r in packet["linework"]}
    ids=sorted(lines);geometries=[LineString(lines[k]["xy"]) for k in ids];tree=STRtree(geometries)
    faces={r["handle"]:r for r in packet["faces"]};tol=LINE_TOLERANCE_M/DOCUMENTED_SCALE
    rows=[]
    for match in packet["selected_area_matches"]:
        f=faces[match["face_id"]];spec={"shell":f["ring"],"holes":f["holes"]};boundary=polygon(spec).boundary
        cited=f["source_line_ids"]
        old=boundary_support(spec,cited,lines,DOCUMENTED_SCALE) if cited else {"unsupported_fraction":1.,"supported":False}
        # Spatial candidates must actually contribute nonzero boundary coverage.
        nearby=[]
        for idx in tree.query(boundary.buffer(tol)):
            g=geometries[int(idx)]
            if boundary.intersection(g.buffer(tol)).length>1e-8:nearby.append(ids[int(idx)])
        expanded=sorted(set(cited)|set(nearby))
        new=boundary_support(spec,expanded,lines,DOCUMENTED_SCALE) if expanded else old
        if new["unsupported_fraction"]>old["unsupported_fraction"]+1e-8:raise RuntimeError("expanded evidence lost coverage")
        disposition="CITATION_OMISSION_POSSIBLE" if new["supported"] and not old["supported"] else ("LINE_SUPPORT_PRESENT" if new["supported"] else "UNSUPPORTED_AFTER_SOURCE_SEARCH")
        rows.append({"source_row":match["source_row"],"face_id":match["face_id"],"relative_area_error":match["relative_error"],
                     "original_reference_count":len(cited),"additional_nearby_reference_count":len(set(expanded)-set(cited)),
                     "original_unsupported_fraction":old["unsupported_fraction"],"expanded_unsupported_fraction":new["unsupported_fraction"],
                     "disposition":disposition,"reviewed":False,"admitted":False})
    return {"linework_count":len(lines),"candidate_count":len(rows),"candidates":rows,
            "supported_after_search":sum(r["expanded_unsupported_fraction"]<=MAX_UNSUPPORTED_FRACTION for r in rows),
            "reviewed_metric_decks":0,"real_vessel_benchmark_performed":False,
            "note":"Nearby CAD linework may represent unrelated entities; geometrical coverage cannot certify walls, deck identity, functional semantics, scale or reuse rights. No raw coordinates published."}

def run(raw,out,*,academic_noncommercial=False):
    if not academic_noncommercial:raise PermissionError("academic noncommercial acknowledgement required")
    import ezdxf
    paths={};provenance={}
    for k in ("license","metadata","ga_dxf"):paths[k],provenance[k]=acquire(k,Path(raw)/REVISION,academic_noncommercial=True)
    _,packet=prepare(ezdxf.readfile(paths["ga_dxf"]),json.loads(paths["metadata"].read_text(encoding="utf-8")))
    report={"source":packet["source"],"asset_provenance":provenance,**reconcile(packet)}
    out.mkdir(parents=True,exist_ok=True);(out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("REAL_RECONCILIATION "+json.dumps(report,allow_nan=False),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("results/real-source-reconciliation"));p.add_argument("--academic-noncommercial",action="store_true")
    a=p.parse_args();run(a.raw,a.output,academic_noncommercial=a.academic_noncommercial)
if __name__=="__main__":main()
