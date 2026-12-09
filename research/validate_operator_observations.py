"""Validate actual operator facts; probe only new direct files. No training."""
import collections, concurrent.futures, json, math, hashlib, re, urllib.request
import pymupdf
from pathlib import Path
from probe_real_vessel_sources import inspect
ROOT=Path(__file__).parent
def cabin_inventory(url, expected):
    # Actual labelled cabin inventory, source PDF only. Rectangle hits are
    # diagram observations, not inferred room polygons or metric dimensions.
    with urllib.request.urlopen(url,timeout=20) as r:raw=r.read(32*1024*1024+1)
    assert hashlib.sha256(raw).hexdigest()==expected
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
        p=doc[1]
        rects=[item[1] for path in p.get_drawings() for item in path["items"] if item[0]=="re" and item[1].get_area()>0]
        labels=[]
        for word in p.get_text("words"):
            name=word[4]
            if not re.fullmatch(r"(01|02)-\d{2}",name):continue
            box=pymupdf.Rect(word[:4]);point=(box.tl+box.br)/2
            matches=[r for r in rects if r.contains(point)]
            labels.append({"cabin_id":name,"deck":name[:2],"rectangle_hits":len(matches),
              "smallest_containing_rectangle_area_pt2":min((r.get_area() for r in matches),default=None),
              "source_page":2,"metric_geometry":None,"training_eligible":False})
        ids=[r["cabin_id"] for r in labels]
        grouped=collections.defaultdict(list)
        for r in labels:grouped[r["cabin_id"]].append(r)
        cabins=[{"cabin_id":k,"deck":k[:2],"occurrence_count":len(g),"rectangle_hit_counts":[r["rectangle_hits"] for r in g],
                "source_page":2,"identity_status":"multiple_occurrences_review" if len(g)>1 else "single_label_observation",
                "metric_geometry":None,"training_eligible":False} for k,g in sorted(grouped.items())]
        expected_ids={f"01-{i:02d}" for i in range(1,19)}|{f"02-{i:02d}" for i in [1,2,3,4,5,6,8,10,12,14,16]}
        return {"source_sha256":expected,"cabins":cabins,"raw_label_occurrences":len(ids),
                "duplicate_label_ids":[k for k,g in grouped.items() if len(g)>1],
                "deck_counts":dict(collections.Counter(r["deck"] for r in cabins)),
                "reference_text_missing_ids":sorted(expected_ids-set(grouped)),
                "extra_ids":sorted(set(grouped)-expected_ids),"metric_scale_verified":False}
def main():
    d=json.loads((ROOT/"real_operator_observations.json").read_text())
    assert d["synthetic_generated"]==0 and not d["training_eligible"]
    areas=d["areas"]; rel=d["relations"]; fleet=d["fleet"]
    assert all(a["source_area_ft2"]>0 and math.isclose(a["area_m2"],a["source_area_ft2"]*.09290304,rel_tol=1e-12) and a["geometry"] is None and not a["training_eligible"] for a in areas)
    groups=collections.defaultdict(list)
    for a in areas:groups[(a["vessel"],a["space_id"])].append(a)
    assert all(len(g)==1 or (len(g)==2 and all(a["conflict_group"] for a in g)) for g in groups.values())
    assert len(groups)==19 and sum(len(g)==1 for g in groups.values())==18
    assert len({(r["vessel"],r["a"],r["b"],r["type"]) for r in rel})==len(rel)
    assert all(r["observed"] and r["physical_portal_geometry"] is None and not r["training_eligible"] for r in rel)
    assert len({r["vessel"] for r in fleet})==16 and all(r["source_date"]=="2015-08-08" and not r["training_eligible"] for r in fleet)
    assert not any("RCRV"==r["vessel"] or "OCRV"==r["vessel"] for r in fleet)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as p:results=list(p.map(inspect,d["intake"]))
    report={"schema":"real-operator-intake-v1","area_records":len(areas),"distinct_spaces":len(groups),"unambiguous_spaces":sum(len(g)==1 for g in groups.values()),"relation_counts":dict(collections.Counter(r["type"] for r in rel)),"fleet_rows":len(fleet),"results":results,"synthetic_generated":0,"approved_decks":0,"training_admissions":0}
    km=next(r for r in results if r["id"]=="kilo_berthing")
    assert km["acquisition"]=="pdf_parsed"
    report["cabin_inventory"]=cabin_inventory(km["url"],km["sha256"])
    assert report["cabin_inventory"]["cabins"]
    # Repeated labels and mismatches are retained as unresolved evidence, never forced to target counts.
    Path("operator_intake_report.json").write_text(json.dumps(report,indent=2))
    print("OPERATOR_REPORT "+json.dumps(report,separators=(",",":")),flush=True)
if __name__=="__main__":main()
