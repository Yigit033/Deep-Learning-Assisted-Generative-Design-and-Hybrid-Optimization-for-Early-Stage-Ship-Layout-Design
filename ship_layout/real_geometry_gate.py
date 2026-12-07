"""Evidence gate for real civilian deck references; no automatic approval or solver admission."""
import argparse,json
from pathlib import Path
from .deck_review import prepare,verify_trace,DOCUMENTED_SCALE
from .metric_geometry import polygon
from .real_sources import acquire,REVISION,ASSETS
from .suite import canonical_hash

# Measurement tolerances for review diagnostics, not naval regulation.
MAX_UNSUPPORTED_FRACTION=.02
LINE_TOLERANCE_M=.02

def boundary_support(spec,refs,lines,scale):
    """Compare every shell/hole boundary to its cited actual CAD linework."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    if not refs or len(refs)!=len(set(refs)) or any(r not in lines for r in refs):
        raise ValueError("missing or invalid line references")
    g=polygon(spec);boundary=g.boundary
    support=unary_union([LineString(lines[r]["xy"]) for r in refs])
    unsupported=boundary.difference(support.buffer(LINE_TOLERANCE_M/scale)).length
    return {"boundary_length_m":boundary.length*scale,"unsupported_length_m":unsupported*scale,
            "unsupported_fraction":unsupported/boundary.length,
            "supported":unsupported/boundary.length<=MAX_UNSUPPORTED_FRACTION}

def candidate_evidence(packet):
    """Only source-derived candidates with existing area/name evidence, never rooms."""
    faces={f["handle"]:f for f in packet["faces"]}
    lines={r["id"]:r for r in packet["linework"]}
    rows=[]
    for m in packet["selected_area_matches"]:
        f=faces[m["face_id"]]
        result=boundary_support({"shell":f["ring"],"holes":f["holes"]},f["source_line_ids"],lines,DOCUMENTED_SCALE) if f["source_line_ids"] else {"supported":False}
        rows.append({"source_row":m["source_row"],"face_id":m["face_id"],"relative_area_error":m["relative_error"],
                     "line_evidence":result,"reviewed":False})
    return rows

def trace_evidence(packet,trace):
    from shapely.geometry import Point,box
    record=verify_trace(packet,trace)
    lines={r["id"]:r for r in packet["linework"]}
    text={r["handle"]:r for r in packet["texts"]}
    by_row={}
    for link in packet["selected_name_links"]:
        for rid in link["metadata_name_rows"]:
            by_row.setdefault(rid,[]).append(link["text_handle"])
    results=[]
    used_labels=set()
    for role,features in (("boundary",[trace["boundary"]]),("spaces",trace["spaces"]),
                         ("circulation",trace["circulation"]),("exclusions",trace["exclusions"])):
        for f in features:
            line=boundary_support(f["polygon"],f["source_ref"],lines,DOCUMENTED_SCALE)
            entry={"role":role,"id":f["id"],"line_evidence":line}
            if role=="spaces":
                g=polygon(f["polygon"])
                handle=f.get("label_handle")
                entry["label_supported"]=(handle in by_row.get(f["metadata_row"],[]) and handle in text
                                          and handle not in used_labels and g.covers(Point(text[handle]["xy"])))
                if entry["label_supported"]:used_labels.add(handle)
            results.append(entry)
    window=box(*trace["view_bounds"])
    titles=[t for t in packet["selected_titles"] if t["handle"] in text and window.covers(Point(text[t["handle"]]["xy"]))]
    geometry_ok=record["audit"]["geometry_consistent"] and all(r["line_evidence"]["supported"] and r.get("label_supported",True) for r in results)
    # The selected deck title and source-backed boundary must be reviewed together.
    return {"trace_sha256":canonical_hash(trace),"geometry_consistent":geometry_ok,"deck_titles_in_view":len(titles),
            "mapped_spaces":len(record["spaces"]),"deferred_inventory":len(record["unmapped_inventory"]),
            "features":results,"review_status":"AWAITING_QUALIFIED_REVIEW",
            "automated_evidence_pass":bool(geometry_ok and len(titles)==1),
            "training_eligible":False,"benchmark_eligible":False,
            "note":"Line coverage and label containment are necessary diagnostics, not proof of correct wall interpretation, source scale, access topology or engineering adequacy."}

def reference_readiness(registry):
    blockers={"gunnerus":"source-backed crop, usable boundary, space and circulation review",
              "aurora":"metric trace and confirmed reuse basis",
              "polarstern":"physical scale, raster precision and trace review",
              "scillonian_iii":"orientation image, no dimensional source",
              "eureka":"historical domain shift and metric trace review"}
    rows=[]
    for r in registry["sources"]:
        rows.append({"id":r["id"],"status":r["status"],"license":r["license"],
                     "blocker":blockers.get(r["id"],"source asset and metric review outstanding"),
                     "admitted":False})
    return {"references":rows,"catalogued":len(rows),"acquired":sum(r["status"] in ("acquired_previous","acquired_in_ci") for r in rows),
            "reviewed_metric_decks":0,"independent_admitted_lineages":0,"minimum_lineages_for_pilot":2,
            "independent_real_benchmark_ready":False,
            "note":"Registry is a discovery inventory, not an admission authority. No reviewed geometry packet supplied. Multiple decks of one vessel are not independent lineages."}

def run(raw,out,registry,trace_path=None,*,academic_noncommercial=False):
    if not academic_noncommercial:raise PermissionError("academic noncommercial acknowledgement required")
    import ezdxf
    paths={};prov={}
    for k in ("license","metadata","ga_dxf"):
        paths[k],prov[k]=acquire(k,Path(raw)/REVISION,academic_noncommercial=True)
    base,packet=prepare(ezdxf.readfile(paths["ga_dxf"]),json.loads(paths["metadata"].read_text(encoding="utf-8")))
    candidates=candidate_evidence(packet)
    report={"version":"real-geometry-evidence-v1","source":packet["source"],"asset_provenance":prov,
            "candidate_count":len(candidates),"source_rows_with_candidates":len({r["source_row"] for r in candidates}),
            "supported_candidate_count":sum(r["line_evidence"]["supported"] for r in candidates),
            "candidate_evidence":candidates,"inventory_entries":base["inventory_entries"],
            "reference_readiness":reference_readiness(json.loads(registry.read_text())),
            "trace_supplied":trace_path is not None,"actual_real_layout_benchmark_performed":False}
    if trace_path is not None:
        report["trace_evidence"]=trace_evidence(packet,json.loads(trace_path.read_text()))
    out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("REAL_GEOMETRY_GATE "+json.dumps(report,allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("results/real-geometry-gate"))
    p.add_argument("--registry",type=Path,default=Path("data/reference_registry.json"))
    p.add_argument("--trace",type=Path)
    p.add_argument("--academic-noncommercial",action="store_true")
    a=p.parse_args();run(a.raw,a.output,a.registry,a.trace,academic_noncommercial=a.academic_noncommercial)
if __name__=="__main__":main()
