"""Fixed-seed graph learning pilot, only frozen train/validation data."""
import argparse
import hashlib
import json
import statistics
from pathlib import Path
from importlib.metadata import version
from time import perf_counter
import torch
from torch.nn import functional as F
from torch_geometric.loader import DataLoader

from .graph_learning import CandidateGNN,candidate_graph,GRAPH_VERSION
from .ml_baseline import load_development,ranking_metrics,classification_metrics,decision_metrics
from .learning_data import decode_placement
from .model import parse_scenario
from .metrics import reference_point
from .tabular_features import FeatureContext,FEATURE_VERSION,FEATURE_NAMES

SEEDS=(7,19,31)
MODES=("graph","no_edges","tabular")
EPOCHS=40
BATCH=64


def encode(data):
    contexts={r["scenario"]["id"]:FeatureContext(parse_scenario(r["scenario"])) for r in data["cases"]}
    graphs=[]; records=[]
    for g in data["groups"]:
        c=contexts[g["scenario_id"]]
        ref=reference_point(c.s)
        prefix=tuple(map(decode_placement,g["partial"]))
        for a in g["actions"]:
            graph=candidate_graph(c,prefix,g["target"],decode_placement(a["action"]))
            label=a["label"]; outcome=label["outcome"]
            cost=label["cost_numerator"]/(ref[0]*ref[1]) if outcome=="FOUND" else None
            graph.cost=torch.tensor([cost if cost is not None else 0.],dtype=torch.float32)
            graph.found=torch.tensor([cost is not None],dtype=torch.bool)
            graph.known=torch.tensor([outcome!="UNKNOWN_BUDGET"],dtype=torch.bool)
            graphs.append(graph)
            records.append({"group":g["state_id"],"family":g["family_id"],
                            "scenario":g["scenario_id"],"cost":cost,"outcome":outcome})
    return graphs,records


def loss_fn(cost,logits,batch):
    # Mask unknowns from both tasks. Negative labels are not regression targets.
    loss=cost.sum()*0+logits.sum()*0
    if batch.found.any():
        loss=loss+4*F.smooth_l1_loss(cost[batch.found],batch.cost[batch.found],beta=.1)
    if batch.known.any():
        loss=loss+F.binary_cross_entropy_with_logits(logits[batch.known],batch.found[batch.known].float())
    return loss


@torch.no_grad()
def predictions(model,graphs):
    model.eval()
    costs=[]; probs=[]
    for b in DataLoader(graphs,batch_size=BATCH,shuffle=False):
        c,l=model(b)
        costs.extend(c.tolist()); probs.extend(torch.sigmoid(l).tolist())
    return costs,probs


def evaluate(records,c,p):
    return {"ranking":ranking_metrics(records,c),
            "classification":classification_metrics(records,p),
            "decision":decision_metrics(records,[a*b+(1-b)*2 for a,b in zip(c,p)])}


def fit(train,valid,mean,scale,mode,seed,epochs=EPOCHS):
    torch.manual_seed(seed)
    model=CandidateGNN(mean,scale,mode=mode)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
    loader=DataLoader(train,batch_size=BATCH,shuffle=True,
                      generator=torch.Generator().manual_seed(seed))
    start=perf_counter(); history=[]
    for _ in range(epochs):
        model.train(); total=0.
        for batch in loader:
            optimizer.zero_grad(set_to_none=True)
            cost,logits=model(batch)
            loss=loss_fn(cost,logits,batch)
            if not torch.isfinite(loss):
                raise RuntimeError("nonfinite training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5.)
            optimizer.step()
            total+=loss.item()*batch.num_graphs
        history.append(total/len(train))
    c,p=predictions(model,valid)
    return model,c,p,history,perf_counter()-start


def train(root,out,baseline_report):
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    manifest,splits=load_development(root)
    baseline=json.loads(baseline_report.read_text(encoding="utf-8"))
    if (baseline["dataset_hash"]!=manifest["content_sha256"] or baseline["feature_version"]!=FEATURE_VERSION
        or baseline["holdout_files_read"] or baseline["train_actions"]!=1398 or baseline["validation_actions"]!=292):
        raise ValueError("baseline report provenance mismatch")
    tr,train_records=encode(splits["train"])
    va,valid_records=encode(splits["validation"])
    matrix=torch.cat([g.tabular for g in tr])
    mean=matrix.mean(0); scale=matrix.std(0,unbiased=False).clamp_min(1e-6)
    out.mkdir(parents=True,exist_ok=True)
    results=[]
    for mode in MODES:
        for seed in SEEDS:
            model,c,p,history,elapsed=fit(tr,va,mean,scale,mode,seed)
            metrics=evaluate(valid_records,c,p)
            row={"mode":mode,"seed":seed,"epochs":EPOCHS,"training_s":elapsed,
                 "parameters":sum(v.numel() for v in model.parameters() if v.requires_grad),
                 "loss_first":history[0],"loss_last":history[-1],**metrics}
            if mode=="graph" and seed==SEEDS[0]:
                checkpoint={"state_dict":model.state_dict(),"mode":mode,"seed":seed,
                            "graph_version":GRAPH_VERSION,"feature_version":FEATURE_VERSION,
                            "dataset_hash":manifest["content_sha256"],"feature_names":list(FEATURE_NAMES)}
                path=out/"gnn-development.pt"
                torch.save(checkpoint,path)
                restored=torch.load(path,map_location="cpu",weights_only=True)
                copy=CandidateGNN(mean,scale,mode=mode)
                copy.load_state_dict(restored["state_dict"])
                cc,pp=predictions(copy,va)
                if not torch.allclose(torch.tensor(c),torch.tensor(cc)) or not torch.allclose(torch.tensor(p),torch.tensor(pp)):
                    raise RuntimeError("checkpoint roundtrip mismatch")
            results.append(row)
            print(json.dumps({"mode":mode,"seed":seed,"ranking":metrics["ranking"]["family_macro_pairwise"],
                              "ap":metrics["classification"]["average_precision"]}),flush=True)
    summary={}
    for mode in MODES:
        rows=[r for r in results if r["mode"]==mode]
        def stats(section,key):
            xs=[r[section][key] for r in rows]
            return {"mean":statistics.mean(xs),"sd":statistics.stdev(xs),"values":xs}
        summary[mode]={"family_macro_pairwise":stats("ranking","family_macro_pairwise"),
                       "relative_regret":stats("ranking","relative_regret"),
                       "average_precision":stats("classification","average_precision"),
                       "observed_found_selection":stats("decision","FOUND")}
    selected=baseline["selection"]
    report={"schema_version":"0.9","dataset_hash":manifest["content_sha256"],
            "graph_version":GRAPH_VERSION,"feature_version":FEATURE_VERSION,
            "train_actions":len(tr),"validation_actions":len(va),"seeds":list(SEEDS),
            "epochs":EPOCHS,"batch_size":BATCH,"versions":{k:version(k) for k in ("torch","torch-geometric","numpy")},
            "baseline":{"selection":selected,"family_macro_pairwise":baseline["ranking"][selected["regressor"]]["family_macro_pairwise"],
                        "average_precision":baseline["classification"][selected["classifier"]]["average_precision"],
                        "observed_found_selection":baseline["decision"]["learned_combined"]["FOUND"]},
            "summary":summary,"runs":results,"holdout_files_read":False,
            "checkpoint_sha256":hashlib.sha256((out/"gnn-development.pt").read_bytes()).hexdigest(),
            "limitations":"Synthetic development validation only; fixed seed 7 checkpoint is not selected by validation. Graph gain is exploratory; no end-to-end or real-ship evidence."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("GNN_SUMMARY "+json.dumps({k:report[k] for k in ("baseline","summary","train_actions","validation_actions")},allow_nan=False))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/pilot-v3"))
    p.add_argument("--baseline-report",type=Path,default=Path("results/ml-pilot/report.json"))
    p.add_argument("--output",type=Path,default=Path("results/gnn-pilot"))
    a=p.parse_args()
    train(a.dataset,a.output,a.baseline_report)


if __name__=="__main__":
    main()
