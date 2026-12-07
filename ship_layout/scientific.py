"""Paired, time-budgeted pilot with auditable status and machine-readable records."""
import argparse
import csv
from importlib.metadata import version
import json
from math import isfinite
import os
from pathlib import Path
import platform
from random import Random
import statistics
from time import perf_counter

from .model import parse_scenario
from .search import solve
from .advanced import solve_cp_sat,solve_nsga2
from .benchmark import pack
from .metrics import archive_metrics
from .suite import pilot_cases,SUITE_VERSION,canonical_hash

METHODS=("reference","cp_sat","nsga2")


def run_one(s,method,seconds,seed,population=32):
    # Explicit large secondary limits; actual termination recorded.
    if method=="reference":
        r=solve(s,10**12,seed,seconds=seconds)
        work={"attempts":r.attempts,"valid_completed":r.valid_completed}
    elif method=="cp_sat":
        r=solve_cp_sat(s,seconds,seed)
        work=r.work
    elif method=="nsga2":
        r=solve_nsga2(s,population,10**9,seed,seconds=seconds)
        work=r.work
    else:
        raise ValueError("unknown method")
    metrics=archive_metrics(s,r.archive)
    return {"method":method,"seed":seed,"budget_s":seconds,"status":r.status,
            "elapsed_s":r.elapsed_s,"overrun_s":max(0,r.elapsed_s-seconds),
            "first_feasible_s":r.first_feasible_s,"work":work,
            "proof_complete":method!="nsga2" and r.status=="COMPLETE",
            "metrics":metrics,"archive":pack(s,r.archive)}


def summarize(rows):
    out=[]
    for method in METHODS:
        selected=[r for r in rows if r["method"]==method]
        if not selected:
            continue
        success=[r for r in selected if r["metrics"]["has_feasible"]]
        first=[r["first_feasible_s"] for r in success if r["first_feasible_s"] is not None]
        out.append({"method":method,"runs":len(selected),"feasible_runs":len(success),
                    "feasible_return_rate":len(success)/len(selected),
                    "proven_infeasible_runs":sum(r["proof_complete"] and not r["metrics"]["has_feasible"] for r in selected),
                    "median_elapsed_s":statistics.median(r["elapsed_s"] for r in selected),
                    "median_hv":statistics.median(r["metrics"]["normalized_hypervolume"] for r in selected),
                    "median_first_feasible_s_success_only":statistics.median(first) if first else None,
                    "max_overrun_s":max(r["overrun_s"] for r in selected)})
    return out


def experiment(seconds=1.0,seeds=(1,2),case_ids=None,population=32):
    if not isfinite(seconds) or seconds<=0:
        raise ValueError("seconds must be positive and finite")
    seeds=tuple(seeds)
    if not seeds or len(set(seeds))!=len(seeds) or any(type(x) is not int or not 0<=x<2**31 for x in seeds):
        raise ValueError("provide distinct nonnegative signed 32-bit seeds")
    if type(population) is not int or population<4:
        raise ValueError("population must be >=4")
    cases=pilot_cases()
    if case_ids is not None:
        wanted=set(case_ids)
        if not wanted or not wanted<={c["scenario"]["id"] for c in cases}:
            raise ValueError("unknown or empty scenario selection")
        cases=[c for c in cases if c["scenario"]["id"] in wanted]
    # Warm imports so solver timing excludes startup/import equally; pin CPU threads via CLI launcher.
    import numpy
    import ortools.sat.python.cp_model
    import pymoo.algorithms.moo.nsga2
    import pymoo.optimize
    protocol={"suite_version":SUITE_VERSION,"seconds":seconds,"seeds":list(seeds),
              "population":population,"methods":list(METHODS),
              "case_hashes":[c["sha256"] for c in cases],
              "timing":"cooperative wall time inside each solver; no hard process deadline"}
    rows=[]
    for case in cases:
        s=parse_scenario(case["scenario"])
        for seed in seeds:
            methods=list(METHODS)
            Random(seed).shuffle(methods)
            for order,method in enumerate(methods):
                start=perf_counter()
                row=run_one(s,method,seconds,seed,population)
                row["outer_elapsed_s"]=perf_counter()-start
                row.update(scenario_id=s.id,family_id=case["family_id"],
                           scenario_sha256=case["sha256"],run_order=order,
                           expected_feasible=case["expected_feasible"])
                if row["metrics"]["has_feasible"] and case["expected_feasible"] is False:
                    raise RuntimeError("known infeasible fixture returned a solution")
                if row["proof_complete"] and not row["metrics"]["has_feasible"] and case["expected_feasible"] is True:
                    raise RuntimeError("known feasible fixture certified infeasible")
                rows.append(row)
    return {"schema_version":"0.4","protocol":protocol,"protocol_sha256":canonical_hash(protocol),
            "environment":{"python":platform.python_version(),"platform":platform.platform(),
                           "processor":platform.processor(),"cpu_count":os.cpu_count(),
                           "versions":{k:version(k) for k in ("numpy","ortools","pymoo")},
                           "threads":{k:os.environ.get(k) for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS")}},
            "cases":cases,"runs":rows,"summary":summarize(rows),
            "limitations":"Pilot only; infeasible cases included; success-only timing is descriptive, not censored inference. No statistical superiority claim."}


def write_results(data,directory):
    directory.mkdir(parents=True,exist_ok=True)
    (directory/"experiment.json").write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    with (directory/"runs.csv").open("w",newline="",encoding="utf-8") as f:
        fields=["scenario_id","family_id","scenario_sha256","method","seed","run_order","budget_s",
                "status","elapsed_s","outer_elapsed_s","overrun_s","first_feasible_s","proof_complete",
                "has_feasible","archive_size","normalized_hypervolume","representative_diversity",
                "best_access_raw","best_gap_raw"]
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for row in data["runs"]:
            flat={**row,**row["metrics"]}
            writer.writerow({k:flat.get(k) for k in fields})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds",type=float,default=1.0)
    p.add_argument("--seeds",type=int,nargs="+",default=[1,2])
    p.add_argument("--case",action="append")
    p.add_argument("--population",type=int,default=32)
    p.add_argument("--output",type=Path,default=Path("results/pilot"))
    a=p.parse_args()
    try:
        data=experiment(a.seconds,a.seeds,a.case,a.population)
        write_results(data,a.output)
        print(json.dumps(data["summary"],indent=2,allow_nan=False))
    except (ValueError,ImportError,OSError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
