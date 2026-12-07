"""P6.5a: frozen engineering-aware development training; no held-out or real labels."""
import argparse
from collections import defaultdict
from itertools import combinations
import hashlib
import json
from pathlib import Path
from statistics import mean,stdev
from time import perf_counter
from .engineering_feature_audit import load,FROZEN_SOURCE,FROZEN_HASH
from .engineering_features import FEATURE_NAMES,FEATURE_VERSION,GRAPH_VERSION,NODE_DIM,EDGE_DIM,pyg_data
from .ml_baseline import ranking_metrics,classification_metrics,decision_metrics
from .tabular_features import heuristic
from .model import parse_scenario
from .metrics import reference_point
from .suite import canonical_hash

SEEDS=(7,19,31)
EPOCHS=30
FEATURE_HASHES={"train.features.jsonl":"a57de463e0561fd86d7304538db0fff4897a41d936f18b500d4dee8c38bd328c",
                "validation.features.jsonl":"0fc3b8f794dfd7d65bd1ba38eb1f104c5b6b69d3f9933ff6c7e89bbd43e7d4fa"}

def read_records(root,features):
    m,ready,data=load(root,FROZEN_SOURCE,require_ready=True)
    report=json.loads((features/"report.json").read_text())
    if (report["dataset_sha256"]!=FROZEN_HASH or report["feature_version"]!=FEATURE_VERSION
        or report["graph_version"]!=GRAPH_VERSION or report["feature_names"]!=list(FEATURE_NAMES)
        or report["file_sha256"]!=FEATURE_HASHES or report["online_parity_actions"]!=1329
        or report["graph_tensor_actions"]!=1329 or report["holdout_files_read"] or report["labels_in_export"]):
        raise ValueError("feature audit provenance mismatch")
    result={}
    for split in ("train","validation"):
        name=split+".features.jsonl";raw=(features/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=FEATURE_HASHES[name]:raise ValueError("feature hash mismatch")
        key=lambda s,a:(s,canonical_hash(a))
        rows={}
        for x in map(json.loads,raw.splitlines()):
            k=key(x["state_id"],x["action"])
            if k in rows:raise ValueError("duplicate feature key")
            rows[k]=x
        refs={r["scenario"]["id"]:reference_point(parse_scenario(r["scenario"])) for r in data[split]["cases"]}
        records=[]
        for g in data[split]["groups"]:
            ref=refs[g["scenario_id"]]
            for a in g["actions"]:
                x=rows.pop(key(g["state_id"],a["action"]))
                if x["scenario_id"]!=g["scenario_id"] or x["x"][:26]!=a["features"] or x["graph"]["tabular"]!=x["x"]:
                    raise ValueError("feature/label join mismatch")
                l=a["label"];cost=l["cost_numerator"]/(ref[0]*ref[1]) if l["outcome"]=="FOUND" else None
                records.append({"group":g["state_id"],"family":g["family_id"],"scenario":g["scenario_id"],
                                "x":x["x"],"graph":x["graph"],"cost":cost,"outcome":l["outcome"]})
        if rows:raise ValueError("unmatched features")
        result[split]=records
    if [len(result[k]) for k in ("train","validation")]!=[1082,247]:raise ValueError("wrong frozen counts")
    return result

def pairwise_training(x,records):
    """Within-state strict FOUND pairs, each state contributes equal total weight."""
    import numpy as np
    groups=defaultdict(list)
    for i,r in enumerate(records):
        if r["cost"] is not None:groups[r["group"]].append(i)
    dx=[];y=[];w=[]
    for g in groups.values():
        pairs=[(a,b) for a,b in combinations(g,2) if records[a]["cost"]!=records[b]["cost"]]
        for a,b in pairs:
            d=x[a]-x[b];label=int(records[a]["cost"]>records[b]["cost"])
            dx.extend([d,-d]);y.extend([label,1-label]);w.extend([1/(2*len(pairs))]*2)
    if not dx:raise ValueError("no strict training pairs")
    return np.asarray(dx),np.asarray(y),np.asarray(w)

def train_tabular(tr,va,out):
    import numpy as np
    import joblib
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import Ridge,LogisticRegression
    from xgboost import XGBRegressor,XGBClassifier
    x=np.array([r["x"] for r in tr]);v=np.array([r["x"] for r in va])
    found=np.array([r["cost"] is not None for r in tr]);known=np.array([r["outcome"]!="UNKNOWN_BUDGET" for r in tr])
    y=np.array([r["cost"] for r in tr if r["cost"] is not None])
    z=found[known].astype(int)
    rank={"uniform":ranking_metrics(va,[0]*len(va)),"heuristic":ranking_metrics(va,[heuristic(r["x"][:26]) for r in va])}
    clf={"prior":classification_metrics(va,[float(z.mean())]*len(va)),
         "empty_domain_rule":classification_metrics(va,[float(r["x"][24]==0) for r in va])}
    models={};pred={};class_models={};prob={}
    for n in (26,44):
        for name,model in (("ridge",make_pipeline(StandardScaler(),Ridge(alpha=10))),
                           ("xgb",XGBRegressor(n_estimators=120,max_depth=3,learning_rate=.05,n_jobs=1,random_state=7))):
            k=f"{name}_{n}";model.fit(x[found,:n],y);p=model.predict(v[:,:n])
            rank[k]=ranking_metrics(va,p);models[k]=(n,model);pred[k]=p
        for name,model in (("logistic",make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=1000))),
                           ("xgb",XGBClassifier(n_estimators=120,max_depth=3,learning_rate=.05,n_jobs=1,random_state=7,eval_metric="logloss"))):
            k=f"{name}_{n}";model.fit(x[known,:n],z);p=model.predict_proba(v[:,:n])[:,1]
            clf[k]=classification_metrics(va,p);class_models[k]=(n,model);prob[k]=p
    # Pairwise scores are ordinal, not calibrated cost; evaluate ranking separately.
    scaler=StandardScaler().fit(x)
    dx,yy,ww=pairwise_training(scaler.transform(x),tr)
    pair=LogisticRegression(C=1,fit_intercept=False,max_iter=1000).fit(dx,yy,sample_weight=ww)
    rank["pairwise_44"]=ranking_metrics(va,pair.decision_function(scaler.transform(v)))
    r=min(models,key=lambda k:(-rank[k]["family_macro_pairwise"],rank[k]["relative_regret"],k))
    c=min(class_models,key=lambda k:(-clf[k]["average_precision"],clf[k]["brier"],k))
    bundle={"dataset_hash":FROZEN_HASH,"feature_version":FEATURE_VERSION,"feature_names":list(FEATURE_NAMES),
            "regressor":models[r][1],"regressor_dim":models[r][0],"classifier":class_models[c][1],"classifier_dim":class_models[c][0],
            "pairwise":pair,"pairwise_scaler":scaler,"selection":{"regressor":r,"classifier":c}}
    path=out/"metric-ml.joblib";joblib.dump(bundle,path)
    restored=joblib.load(path)
    if not np.allclose(restored["regressor"].predict(v[:,:bundle["regressor_dim"]]),pred[r]) or not np.allclose(restored["classifier"].predict_proba(v[:,:bundle["classifier_dim"]])[:,1],prob[c]):raise RuntimeError("ML roundtrip failed")
    combined=prob[c]*np.clip(pred[r],0,2)+(1-prob[c])*2
    return {"ranking":rank,"classification":clf,"selection":bundle["selection"],
            "decision":{"heuristic":decision_metrics(va,[heuristic(r["x"][:26]) for r in va]),"learned":decision_metrics(va,combined)},
            "strict_pair_training_examples":len(yy),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}

def train_graph(tr,va,out):
    import torch
    from torch import nn
    from torch.nn import functional as F
    from torch_geometric.nn import GINEConv,global_mean_pool
    from torch_geometric.loader import DataLoader
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    def graphs(records):
        result=[]
        for r in records:
            g=pyg_data(r["graph"]);g.cost=torch.tensor([r["cost"] or 0.])
            g.found=torch.tensor([r["cost"] is not None]);g.known=torch.tensor([r["outcome"]!="UNKNOWN_BUDGET"])
            result.append(g)
        return result
    train,valid=graphs(tr),graphs(va)
    def stats(xs):
        x=torch.cat(xs);return x.mean(0),x.std(0,unbiased=False).clamp_min(1e-6)
    tm,ts=stats([g.tabular for g in train]);nm,ns=stats([g.x for g in train])
    em,es=stats([g.edge_attr for g in train if len(g.edge_attr)])
    class Net(nn.Module):
        def __init__(self,mode):
            super().__init__();self.mode=mode
            for k,v in (("tm",tm),("ts",ts),("nm",nm),("ns",ns),("em",em),("es",es)):self.register_buffer(k,v.clone())
            self.tab=nn.Sequential(nn.Linear(44,32),nn.ReLU(),nn.Linear(32,32),nn.ReLU())
            self.node=nn.Linear(NODE_DIM,32)
            self.convs=nn.ModuleList([GINEConv(nn.Sequential(nn.Linear(32,32),nn.ReLU(),nn.Linear(32,32)),edge_dim=EDGE_DIM) for _ in range(2)])
            self.norms=nn.ModuleList([nn.LayerNorm(32) for _ in range(2)])
            self.head=nn.Linear(32 if mode=="tabular" else 96,2)
        def forward(self,b):
            t=self.tab((b.tabular-self.tm)/self.ts)
            if self.mode!="tabular":
                h=self.node((b.x-self.nm)/self.ns)
                e=b.edge_index if self.mode=="graph" else b.edge_index[:,:0]
                a=(b.edge_attr-self.em)/self.es if self.mode=="graph" else b.edge_attr[:0]
                for conv,norm in zip(self.convs,self.norms):h=norm(h+F.relu(conv(h,e,a)))
                t=torch.cat([t,global_mean_pool(h,b.batch),h[b.target_mask]],dim=1)
            y=self.head(t);return 2*torch.sigmoid(y[:,0]),y[:,1]
    def predict(model):
        model.eval();c=[];p=[]
        with torch.no_grad():
            for b in DataLoader(valid,batch_size=64):
                cc,ll=model(b);c.extend(cc.tolist());p.extend(torch.sigmoid(ll).tolist())
        return c,p
    rows=[]
    for mode in ("graph","no_edges","tabular"):
        for seed in SEEDS:
            torch.manual_seed(seed);model=Net(mode);opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
            loader=DataLoader(train,batch_size=64,shuffle=True,generator=torch.Generator().manual_seed(seed))
            start=perf_counter();history=[]
            for _ in range(EPOCHS):
                model.train();total=0.
                for b in loader:
                    opt.zero_grad();cost,logits=model(b);loss=cost.sum()*0+logits.sum()*0
                    if b.found.any():loss=loss+4*F.smooth_l1_loss(cost[b.found],b.cost[b.found],beta=.1)
                    if b.known.any():loss=loss+F.binary_cross_entropy_with_logits(logits[b.known],b.found[b.known].float())
                    if not torch.isfinite(loss):raise RuntimeError("nonfinite loss")
                    loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step()
                    total+=loss.item()*b.num_graphs
                history.append(total/len(train))
            c,p=predict(model);row={"mode":mode,"seed":seed,"ranking":ranking_metrics(va,c),"classification":classification_metrics(va,p),
                 "decision":decision_metrics(va,[a*b+(1-b)*2 for a,b in zip(c,p)]),"training_s":perf_counter()-start,"loss_first":history[0],"loss_last":history[-1]}
            if mode=="graph" and seed==7:
                path=out/"metric-gnn.pt";torch.save({"state_dict":model.state_dict(),"mode":mode,"seed":seed,"graph_version":GRAPH_VERSION,"feature_version":FEATURE_VERSION,"dataset_hash":FROZEN_HASH,"feature_names":list(FEATURE_NAMES)},path)
                copy=Net(mode);copy.load_state_dict(torch.load(path,weights_only=True,map_location="cpu")["state_dict"])
                cc,pp=predict(copy)
                if not torch.allclose(torch.tensor(c),torch.tensor(cc)) or not torch.allclose(torch.tensor(p),torch.tensor(pp)):raise RuntimeError("GNN checkpoint roundtrip failed")
            rows.append(row);print("METRIC_GNN_RUN "+json.dumps(row,allow_nan=False),flush=True)
    summary={}
    for mode in ("graph","no_edges","tabular"):
        rs=[r for r in rows if r["mode"]==mode]
        summary[mode]={k:{"mean":mean(v),"sd":stdev(v),"values":v} for k,v in (
            ("family_macro_pairwise",[r["ranking"]["family_macro_pairwise"] for r in rs]),
            ("average_precision",[r["classification"]["average_precision"] for r in rs]),
            ("observed_found_selection",[r["decision"]["FOUND"] for r in rs]))}
    return {"runs":rows,"summary":summary,"checkpoint_sha256":hashlib.sha256((out/"metric-gnn.pt").read_bytes()).hexdigest()}

def run(root,features,out):
    import numpy as np
    from importlib.metadata import version
    data=read_records(root,features);tr,va=data["train"],data["validation"]
    out.mkdir(parents=True,exist_ok=True)
    ml=train_tabular(tr,va,out)
    print("METRIC_ML "+json.dumps(ml,allow_nan=False),flush=True)
    gnn=train_graph(tr,va,out)
    report={"schema_version":"0.24","dataset_hash":FROZEN_HASH,"feature_version":FEATURE_VERSION,"graph_version":GRAPH_VERSION,
            "train_actions":len(tr),"validation_actions":len(va),"seeds":list(SEEDS),"epochs":EPOCHS,
            "ml":ml,"gnn":gnn,"versions":{k:version(k) for k in ("torch","torch-geometric","scikit-learn","xgboost","numpy")},
            "holdout_files_read":False,"real_vessel_training_actions":0,"online_benchmark_performed":False,
            "limitations":"Synthetic development only; small correlated groups, validation-selected ML, fixed GNN checkpoint seed 7. Conditional ranking is not end-to-end improvement. Pairwise scores not calibrated for combined decision. Online adapters and independent blind evaluation next."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("METRIC_TRAINING_SUMMARY "+json.dumps({k:report[k] for k in ("train_actions","validation_actions","real_vessel_training_actions")}|{"ml":ml,"gnn":gnn["summary"]},allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,required=True);p.add_argument("--features",type=Path,required=True)
    p.add_argument("--output",type=Path,default=Path("results/metric-training"))
    a=p.parse_args();run(a.dataset,a.features,a.output)
if __name__=="__main__":main()
