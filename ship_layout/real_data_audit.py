"""Audit a real civilian vessel reference, without inventing missing geometry."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics
from .real_sources import ASSETS,REVISION,UPSTREAM,LICENSE,LICENSE_URL,ATTRIBUTION,SOURCE_URL,acquire

DIMENSIONS=("length_oa_m","length_bpp_m","breadth_moulded_m","depth_to_1deck_m","depth_to_a_deck_m")
SCHEMA_VERSION="real-reference-v1"

def number(value):
    return type(value) in (int,float) and math.isfinite(value) and value>0

def audit_metadata(data):
    identity=data["vessel_identity"]
    if identity["name"]!="RV Gunnerus":
        raise ValueError("unexpected source vessel")
    dimensions={k:data["main_dimensions"][k] for k in DIMENSIONS}
    if not all(number(v) for v in dimensions.values()):
        raise ValueError("invalid main dimension")
    if dimensions["length_bpp_m"]>dimensions["length_oa_m"]:
        raise ValueError("inconsistent length definitions")
    ga=data["general_arrangement"]
    if not isinstance(ga["decks"],list) or not ga["decks"]:
        raise ValueError("missing deck inventory")
    decks=[]; entries=[]; names=set()
    for di,d in enumerate(ga["decks"]):
        name=d["deck_name"]
        if not isinstance(name,str) or not name.strip() or name in names:
            raise ValueError("invalid or duplicate deck")
        names.add(name)
        if not isinstance(d["spaces"],list):
            raise ValueError("invalid space inventory")
        known=[]
        for si,space in enumerate(d["spaces"]):
            label=space["name"]
            if not isinstance(label,str) or not label.strip():
                raise ValueError("invalid space name")
            value=space.get("area_m2")
            if value is not None and not number(value):
                raise ValueError("invalid area: not positive finite square metres")
            # Preserve duplicate labels as independent source rows, not verified rooms.
            entries.append({"source_row":f"deck-{di:02d}/space-{si:03d}","deck":name,
                            "name":label,"observed_area_m2":value,
                            "area_status":"reported" if value is not None else "unknown",
                            "source_pointer":f"/general_arrangement/decks/{di}/spaces/{si}",
                            "polygon":None,"geometry_verified":False,
                            "training_eligible":False})
            if value is not None:
                known.append(value)
        decks.append({"deck":name,"entries":len(d["spaces"]),"reported_areas":len(known),
                      "unknown_areas":len(d["spaces"])-len(known)})
    areas=[r["observed_area_m2"] for r in entries if r["observed_area_m2"] is not None]
    summary={"vessel":identity["name"],"drawing":identity["based_on_drawing"],
             "dimensions_as_reported_m":dimensions,"decks":decks,"deck_count":len(decks),
             "space_entries":len(entries),"reported_areas":len(areas),
             "unknown_areas":len(entries)-len(areas),
             "reported_area_statistics_m2":{"min":min(areas),"median":statistics.median(areas),"max":max(areas)} if areas else None,
             "verified_polygons":0,"training_eligible":0,
             "area_is_observation_not_design_requirement":True,
             "notes":["Source is an index of one GA drawing, not independently verified geometry.",
                      "Repeated labels and multi-deck entries are not deduplicated or counted as unique physical rooms.",
                      "Missing areas stay null; volume or length values are not converted to floor area.",
                      "Reported A-deck depth conflicts with other drawings; no automatic reconciliation.",
                      "No real-world constraints, structural verification or compliance inferred."]}
    return summary,entries

def audit_dxf(path):
    """Read CAD inventory only. Unit headers are evidence, not scale verification."""
    import ezdxf
    doc=ezdxf.readfile(path)
    msp=doc.modelspace()
    types=Counter(e.dxftype() for e in msp)
    if not types:
        raise ValueError("empty DXF modelspace")
    return {"dxf_version":doc.dxfversion,"insunits_header":doc.header.get("$INSUNITS"),
            "measurement_header":doc.header.get("$MEASUREMENT"),
            "modelspace_entity_count":sum(types.values()),"entity_types":dict(sorted(types.items())),
            "layer_count":len(doc.layers),"block_count":len(doc.blocks),
            "layout_count":len(doc.layouts),"scale_verified":False,
            "geometry_extracted":False,"training_eligible":False,
            "note":"Raw modelspace contains drawing entities, not semantic room polygons. Header units alone do not establish physical scale."}

def run(raw,out,*,academic_noncommercial=False,with_dxf=False):
    if not academic_noncommercial:
        raise PermissionError("non-commercial research acknowledgement required")
    raw=Path(raw)/REVISION
    out=Path(out)
    provenance={}
    paths={}
    for key in ("license","metadata")+(("ga_dxf",) if with_dxf else ()):
        paths[key],provenance[key]=acquire(key,raw,academic_noncommercial=True)
    data=json.loads(paths["metadata"].read_text(encoding="utf-8"))
    summary,entries=audit_metadata(data)
    if (summary["deck_count"],summary["space_entries"],summary["reported_areas"],summary["unknown_areas"])!=(5,38,17,21):
        raise RuntimeError("unexpected inventory at pinned revision")
    report={"schema_version":SCHEMA_VERSION,"source":{"repository":UPSTREAM,"revision":REVISION,
            "url":SOURCE_URL,"license":LICENSE,"license_url":LICENSE_URL,"attribution":ATTRIBUTION,
            "use":"non-commercial academic reference only","assets":provenance},
            "metadata":summary,"dxf":audit_dxf(paths["ga_dxf"]) if with_dxf else None,
            "geometry_gate":"BLOCKED","training_gate":"BLOCKED",
            "commercial_use":"NOT_APPROVED",
            "required_next":["manual CAD scale calibration","reviewed deck/space polygons and topology",
                             "vessel-specific constraint review","independent vessel lineage references"]}
    out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    # Restricted-use local derivative, deliberately outside uploaded aggregate report.
    (out/"space_inventory.local.json").write_text(json.dumps({"source":report["source"],"entries":entries},
        indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("data/processed/gunnerus-audit"))
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    p.add_argument("--with-dxf",action="store_true")
    a=p.parse_args()
    run(a.raw,a.output,academic_noncommercial=a.academic_noncommercial,with_dxf=a.with_dxf)

if __name__=="__main__":
    main()
