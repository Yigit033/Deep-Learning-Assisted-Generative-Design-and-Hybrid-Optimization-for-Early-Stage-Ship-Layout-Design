"""Fit fixed development ranking models; verify offline/online features and replay."""
import json,hashlib,statistics,argparse
from pathlib import Path
from random import Random
from collections import defaultdict
from .network_data import build,VERSION as DATA_VERSION
from .network_features import VERSION,NAMES,NODE_DIM,EDGE_DIM,tensor,NetworkEncoder
from .concept_project import compile_project
from .learning_data import decode_placement
from .tabular_features import FeatureContext,IncrementalFeatureContext
from .metric_training import pairwise_training
from .metric_rank_learning import group_loss,ordered_pairs
from .ml_baseline import ranking_metrics,decision_metrics
from .suite import canonical_hash

SEEDS=(7,19,31)
MODES=("graph","no_edges","tabular")
EPOCHS=20
def predict(model,records):
    import torch
    from torch_geometric.data import Batch
    model.eval();out=[]
    with torch.inference_mode():
        for i in range(0,len(records),64):out.extend(model(Batch.from_data_list([tensor(r["graph"]) for r in records[i:i+64]])).tolist())
    return out

def audit(cases,rows):
    from .validator import objectives
    from .metrics import reference_point
    total=0
    for split,ps in cases.items():
        for p in ps:
            c=compile_project(p);ctx=IncrementalFeatureContext(c.scenario,c.accepts,setup_check=lambda:None);enc=NetworkEncoder(c,ctx)
            for r in (v for v in rows[split] if v["scenario"]==c.scenario.id):
                partial=tuple(map(decode_placement,r["partial"]));action=decode_placement(r["action"])
                g=enc.encode(partial,r["target"],action)
                if g!=r["graph"] or g["tabular"]!=r["x"]:raise RuntimeError("feature parity failure")
                tensor(g);total+=1
                if r["witness"] is not None:
                    layout=tuple(map(decode_placement,r["witness"]));c.validate(layout);q=objectives(c.scenario,layout);ref=reference_point(c.scenario)
                    if not set(partial+(action,))<=set(layout) or r["cost"]!=(q[0]*ref[1]+q[1]*ref[0])/(ref[0]*ref[1]):raise RuntimeError("teacher witness mismatch")
                elif r["outcome"]!="UNKNOWN_BUDGET" or r["cost"] is not None:raise RuntimeError("invalid unknown")
    return total

def train(out):
    import torch,numpy as np
    from torch_geometric.data import Batch
    from torch.nn.functional import smooth_l1_loss
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from .network_model import NetworkGNN
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    out.mkdir(parents=True,exist_ok=True);cases,rows,counts=build();parity=audit(cases,rows)
    tr,va=rows["train"],rows["validation"];data={"version":DATA_VERSION,"cases":cases,"rows":rows}
    (out/"dataset.json").write_text(json.dumps(data,allow_nan=False,separators=(",",":")))
    protocol={"version":VERSION,"dataset_hash":canonical_hash(data),"features":list(NAMES),"node_dim":NODE_DIM,"edge_dim":EDGE_DIM,
              "seeds":list(SEEDS),"epochs":EPOCHS,"modes":list(MODES),"checkpoint_seed":7}
    ph=canonical_hash(protocol)
    x=np.asarray([r["x"] for r in tr]);sc=StandardScaler().fit(x);dx,y,w=pairwise_training(sc.transform(x),tr)
    lr=LogisticRegression(C=1,fit_intercept=False,max_iter=1000).fit(dx,y,sample_weight=w)
    coef=lr.coef_[0]/sc.scale_;bias=-float(coef@sc.mean_)
    pair=np.asarray([r["x"] for r in va])@coef+bias
    if not np.allclose(pair,lr.decision_function(sc.transform([r["x"] for r in va]))):raise RuntimeError("linear export mismatch")
    (out/"pairwise.json").write_text(json.dumps({"protocol_sha256":ph,"coef":coef.tolist(),"bias":bias},allow_nan=False))
    results=[{"mode":"pairwise","seed":7,"ranking":ranking_metrics(va,pair),"decision":decision_metrics(va,pair)}]
    for mode,score in (("uniform",[0.]*len(va)),("local",[r["x"][23] for r in va]),("handcrafted",[r["x"][23]+r["x"][24]+r["x"][22]-r["x"][21] for r in va])):
        results.append({"mode":mode,"seed":None,"ranking":ranking_metrics(va,score),"decision":decision_metrics(va,score)})
    graphs={id(r):tensor(r["graph"]) for r in tr}
    def stats(xs):
        v=torch.cat(xs);return v.mean(0),v.std(0,unbiased=False).clamp_min(1e-6)
    gg=list(graphs.values());tm,ts=stats([g.tabular for g in gg]);nm,ns=stats([g.x for g in gg]);em,es=stats([g.edge_attr for g in gg if len(g.edge_attr)])
    groups=defaultdict(list)
    for r in tr:groups[r["group"]].append(r)
    groups=list(groups.values())
    for mode in MODES:
        for seed in SEEDS:
            torch.manual_seed(seed);model=NetworkGNN(mode,tm,ts,nm,ns,em,es)
            opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
            for epoch in range(EPOCHS):
                model.train();order=list(range(len(groups)));Random(seed+epoch*104729).shuffle(order)
                for i in range(0,len(order),8):
                    rs=[r for j in order[i:i+8] for r in groups[j]];b=Batch.from_data_list([graphs[id(r)] for r in rs])
                    found=torch.tensor([r["cost"] is not None for r in rs],dtype=torch.bool);y=torch.tensor([r["cost"] or 0. for r in rs])
                    opt.zero_grad();scores=model(b);cp,_=ordered_pairs(rs);loss=group_loss(scores,cp)
                    if found.any():loss=loss+4*smooth_l1_loss(scores[found],y[found],beta=.1)
                    if not torch.isfinite(loss):raise RuntimeError("nonfinite loss")
                    loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step()
            scores=predict(model,va)
            if seed==7:
                p=out/(mode+".pt");torch.save({"protocol_sha256":ph,"mode":mode,"state_dict":model.state_dict()},p)
                state=torch.load(p,map_location="cpu",weights_only=True)["state_dict"];copy=NetworkGNN(mode,*(state[k] for k in ("tm","ts","nm","ns","em","es")));copy.load_state_dict(state,strict=True)
                if not torch.allclose(torch.tensor(scores),torch.tensor(predict(copy,va))):raise RuntimeError("checkpoint replay mismatch")
            row={"mode":mode,"seed":seed,"ranking":ranking_metrics(va,scores),"decision":decision_metrics(va,scores)}
            results.append(row);print("NETWORK_TRAIN "+json.dumps(row,allow_nan=False),flush=True)
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [out/"dataset.json",out/"pairwise.json",*(out/(m+".pt") for m in MODES)]}
    report={"protocol":protocol,"protocol_sha256":ph,"counts":counts,"parity_actions":parity,"results":results,
            "summary":{m:{"mean":statistics.mean(v["ranking"]["family_macro_pairwise"] for v in results if v["mode"]==m),
                          "sd":statistics.stdev(v["ranking"]["family_macro_pairwise"] for v in results if v["mode"]==m)} for m in MODES},
            "hashes":hashes,"real_training_actions":0,"product_examples_used_for_training":False,
            "note":"Development only; observed constructive rollout costs, unknowns excluded from supervised losses. No feasibility classifier, no independent test."}
    (out/"training.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("NETWORK_TRAIN_SUMMARY "+json.dumps(report,allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,default=Path("results/network-learning"));a=p.parse_args();train(a.output)
if __name__=="__main__":main()
