"""Validate actual operator facts; probe only new direct files. No training."""
import collections, concurrent.futures, json, math
from pathlib import Path
from probe_real_vessel_sources import inspect
ROOT=Path(__file__).parent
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
    Path("operator_intake_report.json").write_text(json.dumps(report,indent=2))
    print("OPERATOR_REPORT "+json.dumps(report,separators=(",",":")),flush=True)
if __name__=="__main__":main()
