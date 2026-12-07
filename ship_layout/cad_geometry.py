"""Pinned CAD survey and explicit entity-selection extraction."""
import argparse
from collections import Counter
import json
from pathlib import Path
from math import isfinite

from .metric_geometry import calibrate,audit_deck
from .real_sources import acquire,REVISION,ASSETS,ATTRIBUTION,LICENSE,SOURCE_URL

def closed_candidate(e):
    kind=e.dxftype()
    return (kind=="LWPOLYLINE" and e.closed) or (
        kind=="POLYLINE" and e.is_2d_polyline and e.is_closed)

def survey(doc):
    """Count drawing primitives, not compartments. No raw geometry in report."""
    msp=doc.modelspace()
    kinds=Counter(); layers=Counter(); dimtypes=Counter()
    closed=0
    for e in msp:
        kinds[e.dxftype()]+=1
        if closed_candidate(e):
            closed+=1; layers[e.dxf.layer]+=1
        if e.dxftype()=="DIMENSION":
            dimtypes[str(e.dimtype)]+=1
    return {"modelspace_entities":sum(kinds.values()),"entity_types":dict(sorted(kinds.items())),
            "closed_2d_polyline_candidates":closed,"candidate_layers_count":len(layers),
            "dimension_entities":sum(dimtypes.values()),"dimension_types":dict(sorted(dimtypes.items())),
            "insunits_header":doc.header.get("$INSUNITS"),"scale_verified":False,
            "semantic_geometry_verified":False,
            "note":"Top-level closed polylines may be symbols, furniture, outlines or unrelated drawing views. Nested blocks and open linework are not resolved."}

def extract_ring(doc,handle,frame,*,chord_tolerance_m=.002):
    from ezdxf.path import make_path
    if not 0<chord_tolerance_m<=.01:
        raise ValueError("invalid flattening tolerance")
    e=doc.entitydb.get(handle)
    if e is None or not closed_candidate(e) or e.dxf.owner!=doc.modelspace().layout_key:
        raise ValueError("selected handle must be a closed top-level 2D polyline")
    path=make_path(e)
    vertices=list(path.flattening(distance=chord_tolerance_m/frame.meters_per_unit,segments=8))
    if not vertices or any(not all(isfinite(v) for v in p) or abs(p.z-vertices[0].z)*frame.meters_per_unit>1e-6 for p in vertices):
        raise ValueError("nonplanar or invalid source geometry")
    ring=[list(frame.transform((v.x,v.y))) for v in vertices]
    from math import hypot
    if hypot(ring[0][0]-ring[-1][0],ring[0][1]-ring[-1][1])>1e-6:
        raise ValueError("closed entity path does not close")
    ring[-1]=ring[0].copy()
    return ring

def extract(doc,selection):
    """Explicit analyst selection, always unreviewed; does not auto-label rooms."""
    if selection["revision"]!=REVISION or selection["git_blob"]!=ASSETS["ga_dxf"].git_blob:
        raise ValueError("selection/source revision mismatch")
    frame=calibrate(selection["anchors"],selection["origin"],selection["axis_point"])
    seen=set()
    def feature(f):
        handles=[f["shell_handle"]]+f.get("hole_handles",[])
        if len(handles)!=len(set(handles)) or seen.intersection(handles):
            raise ValueError("source handle reused")
        seen.update(handles)
        return {"id":f["id"],"source_ref":handles,
                "polygon":{"shell":extract_ring(doc,handles[0],frame),
                           "holes":[extract_ring(doc,h,frame) for h in handles[1:]]},
                "observed_area_m2":f.get("observed_area_m2")}
    result={"schema_version":"metric-deck-v1","source_kind":"cad_candidate","units":"m",
            "frame":"local_xy_right_handed","source":{"revision":REVISION,"git_blob":ASSETS["ga_dxf"].git_blob,
                "url":SOURCE_URL,"license":LICENSE,"attribution":ATTRIBUTION},
            "deck_id":selection["deck_id"],"calibration":{"meters_per_unit":frame.meters_per_unit,
                "relative_residuals":list(frame.residuals),"anchors":selection["anchors"],
                "origin":list(frame.origin),"axis":list(frame.axis),"reviewed":False},
            "boundary":feature(selection["boundary"])}
    for role in ("spaces","circulation","exclusions"):
        result[role]=[feature(f) for f in selection[role]]
    result["audit"]=audit_deck(result)
    return result

def run(raw,out,selection_path=None,*,academic_noncommercial=False):
    import ezdxf
    if not academic_noncommercial:
        raise PermissionError("explicit research-only acknowledgement required")
    path,identity=acquire("ga_dxf",Path(raw)/REVISION,academic_noncommercial=True)
    doc=ezdxf.readfile(path)
    report={"source":{"revision":REVISION,"asset":identity,"license":LICENSE,
                      "attribution":ATTRIBUTION,"url":SOURCE_URL},
            "survey":survey(doc),"geometry_gate":"BLOCKED","training_gate":"BLOCKED"}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if selection_path:
        selected=extract(doc,json.loads(Path(selection_path).read_text(encoding="utf-8")))
        (out/"deck.local.json").write_text(json.dumps(selected,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        report["candidate_geometry_consistent"]=selected["audit"]["geometry_consistent"]
        report["geometry_gate"]="AWAITING_HUMAN_REVIEW"
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("data/processed/gunnerus-geometry"))
    p.add_argument("--selection",type=Path)
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    a=p.parse_args()
    run(a.raw,a.output,a.selection,academic_noncommercial=a.academic_noncommercial)

if __name__=="__main__":
    main()
