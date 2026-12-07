"""P6.5b: paired, constraint-matched development-only online benchmark."""
import argparse,csv,hashlib,json,os,platform,statistics
from collections import defaultdict
from importlib.metadata import version
from pathlib import Path
from random import Random
from time import perf_counter
from .engineering import compile_engineering
from .engineering_feature_audit import load,FROZEN_HASH,FROZEN_SOURCE
from .metric_dataset import grid_dict
from .metric_training import read_records
from .metric_rankers import MetricModels
from .engineering_features import pyg_data
from .ml_baseline import ranking_metrics,classification_metrics,decision_metrics
from .hybrid import solve_hybrid
from .advanced import solve_cp_sat,solve_nsga2
from .metrics import archive_metrics
from .search import insert
from .benchmark import pack
from .design_preview import svg
from .suite import canonical_hash

METHODS=("random","local","handcrafted","pairwise","combined","gnn","cp_sat","nsga2")
BRANCH_METHODS=METHODS[:6]
SEEDS=(7,19)
WALL=(.5,2.)
BRANCHES=150

def select_cases(cases):
    families=defaultdict(list)
    for r in cases:
        if r["split"]!="validation":raise ValueError("validation only")
        families[r["family_id"]].append(r)
    rows=[min(rs,key=lambda r:r["scenario"]["id"]) for _,rs in sorted(families.items())]
    if len(rows)!=5 or len({r["template_group"] for r in rows})!=5 or {r["profile"] for r in rows}!={0,1,2,3}:
        raise ValueError("unexpected validation coverage")
    return rows

def plan(cases):
    blocks=[]
    for case in cases:
        for seed in SEEDS:
            for kind,limit in [("wall",v) for v in WALL]+[("branches",BRANCHES)]:
                methods=list(METHODS if kind=="wall" else BRANCH_METHODS)
                Random(int(canonical_hash([case["contract_sha256"],seed,kind,limit])[:16],16)).shuffle(methods)
                blocks.append((case,seed,kind,limit,methods))
    Random(823).shuffle(blocks)
    return blocks

class TimedFront:
    """Observe independently validated archive insertions, exclude late incumbents."""
    def __init__(self,limit=None):
        self.limit=limit;self.archive={};self.events=[];self.late=0;self.first=None
    def __call__(self,t,q,layout):
        if self.limit is not None and t>self.limit:
            self.late+=1;return
        if self.first is None:self.first=t
        insert(self.archive,q,layout)
        self.events.append({"elapsed_s":t,"objectives":list(q)})
    def result(self):return tuple(sorted(self.archive.items()))

def verify_predictions(models,dataset,features):
    # Same frozen validation actions, not held-out. Check saved-model metrics.
    import numpy as np,torch
    from torch_geometric.data import Batch
    data=read_records(dataset,features)["validation"]
    x=np.asarray([r["x"] for r in data]);b=models.bundle
    check=lambda a,b:abs(a-b)<=1e-9
    pair=ranking_metrics(data,models.ml(x,"pairwise"))["family_macro_pairwise"]
    cost=b["regressor"].predict(x[:,:b["regressor_dim"]])
    p=b["classifier"].predict_proba(x[:,:b["classifier_dim"]])[:,1]
    combined=decision_metrics(data,models.ml(x,"combined"))["FOUND"]
    c=[];prob=[]
    with torch.inference_mode():
        for i in range(0,len(data),64):
            cc,ll=models.graph(Batch.from_data_list([pyg_data(r["graph"]) for r in data[i:i+64]]))
            c.extend(cc.tolist());prob.extend(torch.sigmoid(ll).tolist())
    gr=ranking_metrics(data,c)["family_macro_pairwise"]
    ap=classification_metrics(data,prob)["average_precision"]
    r=models.report;seed7=next(v for v in r["gnn"]["runs"] if v["mode"]=="graph" and v["seed"]==7)
    if not all(check(a,b) for a,b in (
        (pair,r["ml"]["ranking"]["pairwise_44"]["family_macro_pairwise"]),
        (ranking_metrics(data,cost)["family_macro_pairwise"],r["ml"]["ranking"]["xgb_44"]["family_macro_pairwise"]),
        (classification_metrics(data,p)["average_precision"],r["ml"]["classification"]["logistic_26"]["average_precision"]),
        (combined,r["ml"]["decision"]["learned"]["FOUND"]),
        (gr,seed7["ranking"]["family_macro_pairwise"]),(ap,seed7["classification"]["average_precision"]))):
        raise RuntimeError("frozen model prediction metrics mismatch")
    return {"actions":len(data),"pairwise_accuracy":pair,"graph_accuracy":gr,"graph_ap":ap,"passed":True}

def execute(c,models,method,kind,limit,seed):
    s=c.scenario;wall=kind=="wall";front=TimedFront(limit if wall else None)
    if method in BRANCH_METHODS:
        mode=method if method in ("random","local","handcrafted") else ("gnn" if method=="gnn" else "ml")
        ranker=None if mode==method and method!="gnn" else models.ranker(c,method)
        r=solve_hybrid(s,mode,ranker=ranker,seed=seed,budget=10**12 if wall else limit,
                       seconds=limit if wall else None,optimized=True,constraints=c,on_incumbent=front)
        if r.work["fallback_count"]:raise RuntimeError("unexpected fallback")
    elif method=="cp_sat" and wall:
        r=solve_cp_sat(s,limit,seed,constraints=c,on_incumbent=front)
    elif method=="nsga2" and wall:
        r=solve_nsga2(s,32,100000,seed,seconds=limit,constraints=c,on_incumbent=front)
    else:raise ValueError("invalid method/budget")
    strict=front.result()
    if (not wall or not front.late) and strict!=r.archive:
        raise RuntimeError("observer/archive mismatch")
    if r.status=="COMPLETE" and not r.archive:raise RuntimeError("witness contradiction")
    if bool(strict)!=(front.first is not None):raise RuntimeError("first feasible mismatch")
    for _,layout in r.archive:c.validate(layout)
    designs=pack(s,strict)
    for item,(_,layout) in zip(designs,strict):
        item["audit"]=c.validate(layout)
    m=archive_metrics(s,strict)
    return {"method":method,"kind":kind,"limit":limit,"seed":seed,"status":r.status,
            "elapsed_s":r.elapsed_s,"first_feasible_s":front.first,"solver_first_feasible_s":r.first_feasible_s,
            "overrun_s":max(0,r.elapsed_s-limit) if wall else 0.,"late_incumbents":front.late,
            "work":r.work,"metrics":m,"archive":designs,"incumbent_events":front.events,
            "returned_archive_metrics":archive_metrics(s,r.archive),"audited_returned_layouts":len(r.archive)},strict

def macro(rows,fn):
    groups=defaultdict(list)
    for r in rows:groups[r["template_group"]].append(fn(r))
    return statistics.mean(statistics.mean(v) for v in groups.values())
def hv(r):return r["metrics"]["normalized_hypervolume"]
def overrun(r):return r["kind"]=="wall" and r["overrun_s"]>max(.01,.05*r["limit"])
def summarize(rows):
    buckets=defaultdict(list);result=[]
    for r in rows:buckets[(r["kind"],r["limit"])].append(r)
    for (kind,limit),rs in sorted(buckets.items()):
        methods=METHODS if kind=="wall" else BRANCH_METHODS
        index={(r["scenario_id"],r["seed"],r["method"]):r for r in rs}
        for method in methods:
            selected=[r for r in rs if r["method"]==method]
            if len(selected)!=10:raise ValueError("missing paired runs")
            pairs={}
            for baseline in ("local","handcrafted")+(("nsga2","cp_sat") if kind=="wall" else ()):
                diffs=[hv(r)-hv(index[(r["scenario_id"],r["seed"],baseline)]) for r in selected]
                pairs[baseline]={"mean_hv_delta":statistics.mean(diffs),"wins_ties_losses":[sum(x>1e-12 for x in diffs),sum(abs(x)<=1e-12 for x in diffs),sum(x< -1e-12 for x in diffs)]}
            first=[r["first_feasible_s"] for r in selected if r["first_feasible_s"] is not None]
            r={"kind":kind,"limit":limit,"method":method,"runs":len(selected),
               "geometry_groups":len({x["template_group"] for x in selected}),
               "feasible_runs":len(first),"macro_hv":macro(selected,hv),
               "macro_feasible_rate":macro(selected,lambda x:float(x["metrics"]["has_feasible"])),
               "mean_archive_size":statistics.mean(x["metrics"]["archive_size"] for x in selected),
               "median_elapsed_s":statistics.median(x["elapsed_s"] for x in selected),
               "median_first_feasible_s_success_only":statistics.median(first) if first else None,
               "overrun_count":sum(overrun(x) for x in selected),"late_incumbents":sum(x["late_incumbents"] for x in selected),
               "max_overrun_s":max(x["overrun_s"] for x in selected),"pairs":pairs,
               "median_ranking_s":statistics.median(x["work"]["ranking_s"] for x in selected) if method in BRANCH_METHODS else None,
               "median_feature_s_completed_calls":statistics.median(x["work"]["feature_s"] for x in selected) if method in BRANCH_METHODS else None,
               "median_inference_s_completed_calls":statistics.median(x["work"]["inference_s"] for x in selected) if method in BRANCH_METHODS else None,
               "median_ranking_fraction":statistics.median(x["work"]["ranking_s"]/max(x["elapsed_s"],1e-12) for x in selected) if method in BRANCH_METHODS else None,
               "profile":{str(p):{"runs":len(sub),"mean_hv":statistics.mean(map(hv,sub)),"feasible_runs":sum(x["metrics"]["has_feasible"] for x in sub)}
                          for p in sorted({x["profile"] for x in selected}) for sub in [[x for x in selected if x["profile"]==p]]}}
            if kind=="wall":
                r["restricted_mean_first_s"]=macro(selected,lambda x:limit if x["first_feasible_s"] is None else x["first_feasible_s"])
            result.append(r)
    return result

def run(dataset,features,model_dir,out):
    import torch
    import ortools.sat.python.cp_model,pymoo.algorithms.moo.nsga2,pymoo.optimize
    torch.set_num_threads(1)
    m,_,splits=load(dataset,FROZEN_SOURCE,require_ready=True)
    models=MetricModels(model_dir,trusted=True)
    parity=verify_predictions(models,dataset,features)
    cases=select_cases(splits["validation"]["cases"])
    protocol={"version":"metric-hybrid-dev-v1","dataset_hash":FROZEN_HASH,"model_digests":models.digests,
              "case_hashes":[r["contract_sha256"] for r in cases],"seeds":list(SEEDS),"wall_seconds":list(WALL),"branch_limit":BRANCHES,
              "methods":list(METHODS),"branch_methods":list(BRANCH_METHODS),"population":32,"timing":"warm model, solver internal wall clock includes setup and scoring; strictly on-time validated archive insertions; common compilation and model load separate"}
    out.mkdir(parents=True,exist_ok=True);preview=out/"previews";preview.mkdir(exist_ok=True)
    rows=[];compilation={}
    contracts={}
    for case in cases:
        start=perf_counter();c=compile_engineering(case["design"],case["requirements"])
        if grid_dict(c.scenario)!=case["scenario"]:raise RuntimeError("scenario compilation mismatch")
        compilation[c.scenario.id]=perf_counter()-start;contracts[c.scenario.id]=c
    for block,(case,seed,kind,limit,methods) in enumerate(plan(cases)):
        sid=case["scenario"]["id"];c=contracts[sid]
        for pos,method in enumerate(methods):
            r,front=execute(c,models,method,kind,limit,seed)
            r.update(scenario_id=sid,family_id=case["family_id"],template_group=case["template_group"],
                     profile=case["profile"],block=block,run_order=pos,contract_sha256=case["contract_sha256"])
            rows.append(r)
            if kind=="wall" and limit==max(WALL) and seed==SEEDS[0]:
                (preview/f"{sid}-{method}.svg").write_text(svg(c.scenario,front,f"{sid} | {method} | {limit}s",c.raw,c.mapping),encoding="utf-8")
        print(f"METRIC_BENCH_PROGRESS {block+1}/30",flush=True)
    keys={(r["scenario_id"],r["seed"],r["kind"],r["limit"],r["method"]) for r in rows}
    if len(keys)!=220 or len(rows)!=220:raise RuntimeError("run matrix incomplete")
    summary=summarize(rows)
    report={"schema_version":"0.25","protocol":protocol,"protocol_sha256":canonical_hash(protocol),
            "prediction_replay":parity,"model_load_s":models.load_s,"compilation_s":compilation,
            "environment":{"python":platform.python_version(),"platform":platform.platform(),"cpu_count":os.cpu_count(),
                           "versions":{k:version(k) for k in ("torch","torch-geometric","numpy","ortools","pymoo","scikit-learn","xgboost")},
                           "threads":{k:os.environ.get(k) for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS")}},
            "holdout_files_read":False,"real_vessel_geometry_used":False,"cases":cases,"runs":rows,"summary":summary,
            "limitations":"Five development geometry groups, 2 seeds, synthetic; descriptive comparison only, no blind or real vessel evidence. Cooperative solver deadlines, strict timed archive. Ranking time includes interrupted calls, feature/inference components count completed calls only. CP branches/NSGA evaluations not comparable with hybrid branch count. Completed placements include access variants, not unique physical layouts. Gap proxy is bounding-box unused cells, not true unused deck area."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    fields=["scenario_id","family_id","template_group","profile","seed","kind","limit","method","status","elapsed_s","first_feasible_s","overrun_s","late_incumbents","normalized_hypervolume","has_feasible","archive_size","best_access_raw","best_gap_raw","attempts","valid_completed","valid_decodes","validated_incumbents","ranking_s","feature_s","inference_s"]
    with (out/"runs.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:
            flat={**r,**r["metrics"],**r["work"]};w.writerow({k:flat.get(k) for k in fields})
    for item in summary:print("METRIC_BENCH "+json.dumps(item,allow_nan=False),flush=True)
    print("METRIC_BENCH_DONE "+json.dumps({"runs":len(rows),"wall_runs":sum(r["kind"]=="wall" for r in rows),
          "branch_runs":sum(r["kind"]=="branches" for r in rows),"audited_returned_layouts":sum(r["audited_returned_layouts"] for r in rows),
          "strict_archive_layouts":sum(r["metrics"]["archive_size"] for r in rows),"prediction_replay":parity,"protocol_sha256":report["protocol_sha256"]}),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/metric-v2"))
    p.add_argument("--features",type=Path,default=Path("results/engineering-features"))
    p.add_argument("--models",type=Path,default=Path("results/metric-training"))
    p.add_argument("--output",type=Path,default=Path("results/metric-benchmark"))
    a=p.parse_args();run(a.dataset,a.features,a.models,a.output)
if __name__=="__main__":main()
