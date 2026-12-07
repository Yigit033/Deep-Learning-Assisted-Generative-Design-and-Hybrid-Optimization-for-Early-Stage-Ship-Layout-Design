"""Data quality gates for a development ranking pilot (never final evidence)."""
import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
from random import Random
import json
import statistics

from .dataset import build_from_cases, save, audit_labels
from .dataset_cases_v2 import make_cases_v2
from .learning_data import decode_placement, _rollout
from .model import parse_scenario
from .search import _domain
from .suite import canonical_hash

QUALITY_VERSION="ranking-pilot-v1"
THRESHOLDS={"train_min_informative_groups":100,"validation_min_informative_groups":20,
            "min_informative_fraction":.60,"max_unknown_fraction":.30,
            "min_stability_pairs":30,"min_stability_agreement":.65,
            "train_min_no_completion":30,"validation_min_no_completion":10,
            "min_negative_fraction":.05}


def _mirror_key(d):
    w,h=d["width"],d["height"]
    variants=[]
    for fx,fy in ((False,False),(True,False),(False,True),(True,True)):
        transformed={"width":w,"height":h,"delta_m":d["delta_m"]}
        for field in ("corridor","blocked","exits"):
            transformed[field]=sorted([w-1-x if fx else x,h-1-y if fy else y]
                                      for x,y in d[field])
        variants.append(canonical_hash(transformed))
    return min(variants)


def _raster(d,size=16):
    """Coarse dimension-normalized occupancy fingerprint, not a proof of uniqueness."""
    w,h=d["width"],d["height"]
    masks={k:set(map(tuple,d[k])) for k in ("corridor","blocked")}
    return tuple(1 if (min(w-1,int((x+.5)*w/size)),min(h-1,int((y+.5)*h/size))) in masks["corridor"]
                 else 2 if (min(w-1,int((x+.5)*w/size)),min(h-1,int((y+.5)*h/size))) in masks["blocked"]
                 else 0 for y in range(size) for x in range(size))


def _similarity(a,b):
    ar,br=_raster(a),_raster(b)
    n=16
    best=max(sum(ar[y*n+x]==br[(n-1-y if fy else y)*n+(n-1-x if fx else x)]
                 for y in range(n) for x in range(n))/(n*n)
             for fx,fy in ((False,False),(True,False),(False,True),(True,True)))
    dims=min(a["width"],b["width"])/max(a["width"],b["width"])*min(a["height"],b["height"])/max(a["height"],b["height"])
    return (best+dims)/2


def geometry_audit(cases):
    roots={}; symmetry={}; templates={}
    for r in cases:
        fid=r["family_id"]; split=r["split"]; d=r["scenario"]
        if fid not in roots:
            roots[fid]=r
        for lookup,key in ((symmetry,_mirror_key(d)),(templates,r["template_group"])):
            if key in lookup and lookup[key]!=split:
                raise ValueError("cross-split reflected geometry or template leakage")
            lookup[key]=split
    pairs=[]
    for a,b in combinations(roots.values(),2):
        if a["split"]==b["split"]:
            continue
        score=_similarity(a["scenario"],b["scenario"])
        pairs.append({"a":a["family_id"],"b":b["family_id"],"splits":[a["split"],b["split"]],
                      "similarity":score})
    pairs.sort(key=lambda r:(-r["similarity"],r["a"],r["b"]))
    # Flag only in-distribution near neighbors for the ranking gate. OOD
    # intentionally shares envelope widths, but not topology.
    id_pairs=[p for p in pairs if "ood" not in p["splits"]]
    return {"families":len(roots),"template_groups":len(templates),
            "cross_split_reflection_collisions":0,"cross_split_template_collisions":0,
            "near_threshold":.98,"id_near_pairs":sum(p["similarity"]>=.98 for p in id_pairs),
            "max_id_similarity":max((p["similarity"] for p in id_pairs),default=0),
            "top_cross_split_pairs":pairs[:10],
            "method":"16x16 corridor/blocked mask agreement under axis reflections + dimension ratio; heuristic, not semantic deduplication"}


def ranking_stats(groups):
    outcomes=Counter(); informative=pair_count=ties=0; total=0
    for g in groups:
        costs=[]
        for a in g["actions"]:
            label=a["label"]; outcomes[label["outcome"]]+=1; total+=1
            if label["outcome"]=="FOUND":
                costs.append(label["cost_numerator"])
        if len(set(costs))>=2:
            informative+=1
        for a,b in combinations(costs,2):
            if a==b:
                ties+=1
            else:
                pair_count+=1
    return {"groups":len(groups),"actions":total,"labels":dict(outcomes),
            "informative_groups":informative,"informative_fraction":informative/max(1,len(groups)),
            "strict_ranking_pairs":pair_count,"tied_pairs":ties,
            "unknown_fraction":outcomes["UNKNOWN_BUDGET"]/max(1,total),
            "no_completion_fraction":outcomes["NO_COMPLETION"]/max(1,outcomes["FOUND"]+outcomes["NO_COMPLETION"])}


def replay_audit(cases,groups,limit=12,*,teacher=_rollout):
    """Exact replay and alternate-order sensitivity on train/validation only."""
    lookup={r["scenario"]["id"]:parse_scenario(r["scenario"]) for r in cases}
    verified=compared=agree=tied_alt=lost=0
    for split in ("train","validation"):
        eligible=[g for g in groups if g["split"]==split]
        Random(7001).shuffle(eligible)
        for g in eligible[:limit]:
            s=lookup[g["scenario_id"]]
            base={r.id:list(_domain(s,r)) for r in s.rooms}
            order=sorted(base,key=lambda rid:(len(base[rid]),rid))
            by_p={p:item for rid in order for item in base[rid] for p in [item[0]]}
            prefix=[by_p[decode_placement(p)] for p in g["partial"]]
            def ordered(seed):
                ds={rid:list(d) for rid,d in base.items()}
                rng=Random(seed)
                for rid in order:
                    rng.shuffle(ds[rid])
                return ds
            original=ordered(g["rollout_seed"])
            alternate=ordered(g["rollout_seed"]+1)
            costs=[]
            for a in g["actions"]:
                item=by_p[decode_placement(a["action"])]
                label=teacher(s,original,order,prefix+[item],g["rollout_budget"])
                if any(a["label"].get(k)!=v for k,v in label.items()):
                    raise ValueError("rollout replay mismatch")
                verified+=1
                alt=teacher(s,alternate,order,prefix+[item],g["rollout_budget"])
                costs.append((label["cost_numerator"],alt["cost_numerator"]))
            for (a,aa),(b,bb) in combinations(costs,2):
                if a is None or b is None or a==b:
                    continue
                if aa is None or bb is None:
                    lost+=1
                else:
                    compared+=1
                    if aa==bb:
                        tied_alt+=1
                    elif (a<b)==(aa<bb):
                        agree+=1
    return {"replayed_actions":verified,"comparable_strict_original_pairs":compared,
            "agree":agree,"alternate_ties":tied_alt,"lost_comparisons":lost,
            "agreement":agree/compared if compared else None,
            "note":"Original strict pairs with both alternate completions; alternate ties count against agreement. Lost pairs separately reported."}


def assess(data,replay_limit=12,*,teacher=_rollout):
    cases=data["cases"]; groups=data["groups"]
    labels=audit_labels(cases,groups)
    geometry=geometry_audit(cases)
    stats={split:ranking_stats([g for g in groups if g["split"]==split])
           for split in ("train","validation")}
    replay=replay_audit(cases,groups,replay_limit,teacher=teacher)
    t=THRESHOLDS
    ranking_checks={"train_group_count":stats["train"]["informative_groups"]>=t["train_min_informative_groups"],
                    "validation_group_count":stats["validation"]["informative_groups"]>=t["validation_min_informative_groups"],
                    "informative_fraction":all(s["informative_fraction"]>=t["min_informative_fraction"] for s in stats.values()),
                    "unknown_fraction":all(s["unknown_fraction"]<=t["max_unknown_fraction"] for s in stats.values()),
                    "near_geometry_review":geometry["id_near_pairs"]==0,
                    "stability_pairs":replay["comparable_strict_original_pairs"]>=t["min_stability_pairs"],
                    "stability_agreement":replay["agreement"] is not None and replay["agreement"]>=t["min_stability_agreement"]}
    classification_checks={"train_negatives":stats["train"]["labels"].get("NO_COMPLETION",0)>=t["train_min_no_completion"],
                           "validation_negatives":stats["validation"]["labels"].get("NO_COMPLETION",0)>=t["validation_min_no_completion"],
                           "negative_fraction":all(s["no_completion_fraction"]>=t["min_negative_fraction"] for s in stats.values())}
    return {"quality_version":QUALITY_VERSION,"thresholds":t,"geometry":geometry,
            "train_validation":stats,"replay":replay,
            "ranking_checks":ranking_checks,"ranking_ready":all(ranking_checks.values()),
            "classification_checks":classification_checks,"classification_ready":all(classification_checks.values()),
            "heldout_counts_only":{split:{"groups":sum(g["split"]==split for g in groups),
                                         "actions":sum(len(g["actions"]) for g in groups if g["split"]==split)}
                                   for split in ("test","ood")},
            "limitations":"Pilot thresholds are engineering decisions, not statistical power or final thesis acceptance; held-out pilot is not a blind final benchmark."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--variants",type=int,default=2)
    p.add_argument("--seed",type=int,default=2026)
    p.add_argument("--groups",type=int,default=4)
    p.add_argument("--actions",type=int,default=6)
    p.add_argument("--budget",type=int,default=300)
    p.add_argument("--baseline-nodes",type=int,default=2000)
    p.add_argument("--replay-limit",type=int,default=12)
    p.add_argument("--output",type=Path,default=Path("data/processed/pilot-v2"))
    a=p.parse_args()
    if a.replay_limit<1:
        p.error("replay limit must be positive")
    try:
        cases=make_cases_v2(a.variants,a.seed)
        data=build_from_cases(cases,a.seed,a.groups,a.actions,a.budget,a.baseline_nodes,profile="stratified")
        report=assess(data,a.replay_limit)
        data["manifest"]["quality"]=report
        manifest=save(data,a.output)
        (a.output/"quality.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
        print(json.dumps({"counts":manifest["counts"],"content_sha256":manifest["content_sha256"],
                          "ranking_ready":report["ranking_ready"],"classification_ready":report["classification_ready"],
                          "ranking_checks":report["ranking_checks"],"classification_checks":report["classification_checks"],
                          "train_validation":report["train_validation"],"replay":report["replay"],
                          "geometry":{"id_near_pairs":report["geometry"]["id_near_pairs"],
                                      "max_id_similarity":report["geometry"]["max_id_similarity"]}},indent=2))
    except (ValueError,OSError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
