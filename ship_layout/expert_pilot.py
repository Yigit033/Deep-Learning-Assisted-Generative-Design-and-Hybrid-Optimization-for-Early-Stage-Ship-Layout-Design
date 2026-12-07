"""P3.3 curriculum and independent CP-SAT label audit."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
from time import perf_counter

from .advanced import solve_cp_sat
from .dataset import build_from_cases,save
from .dataset_cases_v2 import make_cases_v2
from .dataset_quality import assess,ranking_stats
from .expert import rollout,TEACHER_VERSION
from .learning_data import _rollout,decode_placement,action_groups
from .metrics import reference_point
from .model import parse_scenario
from .search import _domain


def paired_teacher_audit(cases,groups,limit=12):
    lookup={r["scenario"]["id"]:parse_scenario(r["scenario"]) for r in cases}
    selected=[g for g in groups if g["split"] in ("train","validation")]
    Random(9901).shuffle(selected)
    counts={"old":Counter(),"new":Counter()}
    agreements=0; comparable=0
    for g in selected[:limit]:
        s=lookup[g["scenario_id"]]
        ds={r.id:list(_domain(s,r)) for r in s.rooms}
        order=sorted(ds,key=lambda rid:(len(ds[rid]),rid))
        rng=Random(g["rollout_seed"])
        for rid in order:
            rng.shuffle(ds[rid])
        by_p={v[0]:v for d in ds.values() for v in d}
        prefix=[by_p[decode_placement(p)] for p in g["partial"]]
        for a in g["actions"]:
            fixed=prefix+[by_p[decode_placement(a["action"])]]
            old=_rollout(s,ds,order,fixed,g["rollout_budget"])
            new=a["label"]
            counts["old"][old["outcome"]]+=1
            counts["new"][new["outcome"]]+=1
            if old["outcome"]==new["outcome"]=="FOUND":
                comparable+=1
                agreements+=new["cost_numerator"]<=old["cost_numerator"]
            if old["status"]==new["status"]=="COMPLETE" and (
                old["outcome"]!=new["outcome"] or old["cost_numerator"]!=new["cost_numerator"]):
                raise RuntimeError("complete teachers disagree")
            if (old["outcome"]=="NO_COMPLETION" and new["outcome"]=="FOUND") or (
                new["outcome"]=="NO_COMPLETION" and old["outcome"]=="FOUND"):
                raise RuntimeError("teacher feasibility certificate contradicted")
    return {"groups":min(limit,len(selected)),"outcomes":{k:dict(v) for k,v in counts.items()},
            "both_found":comparable,"new_cost_no_worse":agreements,
            "note":"Same state, actions and numeric attempt cap; attempt units differ after propagation. Not a speed comparison."}


def cp_audit(cases,groups,limit=12,seconds=.5):
    lookup={r["scenario"]["id"]:parse_scenario(r["scenario"]) for r in cases}
    # Stratify on observed teacher outcome to challenge all available label types.
    pools={k:[] for k in ("FOUND","NO_COMPLETION","UNKNOWN_BUDGET")}
    for g in groups:
        if g["split"] in ("train","validation"):
            for a in g["actions"]:
                pools[a["label"]["outcome"]].append((g,a))
    rng=Random(9902)
    for pool in pools.values():
        rng.shuffle(pool)
    selected=[]
    while len(selected)<limit and any(pools.values()):
        for pool in pools.values():
            if pool and len(selected)<limit:
                selected.append(pool.pop())
    rows=[]
    for g,a in selected:
        s=lookup[g["scenario_id"]]
        fixed=tuple(decode_placement(p) for p in g["partial"]+[a["action"]])
        result=solve_cp_sat(s,seconds,7,fixed=fixed,scalar=True)
        ref=reference_point(s)
        best=min((q[0]*ref[1]+q[1]*ref[0] for q,_ in result.archive),default=None)
        label=a["label"]
        if any(not set(fixed)<=set(layout) for _,layout in result.archive):
            raise RuntimeError("CP fixed prefix violated")
        if label["outcome"]=="NO_COMPLETION" and best is not None:
            raise RuntimeError("CP found completion for certified dead end")
        if result.status=="COMPLETE" and best is None and label["outcome"]=="FOUND":
            raise RuntimeError("CP infeasible contradicts teacher completion")
        if result.status=="COMPLETE" and best is not None and label["outcome"]=="FOUND":
            if best>label["cost_numerator"] or (label["status"]=="COMPLETE" and best!=label["cost_numerator"]):
                raise RuntimeError("CP scalar certificate contradicts teacher")
        if label["status"]=="COMPLETE" and label["outcome"]=="FOUND" and best is not None and best<label["cost_numerator"]:
            raise RuntimeError("CP incumbent improves certified teacher optimum")
        rows.append({"state_id":g["state_id"],"action":a["action"],
                     "teacher_status":label["status"],"teacher_outcome":label["outcome"],
                     "teacher_cost":label["cost_numerator"],"cp_status":result.status,
                     "cp_best_cost":best,"cp_elapsed_s":result.elapsed_s})
    return {"sampled":len(rows),"cp_complete":sum(r["cp_status"]=="COMPLETE" for r in rows),
            "cp_found":sum(r["cp_best_cost"] is not None for r in rows),
            "unknown_resolved":sum(r["teacher_outcome"]=="UNKNOWN_BUDGET" and
                                    (r["cp_best_cost"] is not None or r["cp_status"]=="COMPLETE") for r in rows),
            "rows":rows,"note":"Independent audit only; CP outcomes do not overwrite deterministic training labels."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=int,default=2026)
    p.add_argument("--variants",type=int,default=2)
    p.add_argument("--groups",type=int,default=6)
    p.add_argument("--actions",type=int,default=6)
    p.add_argument("--budget",type=int,default=300)
    p.add_argument("--baseline-nodes",type=int,default=2000)
    p.add_argument("--replay-limit",type=int,default=12)
    p.add_argument("--cp-sample",type=int,default=12)
    p.add_argument("--cp-seconds",type=float,default=.5)
    p.add_argument("--output",type=Path,default=Path("data/processed/pilot-v3"))
    a=p.parse_args()
    if min(a.replay_limit,a.cp_sample)<1:
        p.error("audit sample limits must be positive")
    start=perf_counter()
    cases=make_cases_v2(a.variants,a.seed,curriculum=True)
    data=build_from_cases(cases,a.seed,a.groups,a.actions,a.budget,a.baseline_nodes,
                          profile="stratified",teacher=rollout)
    report=assess(data,a.replay_limit,teacher=rollout)
    report["teacher_version"]=TEACHER_VERSION
    report["paired_teacher"]=paired_teacher_audit(cases,data["groups"],a.replay_limit)
    profiles={r["scenario"]["id"]:r["profile"] for r in cases}
    report["difficulty_train_validation"]={str(k):ranking_stats([g for g in data["groups"]
        if profiles[g["scenario_id"]]==k and g["split"] in ("train","validation")]) for k in range(3)}
    data["manifest"]["quality"]=report
    data["manifest"]["parameters"]["teacher"]=TEACHER_VERSION
    manifest=save(data,a.output)
    cp=cp_audit(cases,data["groups"],a.cp_sample,a.cp_seconds)
    # Wall-time observations are separate from deterministic dataset hashes.
    (a.output/"cp_audit.json").write_text(json.dumps(cp,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    summary={"counts":manifest["counts"],"content_sha256":manifest["content_sha256"],
             "ranking_ready":report["ranking_ready"],"classification_ready":report["classification_ready"],
             "ranking_checks":report["ranking_checks"],"train_validation":report["train_validation"],
             "replay":report["replay"],"paired_teacher":report["paired_teacher"],
             "difficulty":report["difficulty_train_validation"],
             "cp_audit":{k:v for k,v in cp.items() if k!="rows"},"elapsed_s":perf_counter()-start}
    print(json.dumps(summary,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
