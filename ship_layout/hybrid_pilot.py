"""P5.1 integration smoke, NOT a controlled final performance experiment."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter

from .benchmark import pack
from .hybrid import solve_hybrid
from .metrics import archive_metrics
from .ml_baseline import load_development
from .model import parse_scenario
from .rankers import TabularRanker,GraphRanker
from .search import solve
from .suite import pilot_cases

POLICIES=("random","local","handcrafted","ml","gnn")


def run(dataset,ml,gnn,out):
    _,splits=load_development(dataset)
    t=perf_counter()
    tab=TabularRanker(ml/"development-model.joblib",ml/"report.json",trusted=True)
    tab_load=perf_counter()-t
    t=perf_counter()
    graph=GraphRanker(gnn/"gnn-development.pt",gnn/"report.json")
    graph_load=perf_counter()-t
    rankers={"ml":tab,"gnn":graph}
    tiny=pilot_cases()[0]["scenario"]
    impossible=next(r["scenario"] for r in pilot_cases() if r["expected_feasible"] is False)
    # Development-side cases only; choose a moderate-size validation case
    # by deterministic input metadata, never by learned result.
    candidates=[r for r in splits["validation"]["cases"] if r["profile"]==0]
    case=min(candidates,key=lambda r:(len(r["scenario"]["rooms"]),r["scenario"]["id"]))["scenario"]
    rows=[]
    for raw in (tiny,impossible,case):
        s=parse_scenario(raw)
        exact=raw is tiny or raw is impossible
        oracle=solve(s,10000) if exact else None
        if exact and oracle.status!="COMPLETE":
            raise RuntimeError("tiny oracle incomplete")
        for policy in POLICIES:
            r=solve_hybrid(s,policy,ranker=rankers.get(policy),budget=10000 if exact else 300,
                           seconds=None if exact else 5.,seed=7)
            metrics=archive_metrics(s,r.archive)
            if r.work["fallback_count"]:
                raise RuntimeError("unexpected model fallback")
            if exact and (r.status!="COMPLETE" or {q for q,_ in r.archive}!={q for q,_ in oracle.archive}):
                raise RuntimeError("policy changed exact search front")
            row=asdict(r);row["archive"]=pack(s,r.archive)
            row.update(scenario_id=s.id,metrics=metrics,exact_oracle=exact,
                       budget=10000 if exact else 300,seconds=None if exact else 5.)
            rows.append(row)
            print("HYBRID_RUN "+json.dumps({"scenario":s.id,"policy":policy,"status":r.status,
                  "valid":r.work["valid_completed"],"hv":metrics["normalized_hypervolume"],
                  "elapsed_s":r.elapsed_s,"ranking_s":r.work["ranking_s"]}),flush=True)
    report={"schema_version":"0.10","model_load_s":{"ml":tab_load,"gnn":graph_load},
            "policies":list(POLICIES),"runs":rows,"holdout_files_read":False,
            "limitations":"Two tiny exact controls and one development validation case; mixed node/time caps; not a fair performance ranking. Models guide ordering only; no real ship validation."}
    out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/pilot-v3"))
    p.add_argument("--ml",type=Path,default=Path("results/ml-pilot"))
    p.add_argument("--gnn",type=Path,default=Path("results/gnn-pilot"))
    p.add_argument("--output",type=Path,default=Path("results/hybrid-pilot"))
    a=p.parse_args()
    run(a.dataset,a.ml,a.gnn,a.output)

if __name__=="__main__":
    main()
