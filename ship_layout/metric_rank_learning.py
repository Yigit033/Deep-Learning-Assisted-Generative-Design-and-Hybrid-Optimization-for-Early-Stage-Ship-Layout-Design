"""P6.5c grouped ordinal learning, controlled ablations, frozen development data."""
import argparse
from collections import defaultdict
from itertools import combinations
from random import Random
from statistics import mean,stdev
from time import perf_counter
import hashlib,json
from pathlib import Path
from .metric_training import read_records,SEEDS,EPOCHS,FEATURE_HASHES
from .engineering_feature_audit import FROZEN_HASH
from .engineering_features import FEATURE_NAMES,FEATURE_VERSION,GRAPH_VERSION,pyg_data
from .ml_baseline import ranking_metrics,classification_metrics,decision_metrics
from .suite import canonical_hash

VERSION="metric-grouped-rank-v1"
VARIANTS={"graph_rank":("graph",True),"graph_pointwise":("graph",False),
          "no_edges_rank":("no_edges",True),"mlp_rank":("tabular",True)}
GROUP_BATCH=16

def ordered_pairs(records):
    """Better/worse indices. Unknowns never supply a label, ties omitted."""
    groups=defaultdict(list)
    for i,r in enumerate(records):
        if r["outcome"] not in ("FOUND","NO_COMPLETION","UNKNOWN_BUDGET"):
            raise ValueError("unexpected label")
        if (r["cost"] is not None)!=(r["outcome"]=="FOUND"):
            raise ValueError("cost/outcome mismatch")
        groups[(r["scenario"],r["group"])].append(i)
    conditional=[];feasibility=[]
    for inds in groups.values():
        cc=[];ff=[]
        for i,j in combinations(inds,2):
            a,b=records[i],records[j]
            if a["outcome"]==b["outcome"]=="FOUND":
                if a["cost"]!=b["cost"]:
                    cc.append((i,j) if a["cost"]<b["cost"] else (j,i))
            elif {a["outcome"],b["outcome"]}=={"FOUND","NO_COMPLETION"}:
                ff.append((i,j) if a["outcome"]=="FOUND" else (j,i))
        if cc:conditional.append(cc)
        if ff:feasibility.append(ff)
    return conditional,feasibility

def group_loss(scores,pairs):
    """Mean of within-state mean logistic ranking loss."""
    import torch
    from torch.nn.functional import softplus
    if not pairs:return scores.sum()*0
    return torch.stack([softplus(4*(scores[[i for i,j in p]]-scores[[j for i,j in p]])).mean()
                        for p in pairs]).mean()

def grouped(records):
    groups=defaultdict(list)
    for r in records:groups[(r["scenario"],r["group"])].append(r)
    return list(groups.values())

def predict(model,records):
    import torch
    from torch_geometric.data import Batch
    model.eval();scores=[];probs=[]
    with torch.inference_mode():
        for i in range(0,len(records),64):
            b=Batch.from_data_list([pyg_data(r["graph"]) for r in records[i:i+64]])
            c,l=model(b);scores.extend(c.tolist());probs.extend(torch.sigmoid(l).tolist())
    return scores,probs

def load_checkpoint(path,expected_digest,variant):
    import torch
    from .metric_graph_model import MetricGNN
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected_digest:raise ValueError("checkpoint hash mismatch")
    g=torch.load(path,map_location="cpu",weights_only=True)
    if (g["version"]!=VERSION or g["dataset_hash"]!=FROZEN_HASH or g["feature_hashes"]!=FEATURE_HASHES
        or g["feature_version"]!=FEATURE_VERSION or tuple(g["feature_names"])!=FEATURE_NAMES
        or g["graph_version"]!=GRAPH_VERSION or g["variant"]!=variant or g["seed"]!=7
        or g["mode"]!=VARIANTS[variant][0]):
        raise ValueError("checkpoint contract mismatch")
    state=g["state_dict"]
    model=MetricGNN(g["mode"],*(state[k] for k in ("tm","ts","nm","ns","em","es")))
    model.load_state_dict(state,strict=True);model.eval()
    return model

def train(dataset,features,out):
    import torch
    from torch.nn import functional as F
    from torch_geometric.data import Batch
    from .metric_graph_model import MetricGNN
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    data=read_records(dataset,features);tr,va=data["train"],data["validation"]
    out.mkdir(parents=True,exist_ok=True)
    training_graphs={id(r):pyg_data(r["graph"]) for r in tr}
    def stats(xs):
        x=torch.cat(xs);return x.mean(0),x.std(0,unbiased=False).clamp_min(1e-6)
    tg=list(training_graphs.values())
    tm,ts=stats([g.tabular for g in tg]);nm,ns=stats([g.x for g in tg])
    em,es=stats([g.edge_attr for g in tg if len(g.edge_attr)])
    groups=grouped(tr);cond,feas=ordered_pairs(tr)
    rows=[];digests={}
    for variant,(mode,use_rank) in VARIANTS.items():
        for seed in SEEDS:
            torch.manual_seed(seed)
            model=MetricGNN(mode,tm,ts,nm,ns,em,es)
            opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
            start=perf_counter();history=[]
            for epoch in range(EPOCHS):
                model.train();order=list(range(len(groups)));Random(seed+104729*epoch).shuffle(order)
                losses=[]
                for i in range(0,len(order),GROUP_BATCH):
                    rs=[r for j in order[i:i+GROUP_BATCH] for r in groups[j]]
                    batch=Batch.from_data_list([training_graphs[id(r)] for r in rs])
                    found=torch.tensor([r["cost"] is not None for r in rs],dtype=torch.bool)
                    known=torch.tensor([r["outcome"]!="UNKNOWN_BUDGET" for r in rs],dtype=torch.bool)
                    y=torch.tensor([r["cost"] or 0. for r in rs],dtype=torch.float32)
                    opt.zero_grad();c,l=model(batch);loss=c.sum()*0+l.sum()*0
                    if found.any():loss=loss+4*F.smooth_l1_loss(c[found],y[found],beta=.1)
                    if known.any():loss=loss+F.binary_cross_entropy_with_logits(l[known],found[known].float())
                    if use_rank:
                        cp,fp=ordered_pairs(rs);loss=loss+group_loss(c,cp)+.5*group_loss(c,fp)
                    if not torch.isfinite(loss):raise RuntimeError("nonfinite grouped loss")
                    loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step()
                    losses.append(float(loss.detach()))
                history.append(mean(losses))
            c,p=predict(model,va)
            row={"variant":variant,"mode":mode,"seed":seed,"rank_objective":use_rank,
                 "ranking":ranking_metrics(va,c),"classification":classification_metrics(va,p),
                 "decision_ordinal":decision_metrics(va,c),
                 "decision_combined_diagnostic":decision_metrics(va,[a*b+(1-b)*2 for a,b in zip(c,p)]),
                 "training_s":perf_counter()-start,"loss_first":history[0],"loss_last":history[-1]}
            if seed==7:
                path=out/(variant+".pt")
                torch.save({"version":VERSION,"dataset_hash":FROZEN_HASH,"feature_hashes":FEATURE_HASHES,
                            "feature_version":FEATURE_VERSION,"feature_names":list(FEATURE_NAMES),"graph_version":GRAPH_VERSION,
                            "variant":variant,"mode":mode,"seed":seed,"state_dict":model.state_dict()},path)
                digest=hashlib.sha256(path.read_bytes()).hexdigest();digests[variant]=digest
                cc,pp=predict(load_checkpoint(path,digest,variant),va)
                if not torch.allclose(torch.tensor(c),torch.tensor(cc)) or not torch.allclose(torch.tensor(p),torch.tensor(pp)):
                    raise RuntimeError("checkpoint replay mismatch")
            rows.append(row);print("GROUPED_RANK_RUN "+json.dumps(row,allow_nan=False),flush=True)
    summary={}
    for v in VARIANTS:
        rr=[r for r in rows if r["variant"]==v]
        summary[v]={k:{"mean":mean(x),"sd":stdev(x),"values":x} for k,x in (
            ("family_macro_pairwise",[r["ranking"]["family_macro_pairwise"] for r in rr]),
            ("relative_regret",[r["ranking"]["relative_regret"] for r in rr]),
            ("ordinal_found_selection",[r["decision_ordinal"]["FOUND"] for r in rr]),
            ("average_precision",[r["classification"]["average_precision"] for r in rr]))}
    protocol={"version":VERSION,"dataset_hash":FROZEN_HASH,"feature_hashes":FEATURE_HASHES,"seeds":list(SEEDS),
              "epochs":EPOCHS,"group_batch":GROUP_BATCH,"variants":VARIANTS,"cost_weight":4,"classification_weight":1,
              "conditional_rank_weight":1,"certified_negative_rank_weight":.5,"rank_temperature_multiplier":4,
              "checkpoint_seed":7}
    # JSON roundtrip removes tuple/list representation ambiguity.
    protocol=json.loads(json.dumps(protocol))
    report={"protocol":protocol,"protocol_sha256":canonical_hash(protocol),"train_actions":len(tr),"validation_actions":len(va),
            "train_groups":len(groups),"conditional_pairs":sum(map(len,cond)),"certified_negative_pairs":sum(map(len,feas)),
            "runs":rows,"summary":summary,"checkpoint_sha256":digests,"holdout_files_read":False,
            "real_vessel_training_actions":0,"note":"Development only. Ordinal scores not calibrated costs or feasibility probabilities. Unknown excluded from every supervised term. Separate matched pointwise control, no-edge and MLP controls."}
    (out/"training.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("GROUPED_RANK_SUMMARY "+json.dumps({k:v for k,v in report.items() if k!="runs"},allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/metric-v2"))
    p.add_argument("--features",type=Path,default=Path("results/engineering-features"))
    p.add_argument("--output",type=Path,default=Path("results/metric-rank-learning"))
    a=p.parse_args();train(a.dataset,a.features,a.output)
if __name__=="__main__":main()
