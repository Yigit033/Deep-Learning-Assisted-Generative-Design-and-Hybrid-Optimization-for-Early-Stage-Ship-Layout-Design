"""Unreviewed planar linework reconstruction for civilian academic CAD references."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .cad_semantics import text_rows,dimensions,deck_title_candidates,matches
from .real_data_audit import audit_metadata
from .real_sources import acquire,REVISION,ASSETS,ATTRIBUTION,LICENSE,SOURCE_URL

VERSION="cad-topology-v1"
from .cad_linework import (  # noqa: F401  moved to the product module
    SUPPORTED,
    MAX_ENTITIES,
    MAX_VERTICES,
    MAX_GROUP_LINES,
    MAX_FACES,
    MAX_DEPTH,
    MAX_ROOT_VISITS,
    MAX_ROOT_VERTICES,
    ExpansionLimit,
    collect,
    window_subset,
    reconstruct,
)


def scale_diagnostics(dims):
    # Generated native measurements and numeric overrides do not define physical units.
    return {"dimension_count":len(dims),
            "planar_span_candidates":sum("native_span" in r for r in dims),
            "explicit_unit_candidates":sum(r["anchor"] is not None for r in dims),
            "scale_verified":False,
            "note":"Independent physical spans and a human-reviewed view remain mandatory."}


def build(doc,metadata,*,view=None):
    _,inventory=audit_metadata(metadata)
    texts=text_rows(doc);dims=dimensions(doc)
    titles=deck_title_candidates(texts,inventory)
    records,stats=collect(doc)
    crossing=0
    if view is not None:
        if view["revision"]!=REVISION or view["git_blob"]!=ASSETS["ga_dxf"].git_blob:
            raise ValueError("view/source mismatch")
        records,crossing=window_subset(records,view["bounds"],view["layers"])
        x0,y0,x1,y1=view["bounds"]
        texts=[t for t in texts if x0<=t["xy"][0]<=x1 and y0<=t["xy"][1]<=y1]
        titles=deck_title_candidates(texts,inventory)
    faces,diagnostics=reconstruct(records,merge_layers=view is not None)
    links=matches(texts,faces,inventory)
    scale_votes=Counter()
    for l in links:
        for scale in {h["meters_per_unit"] for c in l["candidates"] for h in c["area_scale_hypotheses"]}:
            scale_votes[str(scale)]+=1
    report={"schema_version":VERSION,"linework_stats":stats,
            "linework_used":len(records),"layer_elevation_groups":len(diagnostics),
            "skipped_groups":sum(g["status"]!="COMPLETE" for g in diagnostics),
            "polygonized_face_candidates":len(faces),
            "faces_with_source_refs":sum(bool(r["source_line_ids"]) for r,_ in faces),
            "cut_edges":sum(g.get("cut_edges",0) for g in diagnostics),
            "dangles":sum(g.get("dangles",0) for g in diagnostics),
            "invalid_rings":sum(g.get("invalid_rings",0) for g in diagnostics),
            "deck_title_candidates":len(titles),"analyst_view_supplied":view is not None,
            "crossing_lines_excluded":crossing,
            "relevant_labels_with_face":sum(bool(l["candidates"]) for l in links),
            "area_scale_hypotheses":dict(sorted(scale_votes.items())),
            "calibration":scale_diagnostics(dims),
            "verified_deck_polygons":0,"verified_room_polygons":0,
            "geometry_gate":"AWAITING_HUMAN_REVIEW","training_gate":"BLOCKED",
            "limitations":"Native drawing coordinates, not metric; exact noding only; all faces including furniture/symbols are unreviewed; no automatic deck segmentation; nested block support is partial."}
    packet={"source":{"revision":REVISION,"git_blob":ASSETS["ga_dxf"].git_blob,
                       "license":LICENSE,"attribution":ATTRIBUTION,"url":SOURCE_URL},
            "view":view,"linework":[r for r,_ in records],"faces":[r for r,_ in faces],
            "diagnostics":diagnostics,"titles":titles,"dimensions":dims,"texts":texts,
            "label_matches":links}
    return report,packet


def run(raw,out,*,academic_noncommercial=False,view_path=None):
    import ezdxf
    if not academic_noncommercial:
        raise PermissionError("explicit non-commercial research acknowledgement required")
    paths={};assets={}
    for key in ("license","metadata","ga_dxf"):
        paths[key],assets[key]=acquire(key,Path(raw)/REVISION,academic_noncommercial=True)
    view=json.loads(Path(view_path).read_text(encoding="utf-8")) if view_path else None
    report,packet=build(ezdxf.readfile(paths["ga_dxf"]),
                         json.loads(paths["metadata"].read_text(encoding="utf-8")),view=view)
    report["source"]={**packet["source"],"assets":assets}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"topology.local.json").write_text(json.dumps(packet,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("data/processed/gunnerus-topology"))
    p.add_argument("--view",type=Path)
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    a=p.parse_args()
    run(a.raw,a.output,academic_noncommercial=a.academic_noncommercial,view_path=a.view)

if __name__=="__main__":
    main()
