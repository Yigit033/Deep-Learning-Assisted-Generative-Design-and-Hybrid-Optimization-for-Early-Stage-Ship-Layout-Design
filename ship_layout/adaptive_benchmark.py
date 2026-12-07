"""Development stress test for bounded adaptive search, frozen V2 model."""
import argparse,json,statistics
from dataclasses import asdict
from pathlib import Path
from random import Random
from .adaptive_policy import AdaptiveConfig
from .metric_benchmark import select_cases,execute,TimedFront
from .engineering_feature_audit import load,FROZEN_SOURCE,FROZEN_HASH
from .engineering import compile_engineering
from .metric_rankers import MetricModels
from .metrics import archive_metrics
from .hybrid import solve_hybrid
from .real_area_calibration import observations,scenario
from .real_sources import acquire,REVISION
from .suite import canonical_hash
from .design_preview import svg

METHODS=("local","pairwise","gnn","nsga2","adaptive_pairwise","adaptive_gnn")
LIMITS=(.5,2.)
SEEDS=(7,19)
CONFIG=AdaptiveConfig()

def adaptive_run(c,models,method,seconds,seed,*,config=CONFIG,budget=10**12):
    mode="gnn" if method=="adaptive_gnn" else "ml"
    front=TimedFront(seconds)
    r=solve_hybrid(c.scenario,mode,ranker=models.ranker(c,"gnn" if mode=="gnn" else "pairwise"),
                   seconds=seconds,budget=budget,seed=seed,optimized=True,constraints=c,
                   on_incumbent=front,adaptive=config)
    if r.work["fallback_count"]:raise RuntimeError("unexpected error fallback")
    if not front.late and front.result()!=r.archive:raise RuntimeError("observer mismatch")
    for _,layout in r.archive:c.validate(layout)
    if r.status=="COMPLETE" and not r.archive:raise RuntimeError("constructive witness contradiction")
    return {"status":r.status,"elapsed_s":r.elapsed_s,"first_feasible_s":front.first,
            "metrics":archive_metrics(c.scenario,front.result()),"work":r.work,
            "late_incumbents":front.late,"audited_returned_layouts":len(r.archive)},front.result()

def run(dataset,model_dir,raw,out,*,academic_noncommercial=False):
    if not academic_noncommercial:raise PermissionError("academic noncommercial acknowledgement required")
    import torch
    import pymoo.optimize,pymoo.algorithms.moo.nsga2
    torch.set_num_threads(1)
    _,_,splits=load(dataset,FROZEN_SOURCE,require_ready=True)
    models=MetricModels(model_dir,trusted=True)
    ordinary=[compile_engineering(r["design"],r["requirements"]) for r in select_cases(splits["validation"]["cases"])]
    p,prov=acquire("metadata",Path(raw)/REVISION,academic_noncommercial=True)
    obs=observations(json.loads(p.read_text(encoding="utf-8")))
    stress=[scenario(obs,i)[0] for i in range(12)]
    out.mkdir(parents=True,exist_ok=True);preview=out/"previews";preview.mkdir(exist_ok=True)
    rows=[]
    blocks=[(kind,c,limit,seed) for kind,cases in (("v2_validation",ordinary),("area_conditioned",stress))
            for c in cases for limit in LIMITS for seed in SEEDS]
    Random(617).shuffle(blocks)
    for i,(kind,c,limit,seed) in enumerate(blocks):
        methods=list(METHODS);Random(617+i).shuffle(methods)
        for method in methods:
            if method.startswith("adaptive_"):r,front=adaptive_run(c,models,method,limit,seed)
            else:r,front=execute(c,models,method,"wall",limit,seed)
            row={"kind":kind,"case":c.scenario.id,"limit":limit,"seed":seed,"method":method,
                 "status":r["status"],"elapsed_s":r["elapsed_s"],"first_s":r["first_feasible_s"],
                 "hv":r["metrics"]["normalized_hypervolume"],"feasible":r["metrics"]["has_feasible"],
                 "late":r["late_incumbents"],"audited":r["audited_returned_layouts"],"work":r["work"]}
            rows.append(row)
            if kind=="v2_validation" and limit==2 and seed==7:
                (preview/f"{c.scenario.id}-{method}.svg").write_text(svg(c.scenario,front,f"{method} | {limit}s",c.raw,c.mapping),encoding="utf-8")
        print(f"ADAPTIVE_PROGRESS {i+1}/{len(blocks)}",flush=True)
    summary=[]
    for kind in ("v2_validation","area_conditioned"):
        for limit in LIMITS:
            for method in METHODS:
                rr=[r for r in rows if (r["kind"],r["limit"],r["method"])==(kind,limit,method)]
                first=[r["first_s"] for r in rr if r["feasible"]]
                local={(r["case"],r["seed"]):r for r in rows if r["kind"]==kind and r["limit"]==limit and r["method"]=="local"}
                item={"kind":kind,"limit":limit,"method":method,"runs":len(rr),"feasible_runs":len(first),
                      "mean_hv":statistics.mean(r["hv"] for r in rr),
                      "mean_delta_local":statistics.mean(r["hv"]-local[r["case"],r["seed"]]["hv"] for r in rr),
                      "median_first_s_success_only":statistics.median(first) if first else None,
                      "restricted_mean_first_s":statistics.mean(r["first_s"] if r["first_s"] is not None else limit for r in rr),
                      "median_elapsed_s":statistics.median(r["elapsed_s"] for r in rr),
                      "overruns":sum(r["elapsed_s"]-limit>max(.01,.05*limit) for r in rr),
                      "late_incumbents":sum(r["late"] for r in rr),
                      "audited_layouts":sum(r["audited"] for r in rr),
                      "median_ranking_s":statistics.median(r["work"].get("ranking_s",0) for r in rr),
                      "median_setup_s":statistics.median(r["work"].get("setup_s",0) for r in rr) if method!="nsga2" else None,
                      "ai_successful_calls":sum(r["work"].get("adaptive_rank_success",0) for r in rr),
                      "runs_with_successful_ai":sum(r["work"].get("adaptive_rank_success",0)>0 for r in rr),
                      "ai_expired_calls":sum(r["work"].get("adaptive_rank_expired",0) for r in rr),
                      "ai_skipped_cost":sum(r["work"].get("adaptive_skipped_cost",0) for r in rr),
                      "ai_skipped_time":sum(r["work"].get("adaptive_skipped_time",0) for r in rr),
                      "local_before_first":sum(r["work"].get("adaptive_local_before_first",0) for r in rr)}
                summary.append(item);print("ADAPTIVE_RESULT "+json.dumps(item,allow_nan=False),flush=True)
    protocol={"version":"adaptive-dev-v1","config":asdict(CONFIG),"methods":list(METHODS),"limits":list(LIMITS),
              "seeds":list(SEEDS),"dataset_hash":FROZEN_HASH,"model_digests":models.digests,"area_source":prov}
    report={"protocol":protocol,"protocol_sha256":canonical_hash(protocol),"run_count":len(rows),"summary":summary,
            "validation_runs":[r for r in rows if r["kind"]=="v2_validation"],
            "real_geometry_used":False,"holdout_files_read":False,"real_training_actions":0,
            "limitations":"One correlated real-area source lineage; synthetic geometry. Adaptive parameters fixed engineering assumptions, not tuned. Cooperative deadlines, no hard realtime guarantee. Setup and scoring inside solver budget; model load/contract compilation excluded equally. Ranking call time includes expired calls. No new training or blind validation."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("ADAPTIVE_DONE "+json.dumps({"runs":len(rows),"summary_rows":len(summary),"audited":sum(r["audited"] for r in rows),"protocol_sha256":report["protocol_sha256"]}),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/metric-v2"))
    p.add_argument("--models",type=Path,default=Path("results/metric-training"))
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("results/adaptive-benchmark"))
    p.add_argument("--academic-noncommercial",action="store_true")
    a=p.parse_args();run(a.dataset,a.models,a.raw,a.output,academic_noncommercial=a.academic_noncommercial)
if __name__=="__main__":main()
