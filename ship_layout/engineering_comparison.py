"""Constrained exact controls, comparators and action-label pilot."""
import argparse
from dataclasses import asdict
from itertools import product
import json
from pathlib import Path
from collections import Counter
from .engineering import compile_engineering,domain_counts
from .advanced import solve_cp_sat,solve_nsga2
from .hybrid import solve_hybrid
from .learning_data import action_groups,decode_placement
from .expert import rollout
from .search import _domain,insert
from .validator import violations,objectives
from .metrics import archive_metrics
from .rankers import TabularRanker
from .tabular_features import FeatureContext
from .suite import canonical_hash

def rect(x,y,w,h):
    return {"shell":[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]],"holes":[]}

def tiny(impossible=False):
    raw={"id":"metric-tiny-impossible" if impossible else "metric-tiny-exact",
         "source_kind":"synthetic_design_demo","units":"m","delta_m":.5,
         "boundary":rect(0,0,3,3),"circulation":rect(0,1,3,1),"exclusions":[],
         "access_points_m":[[.25,1.25],[2.75,1.25]],
         "rooms":[{"id":k,"min_area_m2":1,"shapes_m":[[1,1]]} for k in ("a","b")],
         "relations":[["a","b",1]],"required":[],"forbidden":[]}
    spec={"rule_version":"metric-engineering-v1","basis":"synthetic_research_assumptions",
          "corridor_min_width_m":1,"zones":{"upper":rect(0,2,3,1)},
          "rooms":{k:{"zone":"upper" if k=="a" else None,"min_side_m":1,
                       "min_contact_m":2 if impossible and k=="a" else .75,
                       "max_corridor_path_m":2} for k in ("a","b")}}
    return compile_engineering(raw,spec)

def oracle(c):
    """Enumerate original unfiltered candidate product; independent leaf audit."""
    s=c.scenario
    ds=[list(_domain(s,r)) for r in s.rooms]
    if len(ds)!=2:raise ValueError("oracle restricted to two-room controls")
    archive={};valid=0
    for items in product(*ds):
        layout=tuple(sorted(v[0] for v in items))
        if violations(s,layout):continue
        try:
            c.validate(layout)
        except RuntimeError as exc:
            if str(exc)!="engineering constraint disagreement":raise
            continue
        valid+=1
        insert(archive,objectives(s,layout),layout)
    return tuple(sorted(archive.items())),valid

def exact_control(c):
    expected,n=oracle(c)
    s=c.scenario
    h=solve_hybrid(s,"local",budget=100000,constraints=c,optimized=True)
    cp=solve_cp_sat(s,seconds=10.,seed=7,constraints=c)
    front=lambda a:[q for q,_ in a]
    if h.status!="COMPLETE" or cp.status!="COMPLETE" or front(h.archive)!=front(expected) or front(cp.archive)!=front(expected) or h.work["valid_completed"]!=n:
        raise RuntimeError("exact control disagreement")
    ds={r.id:list(_domain(s,r)) for r in s.rooms}
    teacher=rollout(s,ds,sorted(ds),[],100000,constraints=c)
    if teacher["status"]!="COMPLETE" or teacher["valid_completions"]!=n:
        raise RuntimeError("teacher completion count disagreement")
    return {"scenario":s.id,"valid_layouts":n,"front":front(expected),
            "teacher_outcome":teacher["outcome"],"cp_status":cp.status,"hybrid_status":h.status}

def labels(c,seed=7):
    s=c.scenario;ctx=FeatureContext(s,c.accepts)
    groups=action_groups(s,seed,groups=6,actions=6,budget=200,profile="stratified",constraints=c)
    counts=Counter();informative=0
    for group in groups:
        partial=tuple(decode_placement(p) for p in group["partial"])
        if any(p not in ctx.by_p for p in partial):
            raise RuntimeError("invalid labeled prefix")
        costs=set()
        for row in group["actions"]:
            p=decode_placement(row["action"])
            if p not in ctx.by_p or not ctx.legal(ctx.by_p[p],[ctx.by_p[q] for q in partial]):
                raise RuntimeError("invalid labeled action")
            row["features"]=ctx.vector(partial,group["target"],p)
            label=row["label"];counts[label["outcome"]]+=1
            if label["outcome"]=="FOUND":
                layout=tuple(decode_placement(q) for q in label["best_layout"])
                c.validate(layout)
                if not set(partial+(p,))<=set(layout) or list(objectives(s,layout))!=label["best_objectives"]:
                    raise RuntimeError("label certificate mismatch")
                costs.add(label["cost_numerator"])
            elif label["outcome"]=="NO_COMPLETION" and label["status"]!="COMPLETE":
                raise RuntimeError("false negative label")
        informative+=len(costs)>1
    return groups,{"groups":len(groups),"actions":sum(counts.values()),"outcomes":dict(counts),"informative_groups":informative}

def run(out,ml):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    controls=[exact_control(tiny()),exact_control(tiny(True))]
    data=json.loads(Path("examples/engineering_deck.json").read_text())
    c=compile_engineering(data["design"],data["requirements"]);s=c.scenario
    ranker=TabularRanker(ml/"development-model.joblib",ml/"report.json",trusted=True)
    rows=[]
    for method in ("local","handcrafted","ml","cp_sat","nsga2"):
        if method=="cp_sat":r=solve_cp_sat(s,seconds=2.,seed=7,constraints=c)
        elif method=="nsga2":r=solve_nsga2(s,population=32,generations=100000,seed=7,seconds=2.,constraints=c)
        else:r=solve_hybrid(s,method,ranker=ranker if method=="ml" else None,budget=10**12,seconds=2.,seed=7,optimized=True,constraints=c)
        row={"method":method,"status":r.status,"elapsed_s":r.elapsed_s,"work":r.work,
             "metrics":archive_metrics(s,r.archive),
             "designs":[{"objectives":list(q),"placements":[asdict(p) for p in layout],"audit":c.validate(layout)} for q,layout in r.archive]}
        rows.append(row)
        print("CONSTRAINED_RUN "+json.dumps({k:v for k,v in row.items() if k!="designs"},allow_nan=False),flush=True)
    groups,quality=labels(c)
    report={"schema_version":"0.20","scenario_hash":canonical_hash(data),"controls":controls,"runs":rows,
            "domain_counts":domain_counts(c),"label_quality":quality,"holdout_files_read":False,
            "real_vessel_geometry_used":False,"warning":"Single synthetic development case, cooperative two-second budgets, compilation/model load excluded. Not a scientific ranking. Frozen toy-model inference is exploratory. Label pilot not a training dataset."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    (out/"groups.json").write_text(json.dumps(groups,indent=2,allow_nan=False)+"\n")
    print("CONSTRAINED_CONTROLS "+json.dumps(controls),flush=True)
    print("CONSTRAINED_LABELS "+json.dumps(quality),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("results/engineering-comparison"))
    p.add_argument("--ml",type=Path,default=Path("results/ml-pilot"))
    a=p.parse_args();run(a.output,a.ml)
if __name__=="__main__":main()
