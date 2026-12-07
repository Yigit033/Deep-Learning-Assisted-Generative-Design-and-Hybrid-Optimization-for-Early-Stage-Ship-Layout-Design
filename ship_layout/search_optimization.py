"""Paired implementation ablation on development validation; no retraining."""
import argparse
from collections import defaultdict
from dataclasses import asdict
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from random import Random
import statistics
from time import perf_counter

from .hybrid import solve_hybrid
from .hybrid_benchmark import select_cases
from .metrics import archive_metrics
from .ml_baseline import load_development
from .model import parse_scenario
from .rankers import TabularRanker,GraphRanker
from .suite import canonical_hash

POLICIES=("handcrafted","ml","gnn")
SEEDS=(7,19)
# Fix all evaluation decisions before running the new implementation.
BRANCH_BUDGET=100
WALL_BUDGET=.2


def summarize(rows):
    pairs=defaultdict(dict)
    for r in rows:
        key=tuple(r[k] for k in ("scenario_id","policy","seed","kind"))
        if r["variant"] in pairs[key]:
            raise ValueError("duplicate pair")
        pairs[key][r["variant"]]=r
    buckets=defaultdict(list)
    for (scenario,policy,seed,kind),pair in pairs.items():
        if set(pair)!={"original","optimized"}:
            raise ValueError("incomplete pair")
        a,b=pair["original"],pair["optimized"]
        if kind=="branches":
            # For fixed budgets, preserve the full evaluated behavior, not
            # just feasibility or the final objective set.
            for key in ("status","objectives","valid_completed","attempts","archive_digest"):
                if a[key]!=b[key]:
                    raise RuntimeError(f"fixed-branch parity failed: {scenario}/{policy}/{seed}/{key}")
        buckets[policy,kind].append((a,b))
    result=[]
    for (policy,kind),p in sorted(buckets.items()):
        hv=[b["hv"]-a["hv"] for a,b in p]
        ratios=[a["elapsed_s"]/max(b["elapsed_s"],1e-12) for a,b in p]
        features=[a["feature_s"]/max(b["feature_s"],1e-12) for a,b in p if a["feature_s"]>0 and b["feature_s"]>0]
        row={"policy":policy,"kind":kind,"pairs":len(p),
             "median_runtime_ratio":statistics.median(ratios),
             "median_feature_ratio":statistics.median(features) if features else None,
             "mean_hv_original":statistics.mean(a["hv"] for a,b in p),
             "mean_hv_optimized":statistics.mean(b["hv"] for a,b in p),
             "mean_paired_hv_delta":statistics.mean(hv),
             "original_feasible":sum(a["feasible"] for a,b in p),
             "optimized_feasible":sum(b["feasible"] for a,b in p),
             "original_overruns":sum(a["overrun_s"]>max(.01,.05*WALL_BUDGET) for a,b in p),
             "optimized_overruns":sum(b["overrun_s"]>max(.01,.05*WALL_BUDGET) for a,b in p),
             "branch_parity":True if kind=="branches" else None}
        result.append(row)
    return result


def run(dataset,ml,gnn,out):
    import torch
    import numpy
    torch.set_num_threads(1)
    manifest,splits=load_development(dataset)
    cases=select_cases(splits["validation"]["cases"])
    paths={"ml":ml/"development-model.joblib","gnn":gnn/"gnn-development.pt"}
    reports={"ml":ml/"report.json","gnn":gnn/"report.json"}
    rankers={"ml":TabularRanker(paths["ml"],reports["ml"],trusted=True),
             "gnn":GraphRanker(paths["gnn"],reports["gnn"])}
    blocks=[(c,p,s,k) for c in cases for p in POLICIES for s in SEEDS for k in ("branches","wall")]
    Random(5403).shuffle(blocks)
    rows=[]
    for i,(case,policy,seed,kind) in enumerate(blocks):
        s=parse_scenario(case["scenario"])
        variants=[False,True]
        Random(5404+i).shuffle(variants)
        for optimized in variants:
            limit=BRANCH_BUDGET if kind=="branches" else 10**12
            seconds=WALL_BUDGET if kind=="wall" else None
            r=solve_hybrid(s,policy,ranker=rankers.get(policy),seed=seed,budget=limit,
                           seconds=seconds,optimized=optimized)
            m=archive_metrics(s,r.archive)
            if r.work["fallback_count"] or (r.status=="COMPLETE" and not m["has_feasible"]):
                raise RuntimeError("unexpected fallback or infeasibility certificate")
            rows.append({"scenario_id":s.id,"family_id":case["family_id"],
                         "template_group":case["template_group"],"profile":case["profile"],
                         "policy":policy,"seed":seed,"kind":kind,"variant":"optimized" if optimized else "original",
                         "status":r.status,"elapsed_s":r.elapsed_s,"first_feasible_s":r.first_feasible_s,
                         "overrun_s":max(0,r.elapsed_s-WALL_BUDGET) if kind=="wall" else 0.,
                         "hv":m["normalized_hypervolume"],"feasible":m["has_feasible"],
                         "objectives":[list(q) for q,_ in r.archive],
                         "archive_digest":canonical_hash([{"q":list(q),"layout":[asdict(p) for p in layout]} for q,layout in r.archive]),
                         **r.work})
    summary=summarize(rows)
    if len(rows)!=144 or len(summary)!=6:
        raise RuntimeError("unexpected experiment coverage")
    protocol={"version":"implementation-ablation-v1","dataset_hash":manifest["content_sha256"],
              "case_hashes":[c["scenario_sha256"] for c in cases],
              "model_hashes":{k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in paths.items()},
              "seeds":list(SEEDS),"branch_budget":BRANCH_BUDGET,"wall_budget_s":WALL_BUDGET,
              "policies":list(POLICIES)}
    report={"schema_version":"0.12","protocol":protocol,"protocol_sha256":canonical_hash(protocol),
            "environment":{"python":platform.python_version(),"platform":platform.platform(),
                           "versions":{k:version(k) for k in ("torch","torch-geometric","numpy","scikit-learn")},
                           "threads":{k:os.environ.get(k) for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS")}},
            "runs":rows,"summary":summary,"holdout_files_read":False,
            "limitations":"Warm-model development pilot, two width groups, no hard deadlines or significance claim. Branch parity checks final archive and work counts, not full trace. Optimized path remains opt-in until review."}
    out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for row in summary:
        print("SEARCH_OPT "+json.dumps(row,allow_nan=False),flush=True)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/pilot-v3"))
    p.add_argument("--ml",type=Path,default=Path("results/ml-pilot"))
    p.add_argument("--gnn",type=Path,default=Path("results/gnn-pilot"))
    p.add_argument("--output",type=Path,default=Path("results/search-optimization"))
    a=p.parse_args()
    run(a.dataset,a.ml,a.gnn,a.output)


if __name__=="__main__":
    main()
