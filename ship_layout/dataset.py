"""Dataset factory, independent label audit, content-addressed artifact manifest."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from .dataset_cases import make_cases,audit_splits,GENERATOR_VERSION
from .learning_data import action_groups,decode_placement,graph_features
from .model import parse_scenario
from .search import solve,_domain
from .validator import objectives,violations
from .metrics import reference_point
from .suite import canonical_hash

SCHEMA_VERSION="0.5"


def _commit():
    try:
        return subprocess.check_output(["git","rev-parse","HEAD"],text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.CalledProcessError):
        return None


def _write(path,rows):
    with path.open("w",encoding="utf-8",newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_labels(cases,groups):
    lookup={r["scenario"]["id"]:r for r in cases}
    count=Counter(); seen=set()
    for g in groups:
        r=lookup[g["scenario_id"]]; s=parse_scenario(r["scenario"])
        if (g["split"]!=r["split"] or g["family_id"]!=r["family_id"] or
            g["scenario_sha256"]!=r["scenario_sha256"]):
            raise ValueError("group split mismatch")
        if g["state_id"] in seen:
            raise ValueError("duplicate state")
        seen.add(g["state_id"])
        if g["state_id"]!=canonical_hash({"scenario_id":s.id,"state":g["partial"],"target":g["target"]}):
            raise ValueError("state hash mismatch")
        partial=tuple(decode_placement(p) for p in g["partial"])
        if len({p.room_id for p in partial})!=len(partial) or g["target"] in {p.room_id for p in partial}:
            raise ValueError("invalid partial or target")
        # Recompute local legality from explicit cell sets and declared domains.
        from .validator import adjacent
        by_id={r.id:r for r in s.rooms}
        def check_local(layout):
            cells={}
            for p in layout:
                if p.room_id not in by_id or p.room_id in cells:
                    raise ValueError("invalid room")
                c=p.cells(); room=by_id[p.room_id]
                if ((p.w,p.h) not in room.shapes or p.w*p.h<room.min_area_cells
                    or p.x<0 or p.y<0 or p.x+p.w>s.width or p.y+p.h>s.height
                    or c&(s.corridor|s.blocked) or p.access not in s.corridor
                    or not adjacent(c,{p.access})):
                    raise ValueError("invalid local geometry")
                for rid,q in cells.items():
                    edge=tuple(sorted((rid,p.room_id)))
                    touch=adjacent(c,q)
                    if c&q or (edge in s.required and not touch) or (edge in s.forbidden and touch):
                        raise ValueError("invalid local constraints")
                cells[p.room_id]=c
        check_local(partial)
        if g["graph"]!=graph_features(s,[(p,None,None) for p in partial],g["target"]):
            raise ValueError("graph feature mismatch")
        found_costs=sorted({a["label"]["cost_numerator"] for a in g["actions"] if a["label"]["outcome"]=="FOUND"})
        action_ids=set()
        for a in g["actions"]:
            p=decode_placement(a["action"]); label=a["label"]
            if p.room_id!=g["target"] or p in action_ids:
                raise ValueError("invalid or duplicate action")
            action_ids.add(p); check_local(partial+(p,))
            if a['action_features']!=[p.x/s.width,p.y/s.height,p.w/s.width,p.h/s.height,
                                      p.access[0]/s.width,p.access[1]/s.height]:
                raise ValueError('action feature mismatch')
            if not 0<=label["attempts"]<=g["rollout_budget"]:
                raise ValueError("invalid budget accounting")
            if label["status"] not in ("COMPLETE","BUDGET_EXHAUSTED"):
                raise ValueError("invalid rollout status")
            if label["outcome"]=="FOUND":
                layout=tuple(decode_placement(x) for x in label["best_layout"])
                score=objectives(s,layout)
                ref=reference_point(s)
                cost=score[0]*ref[1]+score[1]*ref[0]
                if (not set(partial+(p,))<=set(layout) or list(score)!=label["best_objectives"]
                    or label["valid_completions"]<1 or cost!=label["cost_numerator"]
                    or label["observed_rank"]!=found_costs.index(cost)):
                    raise ValueError("inconsistent positive label")
            else:
                expected="NO_COMPLETION" if label["status"]=="COMPLETE" else "UNKNOWN_BUDGET"
                if (label["outcome"]!=expected or label["valid_completions"]!=0 or
                    any(label[k] is not None for k in ("best_layout","best_objectives","cost_numerator","observed_rank"))):
                    raise ValueError("invalid no-solution label")
            count[label["outcome"]]+=1
    return dict(sorted(count.items()))


def build(families=24,variants=2,seed=2026,groups=3,actions=6,budget=300,baseline_nodes=2000):
    cases=make_cases(families,variants,seed)
    return build_from_cases(cases,seed,groups,actions,budget,baseline_nodes)


def build_from_cases(cases,seed,groups,actions,budget,baseline_nodes,*,profile='uniform',teacher=None):
    audit_splits(cases)
    families=len({r['family_id'] for r in cases})
    variants=len(cases)//families
    versions={r['generator_version'] for r in cases}
    if len(versions)!=1:
        raise ValueError('mixed generator versions')
    generator_version=next(iter(versions))
    samples=[]; baselines=[]; coverage=[]
    for i,row in enumerate(cases):
        s=parse_scenario(row["scenario"])
        local_seed=seed+7919*i
        baseline=solve(s,baseline_nodes,local_seed)
        for score,layout in baseline.archive:
            if objectives(s,layout)!=score:
                raise RuntimeError("baseline mismatch")
        if baseline.status=="COMPLETE" and not baseline.archive:
            raise RuntimeError("constructed-feasible scenario certified infeasible")
        baselines.append({"scenario_id":s.id,"family_id":row["family_id"],"split":row["split"],
                          "solver":"reference","seed":local_seed,"node_budget":baseline_nodes,
                          "status":baseline.status,"attempts":baseline.attempts,
                          "valid_completed":baseline.valid_completed,
                          "archive":[{"objectives":list(score),
                                      "placements":[{"room_id":p.room_id,"x":p.x,"y":p.y,"w":p.w,"h":p.h,
                                                     "access":list(p.access)} for p in layout]}
                                     for score,layout in baseline.archive]})
        generated=action_groups(s,local_seed,groups,actions,budget,profile=profile,teacher=teacher)
        coverage.append({"scenario_id":s.id,"requested_groups":groups,"actual_groups":len(generated)})
        for g in generated:
            g.update(family_id=row["family_id"],split=row["split"],scenario_sha256=row["scenario_sha256"],
                     seed=local_seed)
            samples.append(g)
    labels=audit_labels(cases,samples)
    split_counts={}
    for split in sorted({r["split"] for r in cases}):
        c=[r for r in cases if r["split"]==split]; g=[r for r in samples if r["split"]==split]
        split_counts[split]={"families":len({r["family_id"] for r in c}),"scenarios":len(c),
                            "groups":len(g),"actions":sum(len(r["actions"]) for r in g),
                            "labels":dict(Counter(a["label"]["outcome"] for r in g for a in r["actions"]))}
    return {"cases":cases,"groups":samples,"baselines":baselines,
            "manifest":{"schema_version":SCHEMA_VERSION,"generator_version":generator_version,
                        "parameters":{"families":families,"variants":variants,"seed":seed,"groups":groups,
                                      "actions":actions,"rollout_budget":budget,"baseline_nodes":baseline_nodes},
                        "counts":{"scenarios":len(cases),"families":families,"groups":len(samples),
                                  "actions":sum(labels.values()),"labels":labels,
                                  "baseline_feasible":sum(bool(r["archive"]) for r in baselines)},
                        "split_counts":split_counts,"coverage":coverage,"split_audit":audit_splits(cases),
                        "feature_contract":"room graph + partial occupancy + candidate only; no target fields",
                        "source":"synthetic civilian concept grid; no external data",
                        "limitations":"Bounded search labels, not global optima. Exact geometry/group audit only; near-duplicate audit and external validation outstanding."}}


def save(data,out):
    out.mkdir(parents=True,exist_ok=True)
    # Keep actual split files separate for future training access control.
    hashes={}
    for split in sorted(data["manifest"]["split_counts"]):
        for key in ("cases","groups","baselines"):
            name=f"{split}.{key}.jsonl"
            hashes[name]=_write(out/name,(r for r in data[key] if r["split"]==split))
    manifest={**data["manifest"],"file_sha256":hashes,"source_commit":_commit(),"python":platform.python_version()}
    manifest["content_sha256"]=canonical_hash(data["manifest"]|{"file_sha256":hashes})
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--families",type=int,default=24); p.add_argument("--variants",type=int,default=2)
    p.add_argument("--seed",type=int,default=2026); p.add_argument("--groups",type=int,default=3)
    p.add_argument("--actions",type=int,default=6); p.add_argument("--budget",type=int,default=300)
    p.add_argument("--baseline-nodes",type=int,default=2000)
    p.add_argument("--output",type=Path,default=Path("data/processed/pilot-v1"))
    a=p.parse_args()
    try:
        result=build(a.families,a.variants,a.seed,a.groups,a.actions,a.budget,a.baseline_nodes)
        manifest=save(result,a.output)
        print(json.dumps({k:manifest[k] for k in ("counts","split_counts","content_sha256")},indent=2))
    except (ValueError,OSError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
