"""Single-deck evidence and analyst trace validation, never automatic approval."""
import argparse
from collections import Counter
from html import escape
import json
from math import hypot,isfinite
from pathlib import Path
import re

from .cad_topology import build
from .cad_semantics import normal
from .metric_geometry import calibrate,audit_deck,point
from .real_sources import acquire,REVISION,ASSETS,ATTRIBUTION,LICENSE,SOURCE_URL

DECK="1-Deck"
DOCUMENTED_SCALE=.001
UNIT_SOURCE=f"https://github.com/shiplab/gunnerus/blob/{REVISION}/README.md"
VERSION="single-deck-review-v1"


def dimension_evidence(rows):
    """Compare printed numeric overrides against documented mm, not auto-dim text."""
    evidence=[]
    for r in rows:
        span=r.get("native_span")
        if not isinstance(span,(int,float)) or not isfinite(span) or span<=0:
            continue
        text=r["text"].strip()
        if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?",text):
            continue
        length=float(text.replace(",","."))
        if length<=0:
            continue
        evidence.append({"handle":r["handle"],"native_span":span,"printed_mm_hypothesis":length,
                         "relative_error":abs(span/length-1),"endpoints":r["endpoints"]})
    return evidence


def prepare(doc,metadata):
    report,packet=build(doc,metadata)
    rows=[r for r in metadata["general_arrangement"]["decks"] if r["deck_name"]==DECK]
    if len(rows)!=1:
        raise ValueError("selected deck not uniquely present")
    # Stable source-row IDs from the original metadata, retaining repeated labels.
    di=metadata["general_arrangement"]["decks"].index(rows[0])
    inventory=[]
    for i,space in enumerate(rows[0]["spaces"]):
        inventory.append({"id":f"deck-{di:02d}/space-{i:03d}","name":space["name"],
                          "observed_area_m2":space.get("area_m2"),
                          "sfi_subgroup":space.get("sfi_subgroup"),
                          "status":"UNREVIEWED"})
    titles=[t for t in packet["titles"] if t["deck_label_hypothesis"]==DECK]
    ids={r["id"] for r in inventory}
    related=[l for l in packet["label_matches"] if ids.intersection(l["metadata_name_rows"])]
    face_map={f["handle"]:f for f in packet["faces"]}
    known=[]
    for l in related:
        for row in inventory:
            if row["id"] not in l["metadata_name_rows"] or row["observed_area_m2"] is None:
                continue
            for c in l["candidates"]:
                area=c["native_area"]*DOCUMENTED_SCALE**2
                error=abs(area-row["observed_area_m2"])/row["observed_area_m2"]
                if error<=.10:
                    known.append({"source_row":row["id"],"text_handle":l["text_handle"],
                                  "face_id":c["handle"],"computed_area_m2_hypothesis":area,
                                  "relative_error":error})
    evidence=dimension_evidence(packet["dimensions"])
    areas=[r["observed_area_m2"] for r in inventory if r["observed_area_m2"] is not None]
    result={"schema_version":VERSION,"source":packet["source"],"selected_deck":DECK,
            "unit_evidence":{"documented_meters_per_unit":DOCUMENTED_SCALE,"source_url":UNIT_SOURCE,
                             "header_units":doc.header.get("$INSUNITS"),
                             "printed_numeric_span_candidates":len(evidence),
                             "within_half_percent":sum(r["relative_error"]<=.005 for r in evidence),
                             "physical_scale_verified":False},
            "inventory_entries":len(inventory),"reported_areas":len(areas),
            "missing_areas":len(inventory)-len(areas),"sum_reported_areas_m2":sum(areas),
            "deck_title_candidates":len(titles),
            "metadata_name_matches":len(related),
            "distinct_source_rows_with_name_match":len({i for l in related for i in l["metadata_name_rows"] if i in ids}),
            "name_labels_with_face":sum(bool(l["candidates"]) for l in related),
            "area_consistent_name_face_pairs":len(known),
            "source_rows_with_area_consistent_face":len({r["source_row"] for r in known}),
            "verified_boundary":False,"verified_spaces":0,"geometry_gate":"AWAITING_REVIEW",
            "training_gate":"BLOCKED",
            "limitations":"Documented units are not same-view scale validation. Candidate matches use full sheet, not an accepted deck crop. Missing geometry is not imputed."}
    packet["selected_deck"]=DECK
    packet["selected_inventory"]=inventory
    packet["selected_titles"]=titles
    packet["selected_name_links"]=related
    packet["selected_area_matches"]=known
    packet["dimension_evidence"]=evidence
    return result,packet


def verify_trace(packet,trace):
    """Check analyst-drawn native polygons against source coverage and metric audit.

    A trace is an annotation, not an inferred source truth. The supplied dimension
    values require qualified review even when their numerical residuals pass.
    """
    if trace["revision"]!=REVISION or trace["git_blob"]!=ASSETS["ga_dxf"].git_blob or trace["deck"]!=DECK:
        raise ValueError("wrong trace source or deck")
    from shapely.geometry import Point,LineString,box
    from shapely.strtree import STRtree
    bounds=trace["view_bounds"]
    if len(bounds)!=4 or any(type(v) not in (int,float) or not isfinite(v) for v in bounds) or bounds[0]>=bounds[2] or bounds[1]>=bounds[3]:
        raise ValueError("invalid view bounds")
    window=box(*bounds)
    # Reference spans are checked against actual drawing linework, not arbitrary coordinates.
    lines={r["id"]:LineString(r["xy"]) for r in packet["linework"]}
    view_lines=[g for g in lines.values() if window.intersects(g)]
    index=STRtree(view_lines)
    for a in trace["anchors"]:
        for p in (a["start"],a["end"]):
            q=Point(point(p))
            if not window.covers(q) or len(index.query(q,predicate="dwithin",distance=2.))==0:
                raise ValueError("anchor endpoint unsupported by selected drawing view")
        if not isinstance(a.get("source_ref"),str) or not a["source_ref"].strip():
            raise ValueError("printed dimension or frame reference required")
    frame=calibrate(trace["anchors"],trace["origin"],trace["axis_point"])
    if abs(frame.meters_per_unit/DOCUMENTED_SCALE-1)>.005:
        raise ValueError("calibration contradicts published drawing units")
    if not window.covers(Point(point(trace["origin"]))) or not window.covers(Point(point(trace["axis_point"]))):
        raise ValueError("local axes outside selected view")
    inventory={r["id"]:r for r in packet["selected_inventory"]}
    accounted=set()
    def feature(f,role):
        refs=f["source_ref"]
        if not isinstance(refs,list) or not refs or len(refs)!=len(set(refs)) or any(r not in lines or not window.intersects(lines[r]) for r in refs):
            raise ValueError("unknown or out-of-view source line reference")
        raw=f["polygon"]
        def ring(values):
            pts=[point(p) for p in values]
            if not all(window.covers(Point(p)) for p in pts):
                raise ValueError("trace outside selected view")
            return [list(frame.transform(p)) for p in pts]
        result={"id":f["id"],"source_ref":refs,"polygon":{"shell":ring(raw["shell"]),
                "holes":[ring(h) for h in raw["holes"]]}}
        if role=="spaces":
            row=f["metadata_row"]
            if row not in inventory or row in accounted:
                raise ValueError("unknown or duplicate metadata row")
            accounted.add(row)
            result.update(name=inventory[row]["name"],metadata_row=row,
                          observed_area_m2=inventory[row]["observed_area_m2"])
        return result
    record={"schema_version":"metric-deck-v1","source_kind":"cad_candidate","units":"m",
            "frame":"local_xy_right_handed","deck_id":DECK,"source":packet["source"],
            "calibration":{"meters_per_unit":frame.meters_per_unit,"relative_residuals":list(frame.residuals),
                           "anchors":trace["anchors"],"reviewed":False},
            "boundary":feature(trace["boundary"],"boundary")}
    for role in ("spaces","circulation","exclusions"):
        record[role]=[feature(f,role) for f in trace[role]]
    deferred=trace["unmapped_inventory"]
    for row in deferred:
        rid=row["metadata_row"]
        if rid not in inventory or rid in accounted or not isinstance(row.get("reason"),str) or not row["reason"].strip():
            raise ValueError("invalid unmapped inventory disposition")
        accounted.add(rid)
    if accounted!=set(inventory):
        raise ValueError("every source inventory row needs a disposition")
    if not record["spaces"] or not record["circulation"]:
        raise ValueError("at least one mapped space and circulation polygon required")
    record["unmapped_inventory"]=deferred
    record["audit"]=audit_deck(record)
    record["review_status"]="AWAITING_QUALIFIED_REVIEW"
    record["training_eligible"]=False
    record["limitations"]="Source lines must exist in the view; trace-to-line coverage and semantic correctness are not established by this check. Numeric calibration is not physical certification."
    return record


def local_html(packet):
    """Zoomable browser SVG of the full linework; local-only source annotation aid."""
    lines=packet["linework"]
    coords=[p for r in lines for p in r["xy"]]
    x0=min(p[0] for p in coords);x1=max(p[0] for p in coords)
    y0=min(p[1] for p in coords);y1=max(p[1] for p in coords)
    w=max(x1-x0,1);h=max(y1-y0,1);font=max(w,h)/180
    selected={l["text_handle"] for l in packet["selected_name_links"]}
    selected.update(t["handle"] for t in packet["selected_titles"])
    out=['<!doctype html><meta charset="utf-8"><title>1-Deck review — unverified</title>',
         '<style>body{font:15px system-ui;margin:24px}svg{background:white;border:1px solid #aaa;width:100%;height:auto}code{overflow-wrap:anywhere}</style>',
         '<h1>Gunnerus 1-Deck — unreviewed drawing evidence</h1>',
         '<p>Non-commercial academic reference. Browser zoom or original CAD viewer; blue labels are possible selected-deck labels across the full sheet. No approved crop.</p>',
         '<p>'+escape(ATTRIBUTION+" | "+LICENSE+" | "+SOURCE_URL)+'</p>',
         f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {-y1} {w} {h}">']
    for r in lines:
        pts=" ".join(f"{x},{-y}" for x,y in r["xy"])
        out.append(f'<polyline points="{pts}" fill="none" stroke="#64748b" stroke-width="{font/20}"><title>{escape(r["id"]+" | "+r["layer"])}</title></polyline>')
    for t in packet["texts"]:
        if t["handle"] in selected:
            x,y=t["xy"]
            out.append(f'<text x="{x}" y="{-y}" font-size="{font}" fill="#1d4ed8">{escape(t["text"][:100])}</text>')
    out.append("</svg><h2>Inventory — no verified polygons</h2><table border=1><tr><th>ID</th><th>Name</th><th>Reported m²</th></tr>")
    for r in packet["selected_inventory"]:
        out.append("<tr>"+"".join("<td>"+escape(str(v))+"</td>" for v in (r["id"],r["name"],r["observed_area_m2"]))+"</tr>")
    return "\n".join(out+["</table>"])


def run(raw,out,*,academic_noncommercial=False,trace_path=None):
    import ezdxf
    if not academic_noncommercial:
        raise PermissionError("explicit non-commercial research acknowledgement required")
    paths={};assets={}
    for key in ("license","metadata","ga_dxf"):
        paths[key],assets[key]=acquire(key,Path(raw)/REVISION,academic_noncommercial=True)
    report,packet=prepare(ezdxf.readfile(paths["ga_dxf"]),
                          json.loads(paths["metadata"].read_text(encoding="utf-8")))
    report["source"]["assets"]=assets
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"deck-review.local.json").write_text(json.dumps(packet,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (out/"deck-review.local.html").write_text(local_html(packet),encoding="utf-8")
    if trace_path:
        candidate=verify_trace(packet,json.loads(Path(trace_path).read_text(encoding="utf-8")))
        (out/"metric-deck.local.json").write_text(json.dumps(candidate,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        report["trace_geometry_consistent"]=candidate["audit"]["geometry_consistent"]
        report["trace_mapped_spaces"]=len(candidate["spaces"])
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("data/processed/gunnerus-1deck"))
    p.add_argument("--trace",type=Path)
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    a=p.parse_args()
    run(a.raw,a.output,academic_noncommercial=a.academic_noncommercial,trace_path=a.trace)

if __name__=="__main__":
    main()
