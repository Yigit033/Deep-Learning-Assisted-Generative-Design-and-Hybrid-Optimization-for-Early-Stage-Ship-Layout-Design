"""Reproducible polygon learning pilot. No real data or legacy checkpoints admitted."""
import argparse, hashlib, json, random
from pathlib import Path
from itertools import combinations
from time import perf_counter
import numpy as np
import torch
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor
from .polygon_features import VERSION,NODE_NAMES,EDGE_NAMES,TAB_DIM,Encoder
from .polygon_dataset import build,family
from .polygon_gnn import PolygonGNN
from .polygon_search import search,hv
from .advanced_polygon import Compiled,exact_front,nsga2

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(path,obj):path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def tensors(f):
    t,n,e,m=zip(*f)
    return tuple(torch.from_numpy(np.stack(x)) for x in (n,e,m,t))
def graph_predict(model,features):
    with torch.inference_mode():return model(*tensors(features)).numpy()
def score_groups(d,p,indices):
    # Family macro pairwise accuracy: ties in truth excluded, prediction ties get half credit.
    fam=[]
    for k in sorted(set(d["family"][indices])):
        hit=total=0
        ix=indices[d["family"][indices]==k]
        for g in sorted(set(d["group"][ix])):
            ids=ix[d["group"][ix]==g]
            for a,b in combinations(ids,2):
                dy=float(d["target"][a]-d["target"][b]);dp=float(p[a]-p[b])
                if abs(dy)<=1e-7:continue
                total+=1;hit+=.5 if abs(dp)<=1e-8 else float(dy*dp>0)
        if total:fam.append(hit/total)
    if not fam:raise RuntimeError("no informative split")
    return float(np.mean(fam))
def train_graph(d,train,mode,seed=7):
    torch.manual_seed(seed);model=PolygonGNN(mode);opt=torch.optim.AdamW(model.parameters(),lr=.003,weight_decay=.001)
    rng=np.random.default_rng(seed);model.train()
    for _ in range(24):
        for idx in np.array_split(rng.permutation(train),max(1,(len(train)+127)//128)):
            t,n,e,m=(torch.from_numpy(d[k][idx]) for k in ("tab","nodes","edges","mask"))
            y=torch.from_numpy(d["target"][idx]);pred=model(n,e,m,t)
            loss=torch.nn.functional.smooth_l1_loss(pred,y)
            opt.zero_grad();loss.backward();opt.step()
    return model.eval()
def load(root):
    r=json.loads((root/"manifest.json").read_text())
    if r["version"]!=VERSION or r["node_names"]!=list(NODE_NAMES) or r["edge_names"]!=list(EDGE_NAMES) or r["tab_dim"]!=TAB_DIM:raise ValueError("model contract mismatch")
    if r["real_training_actions"]!=0:raise ValueError("unexpected source")
    expected={"ridge.json","xgboost.json","graph.pt","no_edges.pt","dataset.npz"}
    if set(r["hashes"])!=expected or any(sha(root/k)!=v for k,v in r["hashes"].items()):raise ValueError("artifact hash mismatch")
    row=json.loads((root/"ridge.json").read_text());coef=np.array(row["coef"]);bias=row["bias"]
    if coef.shape!=(TAB_DIM,) or not np.isfinite(coef).all() or not np.isfinite(bias):raise ValueError("ridge contract")
    xgb=XGBRegressor(n_jobs=1);xgb.load_model(root/"xgboost.json")
    models={"ridge":lambda f:np.stack([x[0] for x in f])@coef+bias,"xgboost":lambda f:xgb.predict(np.stack([x[0] for x in f]))}
    for mode in ("graph","no_edges"):
        model=PolygonGNN(mode);cp=torch.load(root/(mode+".pt"),map_location="cpu",weights_only=True)
        if cp["version"]!=VERSION or cp["mode"]!=mode:raise ValueError("checkpoint mismatch")
        model.load_state_dict(cp["state_dict"],strict=True);model.eval()
        if not all(torch.isfinite(v).all() for v in model.state_dict().values()):raise ValueError("nonfinite model")
        models[mode]=lambda f,m=model:graph_predict(m,f)
    return models
def main(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=False);torch.set_num_threads(1);torch.manual_seed(7)
    t=perf_counter();d,projects,families=build();data_s=perf_counter()-t
    np.savez_compressed(output/"dataset.npz",**d);dump(output/"families.json",families)
    tr=np.flatnonzero(d["split"]=="train");va=np.flatnonzero(d["split"]=="validation");te=np.flatnonzero(d["split"]=="test")
    assert not (set(d["family"][tr])&set(d["family"][va]) or set(d["family"][tr])&set(d["family"][te]) or set(d["family"][va])&set(d["family"][te]))
    t=perf_counter()
    ridge=Ridge(alpha=1.).fit(d["tab"][tr],d["target"][tr])
    dump(output/"ridge.json",{"coef":ridge.coef_.tolist(),"bias":float(ridge.intercept_)})
    xgb=XGBRegressor(n_estimators=100,max_depth=4,learning_rate=.07,subsample=.9,colsample_bytree=.9,random_state=7,n_jobs=1)
    xgb.fit(d["tab"][tr],d["target"][tr]);xgb.save_model(output/"xgboost.json")
    for mode in ("graph","no_edges"):
        m=train_graph(d,tr,mode);torch.save({"version":VERSION,"mode":mode,"state_dict":m.state_dict()},output/(mode+".pt"))
    train_s=perf_counter()-t
    dump(output/"manifest.json",{"version":VERSION,"node_names":NODE_NAMES,"edge_names":EDGE_NAMES,"tab_dim":TAB_DIM,"real_training_actions":0,
        "hashes":{k:sha(output/k) for k in ("ridge.json","xgboost.json","graph.pt","no_edges.pt","dataset.npz")}})
    models=load(output);feats=list(zip(d["tab"],d["nodes"],d["edges"],d["mask"]))
    predictions={"bound":d["tab"][:,-2]}
    for k,m in models.items():predictions[k]=np.concatenate([np.asarray(m(feats[i:i+128])) for i in range(0,len(feats),128)])
    if any(not np.isfinite(v).all() for v in predictions.values()):raise RuntimeError("nonfinite predictions")
    metrics={k:{"validation_pairwise":score_groups(d,p,va),"test_pairwise":score_groups(d,p,te),
                "test_mae":float(np.mean(np.abs(p[te]-d["target"][te])))} for k,p in predictions.items()}
    # Predeclared methods all reported; no test-based selection or tuning.
    selected=max(models,key=lambda k:metrics[k]["validation_pairwise"])
    rows=[]
    for i in [*range(22,28),100,101]:
        p=projects[i] if i<28 else family(i,n=6 if i==100 else 8)
        t=perf_counter();c=Compiled(p);enc=Encoder(c);compile_s=perf_counter()-t
        for seconds in (.15,.5):
            for seed in (7,19):
                for name in ("bound","ridge","xgboost","graph","no_edges"):
                    r=search(c,enc,models.get(name),seconds=seconds,seed=seed)
                    rows.append({"family":i,"rooms":enc.n,"scope":"test" if i<28 else "size_challenge","method":name,"budget_s":seconds,"seed":seed,"compile_s":compile_s,**r})
        # CP-SAT and reference NSGA-II are separate cooperative-budget comparators;
        # returned archive timing is not the strict incumbent deadline of the shared DFS.
        for name in ("cp_sat","reference_nsga2"):
            t=perf_counter();front,meta=exact_front(c,"cp_sat",.5) if name=="cp_sat" else nsga2(c,seconds=.5,seed=7)
            elapsed=perf_counter()-t
            for g in front.values():c.certify(g)
            rows.append({"family":i,"rooms":enc.n,"scope":"test" if i<28 else "size_challenge","method":name,"budget_s":.5,"seed":7,
                "compile_s":compile_s,"search_s":elapsed,"hv":hv(enc,front),"front":[list(q) for q in sorted(front)],"certified_designs":len(front),"external_comparator":True,"meta":meta})
        c.p.road.route.cache_clear()
    dump(output/"benchmark.json",rows)
    aggregate={}
    for seconds in (.15,.5):
        for name in ("bound","ridge","xgboost","graph","no_edges","cp_sat","reference_nsga2"):
            rs=[r for r in rows if r["budget_s"]==seconds and r["method"]==name and r["scope"]=="test"]
            if rs:aggregate[f"{seconds}:{name}"]={"runs":len(rs),"mean_hv":float(np.mean([r["hv"] for r in rs])),
                "feasible_runs":sum(r["certified_designs"]>0 for r in rs),"mean_search_s":float(np.mean([r["search_s"] for r in rs])),
                "rank_calls":sum(r.get("rank_calls",0) for r in rs),"mean_feature_s":float(np.mean([r.get("feature_s",0) for r in rs])),
                "mean_inference_s":float(np.mean([r.get("inference_s",0) for r in rs]))}
    counts={s:{"families":len(set(d["family"][d["split"]==s])),"actions":int(sum(d["split"]==s)),"groups":len(set(d["group"][d["split"]==s]))} for s in ("train","validation","test")}
    report={"version":VERSION,"counts":counts,"real_training_actions":0,"dataset_s":data_s,"training_s":train_s,
        "node_features":len(NODE_NAMES),"edge_features":len(EDGE_NAMES),"tabular_features":TAB_DIM,"metrics":metrics,
        "validation_selected":selected,"benchmark_runs":len(rows),"certified_designs":sum(r["certified_designs"] for r in rows),"aggregate":aggregate,
        "size_challenge":[r for r in rows if r["scope"]=="size_challenge" and r["budget_s"]==.5 and r["seed"]==7],
        "scope":"synthetic finite candidates; no real ship or continuous-learning claim; single training seed; development pilot"}
    dump(output/"report.json",report);print("POLYGON_AI "+json.dumps({k:v for k,v in report.items() if k!="size_challenge"},allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",default="results/polygon-learning");main(p.parse_args().output)
