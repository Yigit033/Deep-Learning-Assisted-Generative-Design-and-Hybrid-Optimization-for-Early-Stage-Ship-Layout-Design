"""Matched-budget development benchmark; never opens test/OOD data."""
import argparse
import csv
import hashlib
from collections import defaultdict
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
from random import Random
import statistics
import subprocess
from time import perf_counter

from .benchmark import pack
from .hybrid import solve_hybrid
from .hybrid_pilot import POLICIES
from .metrics import archive_metrics
from .ml_baseline import load_development
from .model import parse_scenario
from .rankers import TabularRanker, GraphRanker
from .scientific import run_one
from .suite import canonical_hash

METHODS=POLICIES+("cp_sat","nsga2")
PROTOCOL_VERSION="hybrid-development-v1"


def select_cases(validation):
    """One canonical variant per validation family, without reading outcomes."""
    families=defaultdict(list)
    for row in validation:
        if row["split"]!="validation":
            raise ValueError("benchmark accepts validation only")
        families[row["family_id"]].append(row)
    cases=[min(v,key=lambda r:r["scenario"]["id"]) for _,v in sorted(families.items())]
    if len(cases)!=6 or {c["profile"] for c in cases}!={0,1,2}:
        raise ValueError("unexpected frozen validation family coverage")
    if len({c["template_group"] for c in cases})!=2:
        raise ValueError("unexpected validation template coverage")
    return cases


def plan(cases,budgets=(.2,.6),seeds=(7,19),attempts=100):
    if (not budgets or len(set(budgets))!=len(budgets)
        or any(not math.isfinite(b) or b<=0 for b in budgets)):
        raise ValueError("invalid wall budgets")
    if (not seeds or len(set(seeds))!=len(seeds)
        or any(type(s) is not int or not 0<=s<2**31 for s in seeds)):
        raise ValueError("invalid seeds")
    if type(attempts) is not int or attempts<1:
        raise ValueError("invalid branch budget")
    blocks=[]
    for c in cases:
        for seed in seeds:
            for kind,limit in [("wall",b) for b in budgets]+[("branches",attempts)]:
                methods=list(METHODS if kind=="wall" else POLICIES)
                # Stable randomized ordering independent of Python's hash seed.
                salt=int(canonical_hash([c["scenario_sha256"],seed,kind,limit])[:16],16)
                Random(salt).shuffle(methods)
                blocks.append((c,seed,kind,limit,methods))
    Random(823).shuffle(blocks)
    return blocks


def _mean_family(rows,fn):
    # Width/template is the conservative grouping unit (only two in this pilot).
    by=defaultdict(list)
    for r in rows:
        by[r["template_group"]].append(fn(r))
    return statistics.mean(statistics.mean(v) for v in by.values())


def _hv(r):
    return r["metrics"]["normalized_hypervolume"]


def _success(r):
    return float(r["metrics"]["has_feasible"])


def _overrun(r):
    return r["kind"]=="wall" and r["elapsed_s"]>r["limit"]+max(.01,.05*r["limit"])


def _restricted_time(r):
    # Time spent waiting up to the common budget, failures charged full budget.
    # Not an estimate of uncensored mean time to success.
    t=r["first_feasible_s"]
    return r["limit"] if t is None else min(r["limit"],t)


def summarize(rows):
    buckets=defaultdict(list)
    for r in rows:
        buckets[r["kind"],r["limit"]].append(r)
    output=[]
    for (kind,limit),all_rows in sorted(buckets.items()):
        key=lambda r:(r["scenario_id"],r["seed"])
        local={key(r):r for r in all_rows if r["method"]=="local"}
        for method in (METHODS if kind=="wall" else POLICIES):
            rs=[r for r in all_rows if r["method"]==method]
            if not rs or len(rs)!=len(local) or {key(r) for r in rs}!=set(local):
                raise ValueError("unpaired benchmark rows")
            paired=[(r,local[key(r)]) for r in rs]
            clean=[(r,b) for r,b in paired if not _overrun(r) and not _overrun(b)]
            diff=[_hv(r)-_hv(b) for r,b in paired]
            overhead=[r["work"].get("ranking_s",0)/max(r["elapsed_s"],1e-12) for r in rs]
            found_times=[r["first_feasible_s"] for r in rs if r["first_feasible_s"] is not None]
            profile={}
            for p in sorted({r["profile"] for r in rs}):
                sub=[r for r in rs if r["profile"]==p]
                profile[str(p)]={"runs":len(sub),"mean_hv":statistics.mean(map(_hv,sub)),
                                 "feasible_rate":statistics.mean(map(_success,sub))}
            item={"kind":kind,"limit":limit,"method":method,"runs":len(rs),
                  "feasible_runs":sum(r["metrics"]["has_feasible"] for r in rs),
                  "template_macro_hv":_mean_family(rs,_hv),
                  "template_macro_feasible_rate":_mean_family(rs,_success),
                  "mean_paired_hv_delta_vs_local":statistics.mean(diff),
                  "wins_ties_losses_vs_local":[sum(d>1e-12 for d in diff),
                     sum(abs(d)<=1e-12 for d in diff),sum(d< -1e-12 for d in diff)],
                  "median_elapsed_s":statistics.median(r["elapsed_s"] for r in rs),
                  "median_first_feasible_s_success_only":statistics.median(found_times) if found_times else None,
                  "median_ranking_fraction":statistics.median(overhead) if method in POLICIES else None,
                  "overrun_count":sum(_overrun(r) for r in rs),
                  "max_overrun_s":max(r["overrun_s"] for r in rs),
                  "clean_pair_count":len(clean),
                  "clean_mean_hv_delta_vs_local":statistics.mean(_hv(r)-_hv(b) for r,b in clean) if clean else None,
                  "profile":profile}
            if kind=="wall":
                item["mean_restricted_first_feasible_s"]=_mean_family(rs,_restricted_time)
                item["feasible_within_budget_rate"]=_mean_family(rs,lambda r:float(
                    r["first_feasible_s"] is not None and r["first_feasible_s"]<=limit))
            output.append(item)
    return output


def execute(s,method,kind,limit,seed,rankers,population=32):
    start=perf_counter()
    if method in POLICIES:
        r=solve_hybrid(s,method,ranker=rankers.get(method),seed=seed,
                       budget=limit if kind=="branches" else 10**12,
                       seconds=limit if kind=="wall" else None)
        if r.work["fallback_count"]:
            raise RuntimeError("fallback invalidates learned-policy experiment")
        row={"status":r.status,"elapsed_s":r.elapsed_s,"first_feasible_s":r.first_feasible_s,
             "work":r.work,"proof_complete":r.status=="COMPLETE",
             "metrics":archive_metrics(s,r.archive),"archive":pack(s,r.archive)}
    elif kind=="wall" and method in ("cp_sat","nsga2"):
        row=run_one(s,method,limit,seed,population)
    else:
        raise ValueError("incompatible method/budget")
    row.update(method=method,kind=kind,limit=limit,seed=seed,
               outer_elapsed_s=perf_counter()-start,
               overrun_s=max(0,row["elapsed_s"]-limit) if kind=="wall" else 0.)
    if row["proof_complete"] and not row["metrics"]["has_feasible"]:
        raise RuntimeError("constructed-feasible scenario certified infeasible")
    if row["metrics"]["has_feasible"]!=(row["first_feasible_s"] is not None):
        raise RuntimeError("first-solution telemetry inconsistent")
    return row


def experiment(dataset,ml,gnn,budgets=(.2,.6),seeds=(7,19),attempts=100):
    # Warm import startup outside solve budgets for every method.
    import numpy
    import torch
    import ortools.sat.python.cp_model
    import pymoo.algorithms.moo.nsga2
    import pymoo.optimize
    torch.set_num_threads(1)
    manifest,splits=load_development(dataset)
    cases=select_cases(splits["validation"]["cases"])
    models={}; load={}; digests={}
    for name,cls,path,report in [
        ("ml",TabularRanker,ml/"development-model.joblib",ml/"report.json"),
        ("gnn",GraphRanker,gnn/"gnn-development.pt",gnn/"report.json")]:
        start=perf_counter()
        models[name]=cls(path,report,**({"trusted":True} if name=="ml" else {}))
        load[name]=perf_counter()-start
        digests[name]={"model":hashlib.sha256(path.read_bytes()).hexdigest(),
                       "report":hashlib.sha256(report.read_bytes()).hexdigest()}
    blocks=plan(cases,budgets,seeds,attempts)
    protocol={"version":PROTOCOL_VERSION,"dataset_hash":manifest["content_sha256"],
              "case_hashes":[c["scenario_sha256"] for c in cases],"model_digests":digests,
              "wall_budgets":list(budgets),"branch_budget":attempts,"seeds":list(seeds),
              "methods":list(METHODS),"branch_methods":list(POLICIES),"population":32,
              "split":"validation","timing":"warm resident models; cooperative wall deadlines",
              "grouping":"template width; 2 independent template groups in frozen validation"}
    rows=[]
    for block,(c,seed,kind,limit,methods) in enumerate(blocks):
        s=parse_scenario(c["scenario"])
        for pos,method in enumerate(methods):
            row=execute(s,method,kind,limit,seed,models)
            row.update(scenario_id=s.id,scenario_sha256=c["scenario_sha256"],family_id=c["family_id"],
                       template_group=c["template_group"],profile=c["profile"],block=block,run_order=pos)
            rows.append(row)
    keys={(r["scenario_id"],r["seed"],r["kind"],r["limit"],r["method"]) for r in rows}
    if len(keys)!=len(rows) or len(rows)!=sum(len(b[-1]) for b in blocks):
        raise RuntimeError("duplicate or missing run")
    try:
        commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    except (OSError,subprocess.CalledProcessError):
        commit=None
    return {"schema_version":"0.11","protocol":protocol,"protocol_sha256":canonical_hash(protocol),
            "source_commit":commit,"model_load_s":load,"holdout_files_read":False,
            "environment":{"python":platform.python_version(),"platform":platform.platform(),
              "cpu_count":os.cpu_count(),"versions":{k:version(k) for k in ("numpy","torch","torch-geometric","ortools","pymoo","scikit-learn")},
              "threads":{k:os.environ.get(k) for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS")}},
            "cases":cases,"runs":rows,"summary":summarize(rows),
            "limitations":"Development validation, two width groups, no statistical superiority claim. Cooperative deadlines; overrun sensitivity descriptive. Model loading separate; training cost not amortized. Branch budget compares identical controller only."}


def save(report,out):
    out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    fields=["scenario_id","family_id","template_group","profile","method","kind","limit","seed","block","run_order",
            "status","elapsed_s","outer_elapsed_s","overrun_s","first_feasible_s","proof_complete",
            "has_feasible","normalized_hypervolume","archive_size","representative_diversity",
            "attempts","compatibility_checks","ranking_s","feature_s","inference_s","ranked_candidates"]
    with (out/"runs.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for r in report["runs"]:
            flat={**r,**r["metrics"],**r["work"]}
            writer.writerow({k:flat.get(k) for k in fields})
    for row in report["summary"]:
        print("HYBRID_BENCH "+json.dumps(row,allow_nan=False),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/pilot-v3"))
    p.add_argument("--ml",type=Path,default=Path("results/ml-pilot"))
    p.add_argument("--gnn",type=Path,default=Path("results/gnn-pilot"))
    p.add_argument("--budgets",type=float,nargs="+",default=[.2,.6])
    p.add_argument("--seeds",type=int,nargs="+",default=[7,19])
    p.add_argument("--attempts",type=int,default=100)
    p.add_argument("--output",type=Path,default=Path("results/hybrid-benchmark"))
    a=p.parse_args()
    save(experiment(a.dataset,a.ml,a.gnn,a.budgets,a.seeds,a.attempts),a.output)


if __name__=="__main__":
    main()
