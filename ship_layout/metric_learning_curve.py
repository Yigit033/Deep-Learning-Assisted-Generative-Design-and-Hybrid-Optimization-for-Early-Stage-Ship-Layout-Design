"""V3 learning curves with nested geometry groups and mandatory development audit."""
import argparse,hashlib,json,math,statistics
from pathlib import Path
from collections import defaultdict,Counter
from random import Random
from time import perf_counter
from .suite import canonical_hash
from .dataset import audit_labels
from .metric_dataset import FEATURE_VERSION as LEGACY_VERSION
from .metric_dataset_v3 import VERSION
from .engineering_feature_audit import encode_split
from .engineering_features import FEATURE_NAMES,FEATURE_VERSION,GRAPH_VERSION,pyg_data
from .metric_training import pairwise_training
from .metric_rank_learning import grouped,ordered_pairs,group_loss,predict
from .ml_baseline import ranking_metrics,decision_metrics,classification_metrics
from .model import parse_scenario
from .metrics import reference_point
from .tabular_features import heuristic

SOURCE="0388a7445a4fcaff45d641b92d1e06c4a5e8a8a7"
CURVE_VERSION="metric-v3-curve-v1"
SEEDS=(7,19,31)
FRACTIONS=(.25,.5,.75,1.)
MODES=("pairwise","graph","no_edges","tabular")
EPOCHS=30

def load(root,*,expected_source=SOURCE,expected_version=VERSION):
    root=Path(root)
    m=json.loads((root/"manifest.json").read_text());r=json.loads((root/"readiness.json").read_text())
    h=m["content_sha256"]
    if (m["source_commit"]!=expected_source or m["generator_version"]!=expected_version or m["feature_version"]!=LEGACY_VERSION
        or canonical_hash({k:v for k,v in m.items() if k not in ("source_commit","python","content_sha256")})!=h
        or r["dataset_sha256"]!=h or r["real_data_ready"] or m["counts"]["scenarios"]!=144):
        raise ValueError("V3 provenance mismatch")
    if not all(r[k] and m["quality"][k] for k in ("ranking_ready","classification_ready")):
        raise ValueError("V3 training blocked by quality gates")
    cp=r["cp_challenge"]
    if cp["confirmed_positives"]<4 or cp["certified_negatives"]<4 or cp["sampled"]!=24:
        raise ValueError("V3 CP challenge insufficient")
    data={}
    for split in ("train","validation"):
        sub={}
        for kind in ("cases","groups"):
            name=f"{split}.{kind}.jsonl";raw=(root/name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=m["file_sha256"][name]:raise ValueError("input hash mismatch")
            sub[kind]=[json.loads(x) for x in raw.splitlines()]
            if any(x["split"]!=split for x in sub[kind]):raise ValueError("split mismatch")
        audit_labels(sub["cases"],sub["groups"])
        data[split]=sub
    for k in ("family_id","template_group"):
        if {x[k] for x in data["train"]["cases"]}&{x[k] for x in data["validation"]["cases"]}:raise ValueError("split leakage")
    return m,data

def records(data,out):
    rows={};hashes={};counts={}
    for split in ("train","validation"):
        sub=data[split];encoded,n,t=encode_split(sub)
        if n!=len(encoded) or t!=n or n==0:raise RuntimeError("feature audit incomplete")
        p=out/(split+".features.jsonl")
        with p.open("w",encoding="utf-8") as f:
            for row in encoded:f.write(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
        hashes[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
        key=lambda s,a:(s,canonical_hash(a))
        by={key(x["state_id"],x["action"]):x for x in encoded}
        if len(by)!=n:raise ValueError("duplicate feature key")
        cases={r["scenario"]["id"]:r for r in sub["cases"]}
        refs={k:reference_point(parse_scenario(r["scenario"])) for k,r in cases.items()}
        rr=[]
        for g in sub["groups"]:
            case=cases[g["scenario_id"]];ref=refs[g["scenario_id"]]
            for a in g["actions"]:
                x=by.pop(key(g["state_id"],a["action"]));l=a["label"]
                if x["scenario_id"]!=g["scenario_id"] or x["x"][:26]!=a["features"] or x["graph"]["tabular"]!=x["x"]:
                    raise ValueError("feature join mismatch")
                rr.append({"group":g["state_id"],"family":g["family_id"],"scenario":g["scenario_id"],
                           "component":case["template_group"],"profile":case["profile"],"x":x["x"],"graph":x["graph"],
                           "outcome":l["outcome"],"cost":l["cost_numerator"]/(ref[0]*ref[1]) if l["outcome"]=="FOUND" else None})
        if by:raise ValueError("unmatched features")
        rows[split]=rr;counts[split]=n
        print(f"CURVE_FEATURES {split} {n}",flush=True)
    return rows,hashes,counts

def nested(records,seed):
    """One shuffled component order per replicate, no label-based selection."""
    components=sorted({r["component"] for r in records})
    Random(seed).shuffle(components)
    return [(f,tuple(components[:math.ceil(f*len(components))])) for f in FRACTIONS]

def train_pairwise(tr,va):
    import numpy as np
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    x=np.asarray([r["x"] for r in tr]);sc=StandardScaler().fit(x)
    d,y,w=pairwise_training(sc.transform(x),tr)
    model=LogisticRegression(C=1,fit_intercept=False,max_iter=1000).fit(d,y,sample_weight=w)
    scores=model.decision_function(sc.transform([r["x"] for r in va]))
    # Affine transformation folded into one linear score; no pickle needed for deployment.
    coef=model.coef_[0]/sc.scale_;bias=-float(coef@sc.mean_)
    if not np.allclose(np.asarray([r["x"] for r in va])@coef+bias,scores):raise RuntimeError("linear export mismatch")
    return scores,{"coef":coef.tolist(),"bias":bias}

def train_neural(tr,va,mode,seed):
    import torch
    from torch.nn import functional as F
    from torch_geometric.data import Batch
    from .metric_graph_model import MetricGNN
    torch.manual_seed(seed)
    graphs={id(r):pyg_data(r["graph"]) for r in tr}
    def stats(xs):
        x=torch.cat(xs);return x.mean(0),x.std(0,unbiased=False).clamp_min(1e-6)
    tg=list(graphs.values())
    tm,ts=stats([g.tabular for g in tg]);nm,ns=stats([g.x for g in tg]);em,es=stats([g.edge_attr for g in tg if len(g.edge_attr)])
    model=MetricGNN(mode,tm,ts,nm,ns,em,es);opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
    groups=grouped(tr);steps=0
    for epoch in range(EPOCHS):
        model.train();order=list(range(len(groups)));Random(seed+104729*epoch).shuffle(order)
        for i in range(0,len(order),16):
            rr=[r for j in order[i:i+16] for r in groups[j]]
            b=Batch.from_data_list([graphs[id(r)] for r in rr])
            found=torch.tensor([r["cost"] is not None for r in rr],dtype=torch.bool)
            known=torch.tensor([r["outcome"]!="UNKNOWN_BUDGET" for r in rr],dtype=torch.bool)
            y=torch.tensor([r["cost"] or 0. for r in rr],dtype=torch.float32)
            opt.zero_grad();c,l=model(b);loss=c.sum()*0+l.sum()*0
            if found.any():loss=loss+4*F.smooth_l1_loss(c[found],y[found],beta=.1)
            if known.any():loss=loss+F.binary_cross_entropy_with_logits(l[known],found[known].float())
            cp,fp=ordered_pairs(rr);loss=loss+group_loss(c,cp)+.5*group_loss(c,fp)
            if not torch.isfinite(loss):raise RuntimeError("nonfinite loss")
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step();steps+=1
    c,p=predict(model,va)
    return model,c,p,steps

def run(root,out,*,expected_source=SOURCE,expected_version=VERSION):
    import torch
    from .metric_graph_model import MetricGNN
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    m,data=load(root,expected_source=expected_source,expected_version=expected_version);out.mkdir(parents=True,exist_ok=True)
    rr,hashes,counts=records(data,out);tr,va=rr["train"],rr["validation"]
    for split in rr:
        if len(rr[split])!=m["split_counts"][split]["actions"]:raise ValueError("action count mismatch")
    protocol={"version":CURVE_VERSION,"dataset_hash":m["content_sha256"],"source_commit":expected_source,"generator_version":expected_version,"feature_hashes":hashes,
              "feature_version":FEATURE_VERSION,"graph_version":GRAPH_VERSION,"feature_names":list(FEATURE_NAMES),
              "seeds":list(SEEDS),"fractions":list(FRACTIONS),"modes":list(MODES),"epochs":EPOCHS,
              "group_batch":16,"checkpoint_seed":7,"training_budget":"fixed epochs; optimizer updates vary with data quantity"}
    ph=canonical_hash(protocol);rows=[];checkpoints={}
    base=[heuristic(r["x"][:26]) for r in va]
    for seed in SEEDS:
        for fraction,components in nested(tr,seed):
            sub=[r for r in tr if r["component"] in components]
            cp,fp=ordered_pairs(sub)
            if not cp or not fp:raise RuntimeError("insufficient supervision in predetermined subset")
            for mode in MODES:
                start=perf_counter();steps=None;classification=None
                if mode=="pairwise":
                    scores,state=train_pairwise(sub,va)
                    if seed==7 and fraction==1:
                        p=out/"pairwise.json";p.write_text(json.dumps({"protocol_sha256":ph,"state":state},allow_nan=False)+"\n")
                        checkpoints[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
                else:
                    model,scores,probs,steps=train_neural(sub,va,mode,seed)
                    classification=classification_metrics(va,probs)
                    if seed==7 and fraction==1:
                        p=out/(mode+".pt");torch.save({"protocol_sha256":ph,"mode":mode,"state_dict":model.state_dict()},p)
                        state=torch.load(p,weights_only=True,map_location="cpu")["state_dict"]
                        copy=MetricGNN(mode,*(state[k] for k in ("tm","ts","nm","ns","em","es")));copy.load_state_dict(state,strict=True)
                        c,pred=predict(copy,va)
                        if not torch.allclose(torch.tensor(c),torch.tensor(scores)) or not torch.allclose(torch.tensor(pred),torch.tensor(probs)):
                            raise RuntimeError("checkpoint replay mismatch")
                        checkpoints[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
                row={"mode":mode,"seed":seed,"fraction":fraction,"components":list(components),"actions":len(sub),
                     "groups":len(grouped(sub)),"outcomes":dict(Counter(r["outcome"] for r in sub)),
                     "strict_pairs":sum(map(len,cp)),"negative_pairs":sum(map(len,fp)),"optimizer_steps":steps,
                     "ranking":ranking_metrics(va,scores),"decision":decision_metrics(va,scores),"classification":classification,
                     "training_s":perf_counter()-start}
                rows.append(row);print("CURVE_RUN "+json.dumps({k:v for k,v in row.items() if k!="components"},allow_nan=False),flush=True)
    summary=[]
    for mode in MODES:
        for f in FRACTIONS:
            rs=[r for r in rows if r["mode"]==mode and r["fraction"]==f]
            vv=[r["ranking"]["family_macro_pairwise"] for r in rs]
            summary.append({"mode":mode,"fraction":f,"actions_mean":statistics.mean(r["actions"] for r in rs),
                            "components":len(rs[0]["components"]),"pairwise_mean":statistics.mean(vv),"pairwise_sd":statistics.stdev(vv),
                            "regret_mean":statistics.mean(r["ranking"]["relative_regret"] for r in rs),
                            "found_selection_mean":statistics.mean(r["decision"]["FOUND"] for r in rs)})
    report={"protocol":protocol,"protocol_sha256":ph,"counts":counts,"feature_parity_actions":sum(counts.values()),
            "graph_tensor_actions":sum(counts.values()),"validation_geometry_components":len({r["component"] for r in va}),
            "heuristic":ranking_metrics(va,base),"runs":rows,"summary":summary,"checkpoints":checkpoints,
            "holdout_files_read":False,"real_vessel_training_actions":0,"online_benchmark_performed":False,
            "limitations":"Fixed epochs, not fixed updates; full-data pairwise replicate identical, neural seeds vary. Development only, no cross-version independence claim, no real geometry. Ranking gain does not establish optimization speed."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("CURVE_SUMMARY "+json.dumps({k:v for k,v in report.items() if k not in ("runs","protocol")},allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/metric-v3"))
    p.add_argument("--output",type=Path,default=Path("results/metric-learning-curve"))
    a=p.parse_args();run(a.dataset,a.output)
if __name__=="__main__":main()
