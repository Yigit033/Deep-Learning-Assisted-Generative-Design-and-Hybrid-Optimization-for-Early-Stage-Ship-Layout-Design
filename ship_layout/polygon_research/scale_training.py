"""Predeclared large-scale pilot: train / validation admission / held-out benchmark."""
import argparse,json,hashlib,random
from pathlib import Path
from time import perf_counter
from collections import Counter
import numpy as np
import torch
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from xgboost import XGBRanker
from .scale_engine import VERSION,NODE_NAMES,EDGE_NAMES,TAB_DIM,search
from .scale_dataset import build,compile_family
from .scale_models import ScaleGNN,pairs,train_graph,predict
from .polygon_training import score_groups
from .advanced_polygon import exact_front,nsga2
from .polygon_search import hv

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False)+"\n",encoding="utf8")
def load(root,*,trusted=False):
    if not trusted:raise PermissionError("trusted self-produced artifact required")
    root=Path(root);m=json.loads((root/"manifest.json").read_text())
    expected={"dataset.npz","families.json","linear.json","xgb7.json","xgb19.json","gnn7.pt","gnn19.pt","noedge7.pt"}
    if m["version"]!=VERSION or m["node_names"]!=list(NODE_NAMES) or m["edge_names"]!=list(EDGE_NAMES) or m["tab_dim"]!=TAB_DIM or m["real_training_actions"]!=0 or set(m["hashes"])!=expected:
        raise ValueError("checkpoint contract")
    if any(sha(root/k)!=v for k,v in m["hashes"].items()):raise ValueError("artifact hash mismatch")
    l=json.loads((root/"linear.json").read_text());coef,mean,scale=map(np.asarray,(l["coef"],l["mean"],l["scale"]))
    if any(v.shape!=(TAB_DIM,) or not np.isfinite(v).all() for v in (coef,mean,scale)) or (scale<=0).any():raise ValueError("linear contract")
    # Offset cancels for sibling ranking, but preserve training standardization.
    out={"linear":lambda f:((np.stack([x[0] for x in f])-mean)/scale)@coef}
    for seed in (7,19):
        x=XGBRanker(n_jobs=1);x.load_model(root/f"xgb{seed}.json")
        out[f"xgb{seed}"]=lambda f,x=x:-x.predict(np.stack([z[0] for z in f]))
    for name,mode,seed in (("gnn7","graph",7),("gnn19","graph",19),("noedge7","no_edges",7)):
        model=ScaleGNN(mode);cp=torch.load(root/(name+".pt"),map_location="cpu",weights_only=True)
        if cp["version"]!=VERSION or cp["mode"]!=mode or cp["seed"]!=seed:raise ValueError("graph contract")
        model.load_state_dict(cp["state_dict"],strict=True);model.eval()
        if not all(torch.isfinite(x).all() for x in model.state_dict().values()):raise ValueError("nonfinite model")
        out[name]=lambda f,m=model:predict(m,f)
    return out

def run_family(i,models,phase,selected=None):
    t=perf_counter();c,e,home=compile_family(i);compile_s=perf_counter()-t
    rows=[];names=["bound","linear","xgb7","gnn7","noedge7"]
    if phase=="test":names.append("adaptive")
    budgets=(.25,) if phase=="validation" else (.25,1.)
    for seconds in budgets:
        for seed in ((7,) if phase=="validation" else (7,19)):
            # Rotate method order to reduce systematic warmup/thermal bias.
            order=names.copy();random.Random(i*100+seed+int(seconds*100)).shuffle(order)
            for name in order:
                ranker=models.get(selected if name=="adaptive" else name)
                r=search(e,ranker,seconds=seconds,seed=seed,selective=name=="adaptive")
                rows.append({"family":i,"rooms":e.n,"split":phase,"method":name,"budget_s":seconds,"seed":seed,
                   "compile_s":compile_s,"active_policy":selected if name=="adaptive" else name,**r})
    if phase=="test":
        for name in ("cp_sat","reference_nsga2"):
            e.clear();t=perf_counter()
            front,meta=exact_front(c,"cp_sat",1.) if name=="cp_sat" else nsga2(c,seconds=1.,seed=7)
            elapsed=perf_counter()-t;t=perf_counter()
            for g in front.values():c.certify(g)
            rows.append({"family":i,"rooms":e.n,"split":phase,"method":name,"budget_s":1.,"seed":7,
                "compile_s":compile_s,"search_s":elapsed,"audit_s":perf_counter()-t,"hv":hv(e,front),
                "front":[list(q) for q in sorted(front)],"certified_designs":len(front),"external_comparator":True,"meta":meta})
    print("SCALE_BENCH "+json.dumps({"family":i,"rooms":e.n,"candidates":c.n,"compile_s":compile_s,
        "results":[{k:r[k] for k in ("method","budget_s","seed","hv","certified_designs")} for r in rows]}),flush=True)
    e.clear();c.p.road.route.cache_clear()
    return rows

def admission(rows):
    base=[r for r in rows if r["method"]=="bound"];ref={r["family"]:r for r in base}
    scores={}
    for name in ("linear","xgb7","gnn7","noedge7"):
        rs=[r for r in rows if r["method"]==name];gains=[r["hv"]-ref[r["family"]]["hv"] for r in rs]
        scores[name]={"mean_hv_gain":float(np.mean(gains)),"feasible_runs":sum(r["certified_designs"]>0 for r in rs),
            "families_won":sum(g>1e-8 for g in gains),"families_lost":sum(g< -1e-8 for g in gains)}
    eligible=[k for k,v in scores.items() if v["mean_hv_gain"]>.002 and v["feasible_runs"]>=sum(r["certified_designs"]>0 for r in base) and v["families_won"]>=2]
    selected=max(eligible,key=lambda k:scores[k]["mean_hv_gain"]) if eligible else "bound"
    return selected,scores

def main(output):
    root=Path(output);root.mkdir(parents=True,exist_ok=False);torch.set_num_threads(1)
    t=perf_counter();d,families=build();dataset_s=perf_counter()-t
    np.savez_compressed(root/"dataset.npz",**d);dump(root/"families.json",families)
    tr,va,te=[np.flatnonzero(d["split"]==s) for s in ("train","validation","test")]
    assert all(not(set(d["family"][a])&set(d["family"][b])) for a,b in ((tr,va),(tr,te),(va,te)))
    ps=pairs(d,tr);t=perf_counter();sc=StandardScaler().fit(d["tab"][tr])
    diff=sc.transform(d["tab"][ps[:,1]])-sc.transform(d["tab"][ps[:,0]])
    lr=LogisticRegression(C=.5,fit_intercept=False,max_iter=1000).fit(np.concatenate([diff,-diff]),np.concatenate([np.ones(len(diff)),np.zeros(len(diff))]))
    dump(root/"linear.json",{"coef":lr.coef_[0].tolist(),"mean":sc.mean_.tolist(),"scale":sc.scale_.tolist()})
    # XGB pairwise labels: within-group ordinal relevance; larger is better.
    labels=[];groups=[]
    for g in np.unique(d["group"][tr]):
        ys=d["target"][tr[d["group"][tr]==g]];groups.append(len(ys));labels.extend((len(np.unique(ys))-1-np.searchsorted(np.unique(ys),ys)).tolist())
    for seed in (7,19):
        x=XGBRanker(objective="rank:pairwise",n_estimators=110,max_depth=4,learning_rate=.07,subsample=.9,colsample_bytree=.9,random_state=seed,n_jobs=1)
        x.fit(d["tab"][tr],np.asarray(labels),group=groups);x.save_model(root/f"xgb{seed}.json")
    for name,mode,seed in (("gnn7","graph",7),("gnn19","graph",19),("noedge7","no_edges",7)):
        model=train_graph(d,ps,mode,seed);torch.save({"version":VERSION,"mode":mode,"seed":seed,"state_dict":model.state_dict()},root/(name+".pt"))
    training_s=perf_counter()-t
    files=["dataset.npz","families.json","linear.json","xgb7.json","xgb19.json","gnn7.pt","gnn19.pt","noedge7.pt"]
    dump(root/"manifest.json",{"version":VERSION,"node_names":NODE_NAMES,"edge_names":EDGE_NAMES,"tab_dim":TAB_DIM,"real_training_actions":0,
        "hashes":{k:sha(root/k) for k in files}})
    models=load(root,trusted=True);feats=list(zip(d["tab"],d["nodes"],d["edges"],d["mask"]))
    preds={"bound":d["lower"]}
    for k,m in models.items():preds[k]=np.concatenate([m(feats[i:i+128]) for i in range(0,len(feats),128)])
    if any(not np.isfinite(v).all() for v in preds.values()):raise RuntimeError("nonfinite predictions")
    metrics={k:{"validation_pairwise":score_groups(d,p,va),"test_pairwise":score_groups(d,p,te)} for k,p in preds.items()}
    print("SCALE_RANK "+json.dumps(metrics),flush=True)
    validation=[r for i in range(16,20) for r in run_family(i,models,"validation")]
    selected,admission_scores=admission(validation);print("SCALE_ADMISSION "+json.dumps({"selected":selected,"scores":admission_scores}),flush=True)
    test=[r for i in range(20,26) for r in run_family(i,models,"test",selected)]
    dump(root/"benchmark.json",validation+test)
    agg={}
    for n in (16,24,32):
        for seconds in (.25,1.):
            for method in sorted({r["method"] for r in test}):
                rs=[r for r in test if r["rooms"]==n and r["budget_s"]==seconds and r["method"]==method]
                if not rs:continue
                first=[r["first_feasible_s"] for r in rs if r.get("first_feasible_s") is not None]
                agg[f"{n}:{seconds}:{method}"]={"runs":len(rs),"hv":float(np.mean([r["hv"] for r in rs])),"feasible":sum(r["certified_designs"]>0 for r in rs),
                    "mean_first_s":float(np.mean(first)) if first else None,"mean_search_s":float(np.mean([r["search_s"] for r in rs])),
                    "rank_calls":sum(r.get("rank_calls",0) for r in rs),"mean_ai_s":float(np.mean([r.get("feature_s",0)+r.get("inference_s",0) for r in rs])),
                    "complete":sum(r.get("complete_finite_search",False) for r in rs)}
    totals=Counter()
    for r in families:totals.update(r["teacher"])
    counts={s:{"families":len(set(d["family"][ix])),"actions":len(ix),"groups":len(set(d["group"][ix]))} for s,ix in (("train",tr),("validation",va),("test",te))}
    report={"version":VERSION,"counts":counts,"real_training_actions":0,"teacher":dict(totals),"training_pairs":len(ps),"dataset_s":dataset_s,"training_s":training_s,
            "metrics":metrics,"adaptive_selected":selected,"admission":admission_scores,"runs":len(validation+test),"test_runs":len(test),
            "certified_designs":sum(r["certified_designs"] for r in validation+test),"aggregate":agg,
            "scope":"synthetic finite candidate research; bounded observed teacher labels; no real ship or continuous-policy claim"}
    dump(root/"report.json",report);print("SCALE_REPORT "+json.dumps(report,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",default="results/polygon-scale");main(p.parse_args().output)
