"""Optimization-first engineering smoke tests, frozen models only."""
import argparse
from dataclasses import asdict
import copy
import json
from pathlib import Path
from .engineering import compile_engineering,domain_counts
from .hybrid import solve_hybrid
from .metrics import archive_metrics
from .rankers import TabularRanker
from .design_preview import svg

def run(out,ml):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    data=json.loads(Path("examples/engineering_deck.json").read_text(encoding="utf-8"))
    ranker=TabularRanker(ml/"development-model.joblib",ml/"report.json",trusted=True)
    c=compile_engineering(data["design"],data["requirements"])
    counts=domain_counts(c)
    rows=[]
    for method in ("local","handcrafted","ml"):
        r=solve_hybrid(c.scenario,method,ranker=ranker if method=="ml" else None,
                       budget=1000,seconds=15.,seed=7,optimized=True,constraints=c)
        metrics=archive_metrics(c.scenario,r.archive)
        designs=[{"objectives":list(score),"placements":[asdict(p) for p in layout],
                  "audit":c.validate(layout)} for score,layout in r.archive]
        (out/f"{method}.svg").write_text(svg(c.scenario,r.archive,method+" | engineering demo",c.raw,c.mapping),encoding="utf-8")
        row={"method":method,"status":r.status,"elapsed_s":r.elapsed_s,
             "work":r.work,"metrics":metrics,"designs":designs}
        rows.append(row)
        print("ENGINEERING_RUN "+json.dumps({"method":method,"status":r.status,"metrics":metrics,
             "valid_completed":r.work["valid_completed"],"elapsed_s":r.elapsed_s},allow_nan=False),flush=True)
    # Deliberately impossible contact constraint, no artificial proof from timeout.
    bad=copy.deepcopy(data["requirements"]);bad["rooms"]["cabin_a"]["min_contact_m"]=20.
    impossible=compile_engineering(data["design"],bad)
    r=solve_hybrid(impossible.scenario,"local",budget=1000,optimized=True,constraints=impossible)
    if r.status!="COMPLETE" or r.archive:
        raise RuntimeError("infeasible control not exhausted")
    control={"status":r.status,"archive_size":len(r.archive),"attempts":r.work["attempts"]}
    report={"schema_version":"0.19","rule_version":data["requirements"]["rule_version"],
            "domain_counts":counts,"runs":rows,"infeasible_control":control,"requirements":data["requirements"],
            "mapping":c.mapping,"real_vessel_geometry_used":False,"holdout_files_read":False,
            "warning":"Synthetic pilot, fixed rectangle corridor, grid room rectangles. Frozen toy-domain ML only. No actual door, regulatory or real-vessel claim."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("ENGINEERING_CONTROL "+json.dumps({"domain_counts":counts,"infeasible":control}),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("results/engineering-pilot"))
    p.add_argument("--ml",type=Path,default=Path("results/ml-pilot"))
    a=p.parse_args();run(a.output,a.ml)
if __name__=="__main__":main()
