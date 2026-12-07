"""Same-budget online development comparison of fixed ordinal checkpoints."""
import argparse,csv,hashlib,json,statistics
from pathlib import Path
from random import Random
from time import perf_counter
from types import SimpleNamespace
from collections import defaultdict
from .metric_rank_learning import load_checkpoint,predict,VERSION,VARIANTS
from .metric_training import read_records
from .metric_rankers import MetricModels
from .metric_benchmark import select_cases,execute,verify_predictions,WALL,BRANCHES,SEEDS,macro,hv,overrun
from .engineering_feature_audit import load,FROZEN_SOURCE,FROZEN_HASH
from .engineering_features import EngineeringEncoder,pyg_data
from .engineering import compile_engineering
from .metric_dataset import grid_dict
from .ml_baseline import ranking_metrics,classification_metrics,decision_metrics
from .suite import canonical_hash
from .design_preview import svg

METHODS=("local","handcrafted","pairwise","old_gnn","graph_rank","graph_pointwise","mlp_rank","nsga2")
BRANCH_METHODS=METHODS[:-1]

class OrdinalRanker:
    def __init__(self,c,model):
        self.c=c;self.model=model;self.encoder=None
    def __call__(self,ctx,partial,target,candidates,check):
        import torch
        from torch_geometric.data import Batch
        start=perf_counter();check()
        if self.encoder is None or self.encoder.ctx is not ctx:self.encoder=EngineeringEncoder(self.c,ctx)
        values=[];graphs=[]
        for p in candidates:
            check();v=self.encoder.vector(partial,target,p)
            if self.model.mode=="tabular":values.append(v)
            else:graphs.append(pyg_data(self.encoder.graph(partial,target,p,tabular=v)))
        feature=perf_counter()-start;start=perf_counter();scores=[]
        with torch.inference_mode():
            if self.model.mode=="tabular":
                for i in range(0,len(values),64):
                    check();c,_=self.model(SimpleNamespace(tabular=torch.tensor(values[i:i+64],dtype=torch.float32)))
                    scores.extend(c.tolist())
            else:
                for i in range(0,len(graphs),64):
                    check();c,_=self.model(Batch.from_data_list(graphs[i:i+64]));scores.extend(c.tolist())
        return scores,feature,perf_counter()-start

class Provider:
    def __init__(self,model):self.model=model
    def ranker(self,c,mode):
        if mode!="gnn":raise ValueError("wrong controller policy")
        return OrdinalRanker(c,self.model)

def run(dataset,features,old_dir,out):
    import torch
    import ortools.sat.python.cp_model,pymoo.algorithms.moo.nsga2,pymoo.optimize
    torch.set_num_threads(1)
    _,_,splits=load(dataset,FROZEN_SOURCE,require_ready=True)
    old=MetricModels(old_dir,trusted=True);replay=verify_predictions(old,dataset,features)
    training=json.loads((out/"training.json").read_text())
    if (training["protocol"]["version"]!=VERSION or training["protocol"]["dataset_hash"]!=FROZEN_HASH
        or training["protocol_sha256"]!=canonical_hash(training["protocol"]) or training["holdout_files_read"]
        or training["real_vessel_training_actions"]!=0 or len(training["runs"])!=12):
        raise ValueError("training report mismatch")
    va=read_records(dataset,features)["validation"]
    providers={};load_s={};parity={}
    for variant in VARIANTS:
        start=perf_counter();model=load_checkpoint(out/(variant+".pt"),training["checkpoint_sha256"][variant],variant)
        load_s[variant]=perf_counter()-start
        scores,prob=predict(model,va)
        expected=next(r for r in training["runs"] if r["variant"]==variant and r["seed"]==7)
        actual={"ranking":ranking_metrics(va,scores),"classification":classification_metrics(va,prob),"decision_ordinal":decision_metrics(va,scores)}
        if actual!={k:expected[k] for k in actual}:raise RuntimeError("ordinal prediction replay mismatch")
        # Verify the graph-free MLP online path is numerically equivalent.
        if model.mode=="tabular":
            with torch.inference_mode():
                pure=[]
                for i in range(0,len(va),64):
                    c,_=model(SimpleNamespace(tabular=torch.tensor([r["x"] for r in va[i:i+64]],dtype=torch.float32)));pure.extend(c.tolist())
            if not torch.allclose(torch.tensor(scores),torch.tensor(pure)):raise RuntimeError("MLP online mismatch")
        parity[variant]={"actions":len(va),"passed":True}
        providers[variant]=Provider(model)
    cases=select_cases(splits["validation"]["cases"])
    blocks=[];contracts={};compilation={}
    for case in cases:
        start=perf_counter();c=compile_engineering(case["design"],case["requirements"])
        if grid_dict(c.scenario)!=case["scenario"]:raise RuntimeError("scenario compilation mismatch")
        contracts[c.scenario.id]=c;compilation[c.scenario.id]=perf_counter()-start
        for seed in SEEDS:
            for kind,limit in [("wall",v) for v in WALL]+[("branches",BRANCHES)]:
                methods=list(METHODS if kind=="wall" else BRANCH_METHODS)
                Random(int(canonical_hash([case["contract_sha256"],seed,kind,limit])[:16],16)).shuffle(methods)
                blocks.append((case,seed,kind,limit,methods))
    Random(823).shuffle(blocks);rows=[]
    previews=out/"previews";previews.mkdir(exist_ok=True)
    for block,(case,seed,kind,limit,methods) in enumerate(blocks):
        sid=case["scenario"]["id"];c=contracts[sid]
        for pos,method in enumerate(methods):
            alias="gnn" if method in providers or method=="old_gnn" else method
            r,front=execute(c,providers.get(method,old),alias,kind,limit,seed)
            r.update(method=method,scenario_id=sid,family_id=case["family_id"],template_group=case["template_group"],
                     profile=case["profile"],block=block,run_order=pos,contract_sha256=case["contract_sha256"])
            rows.append(r)
            if kind=="wall" and limit==max(WALL) and seed==SEEDS[0]:
                (previews/f"{sid}-{method}.svg").write_text(svg(c.scenario,front,f"{sid} | {method} | {limit}s",c.raw,c.mapping),encoding="utf-8")
        print(f"GROUPED_BENCH_PROGRESS {block+1}/{len(blocks)}",flush=True)
    keys={(r["scenario_id"],r["seed"],r["kind"],r["limit"],r["method"]) for r in rows}
    if len(keys)!=230 or len(rows)!=230:raise RuntimeError("paired run matrix mismatch")
    by=defaultdict(list);summary=[]
    for r in rows:by[r["kind"],r["limit"]].append(r)
    for (kind,limit),rs in sorted(by.items()):
        index={(r["scenario_id"],r["seed"],r["method"]):r for r in rs}
        for method in METHODS if kind=="wall" else BRANCH_METHODS:
            rr=[r for r in rs if r["method"]==method]
            if len(rr)!=10:raise RuntimeError("unpaired experiment")
            deltas={}
            for baseline in ("local","handcrafted","pairwise","old_gnn","graph_pointwise")+(("nsga2",) if kind=="wall" else ()):
                d=[hv(r)-hv(index[r["scenario_id"],r["seed"],baseline]) for r in rr]
                deltas[baseline]={"mean_delta":statistics.mean(d),"wins_ties_losses":[sum(x>1e-12 for x in d),sum(abs(x)<=1e-12 for x in d),sum(x< -1e-12 for x in d)]}
            times=[r["first_feasible_s"] for r in rr if r["first_feasible_s"] is not None]
            item={"method":method,"kind":kind,"limit":limit,"runs":len(rr),"macro_hv":macro(rr,hv),
                  "feasible_runs":len(times),"median_first_s_success_only":statistics.median(times) if times else None,
                  "median_elapsed_s":statistics.median(r["elapsed_s"] for r in rr),
                  "median_ranking_fraction":statistics.median(r["work"].get("ranking_s",0)/max(r["elapsed_s"],1e-12) for r in rr) if method!="nsga2" else None,
                  "median_feature_s_completed_calls":statistics.median(r["work"].get("feature_s",0) for r in rr) if method!="nsga2" else None,
                  "median_inference_s_completed_calls":statistics.median(r["work"].get("inference_s",0) for r in rr) if method!="nsga2" else None,
                  "overruns":sum(overrun(r) for r in rr),"late_incumbents":sum(r["late_incumbents"] for r in rr),"paired":deltas}
            if kind=="wall":item["restricted_mean_first_s"]=macro(rr,lambda r:limit if r["first_feasible_s"] is None else r["first_feasible_s"])
            summary.append(item);print("GROUPED_BENCH "+json.dumps(item,allow_nan=False),flush=True)
    protocol={"version":"metric-grouped-online-v1","dataset_hash":FROZEN_HASH,"training_protocol_sha256":training["protocol_sha256"],
              "checkpoints":training["checkpoint_sha256"],"old_models":old.digests,
              "case_hashes":[r["contract_sha256"] for r in cases],"methods":list(METHODS),
              "branch_methods":list(BRANCH_METHODS),"seeds":list(SEEDS),"wall_seconds":list(WALL),"branch_limit":BRANCHES}
    report={"protocol":protocol,"protocol_sha256":canonical_hash(protocol),"old_prediction_replay":replay,
            "new_prediction_replay":parity,"old_model_load_s":old.load_s,"new_model_load_s":load_s,"compilation_s":compilation,
            "holdout_files_read":False,"real_vessel_geometry_used":False,"runs":rows,"summary":summary,
            "note":"Paired development validation, warm CPU inference, strict timed archive; ordinal score only for new variants. Old GNN uses cost/probability combination. Same-batch pointwise ordinal control isolates training objective. No-edge model is offline only. Not a blind performance claim."}
    (out/"benchmark.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    fields=["scenario_id","profile","seed","kind","limit","method","status","elapsed_s","first_feasible_s","overrun_s","normalized_hypervolume","has_feasible","archive_size","ranking_s","feature_s","inference_s"]
    with (out/"runs.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:
            flat={**r,**r["metrics"],**r["work"]};w.writerow({k:flat.get(k) for k in fields})
    print("GROUPED_BENCH_DONE "+json.dumps({"runs":len(rows),"audited_archive_layouts":sum(r["metrics"]["archive_size"] for r in rows),
              "protocol_sha256":report["protocol_sha256"]}),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/metric-v2"))
    p.add_argument("--features",type=Path,default=Path("results/engineering-features"))
    p.add_argument("--old-models",type=Path,default=Path("results/metric-training"))
    p.add_argument("--output",type=Path,default=Path("results/metric-rank-learning"))
    a=p.parse_args();run(a.dataset,a.features,a.old_models,a.output)
if __name__=="__main__":main()
