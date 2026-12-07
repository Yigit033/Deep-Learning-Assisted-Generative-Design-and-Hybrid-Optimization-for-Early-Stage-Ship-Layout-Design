"""Hash-bound development-only engineering feature export; not a training run."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import mean,pstdev
from .engineering import compile_engineering
from .engineering_features import EngineeringEncoder,FEATURE_NAMES,FEATURE_VERSION,GRAPH_VERSION,NODE_DIM,EDGE_DIM,pyg_data
from .metric_dataset import FEATURE_VERSION as LEGACY_VERSION,grid_dict
from .metric_dataset_v2 import VERSION
from .learning_data import decode_placement
from .dataset import audit_labels
from .suite import canonical_hash
from .tabular_features import IncrementalFeatureContext

FROZEN_HASH="8a3d72d84c71f06829a4a9bc89fa5df6b56b4ea2f8204f6d28ac20f0ae0e049a"
FROZEN_SOURCE="ba9941df795c17650a477ea532ed95743b5cef56"

def load(root,expected_source,*,require_ready=False):
    root=Path(root)
    m=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    r=json.loads((root/"readiness.json").read_text(encoding="utf-8"))
    h=m["content_sha256"]
    if expected_source!=FROZEN_SOURCE or h!=FROZEN_HASH or m["source_commit"]!=expected_source or canonical_hash({k:v for k,v in m.items() if k not in ("source_commit","python","content_sha256")})!=h or r["dataset_sha256"]!=h:
        raise ValueError("dataset provenance mismatch")
    if m["generator_version"]!=VERSION or m["feature_version"]!=LEGACY_VERSION:
        raise ValueError("unsupported dataset contract")
    for task in ("ranking_ready","classification_ready"):
        if r[task] and not m["quality"][task]:
            raise ValueError("readiness contradicts manifest")
    if require_ready and not (r["ranking_ready"] and r["classification_ready"]):
        raise ValueError("training readiness blocked")
    result={}
    for split in ("train","validation"):
        files={}
        for kind in ("cases","groups"):
            name=f"{split}.{kind}.jsonl";raw=(root/name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=m["file_sha256"][name]:
                raise ValueError("input file hash mismatch")
            files[kind]=[json.loads(line) for line in raw.splitlines() if line]
            if any(x["split"]!=split for x in files[kind]):raise ValueError("split mismatch")
        audit_labels(files["cases"],files["groups"])
        result[split]=files
    for key in ("family_id","template_group"):
        if {r[key] for r in result["train"]["cases"]}&{r[key] for r in result["validation"]["cases"]}:
            raise ValueError("development split leakage")
    return m,r,result

def encode_split(data):
    encoders={}; online_encoders={}
    for row in data["cases"]:
        if canonical_hash({"design":row["design"],"requirements":row["requirements"]})!=row["contract_sha256"]:
            raise ValueError("engineering contract hash mismatch")
        c=compile_engineering(row["design"],row["requirements"])
        if grid_dict(c.scenario)!=row["scenario"]:raise ValueError("compiled scenario mismatch")
        encoders[c.scenario.id]=(row,EngineeringEncoder(c))
        online_encoders[c.scenario.id]=EngineeringEncoder(c,IncrementalFeatureContext(c.scenario,c.accepts))
    import torch
    rows=[];parity=0;tensor_count=0
    for g in data["groups"]:
        row,e=encoders[g["scenario_id"]]
        if g["contract_sha256"]!=row["contract_sha256"] or g["feature_version"]!=LEGACY_VERSION:
            raise ValueError("group contract mismatch")
        prefix=tuple(decode_placement(p) for p in g["partial"])
        online=online_encoders[g["scenario_id"]]
        ctx=online.ctx
        fixed=[ctx.by_p[p] for p in prefix]
        active={rid:[v for v in d if ctx.legal(v,fixed)] for rid,d in ctx.domains.items()
                if rid not in {p.room_id for p in prefix}}
        ctx.bind(prefix,g["target"],active,lambda:None)
        for a in g["actions"]:
            p=decode_placement(a["action"]);v=e.vector(prefix,g["target"],p)
            if v[:26]!=a["features"]:raise RuntimeError("legacy feature mismatch")
            graph=e.graph(prefix,g["target"],p,tabular=v)
            ov=online.vector(prefix,g["target"],p)
            if ov!=v or online.graph(prefix,g["target"],p,tabular=ov)!=graph:
                raise RuntimeError("offline/online feature or graph parity failure")
            parity+=1
            tensor=pyg_data(graph)
            if not all(torch.isfinite(t).all().item() for t in (tensor.x,tensor.edge_attr,tensor.tabular)) or int(tensor.target_mask.sum())!=1:
                raise RuntimeError("invalid graph tensors")
            tensor_count+=1
            rows.append({"state_id":g["state_id"],"scenario_id":g["scenario_id"],
                         "action":a["action"],"feature_version":FEATURE_VERSION,
                         "x":v,"graph":graph})
    return rows,parity,tensor_count

def run(root,out,expected_source):
    m,r,data=load(root,expected_source)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    counts={};hashes={};parity=0;tensor_count=0;train_vectors=[]
    for split in ("train","validation"):
        rows,n,t=encode_split(data[split]);parity+=n;tensor_count+=t;counts[split]=len(rows)
        if not rows:raise RuntimeError("empty development feature split")
        path=out/(split+".features.jsonl")
        with path.open("w",encoding="utf-8") as f:
            for row in rows:f.write(json.dumps(row,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n")
        hashes[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        if split=="train":train_vectors=[r["x"] for r in rows]
    columns=list(zip(*train_vectors))
    report={"dataset_sha256":m["content_sha256"],"source_commit":expected_source,
            "feature_version":FEATURE_VERSION,"feature_names":list(FEATURE_NAMES),
            "graph_version":GRAPH_VERSION,"node_dim":NODE_DIM,"edge_dim":EDGE_DIM,
            "action_counts":counts,"online_parity_actions":parity,"graph_tensor_actions":tensor_count,"file_sha256":hashes,
            "train_only_feature_statistics":[{"name":k,"mean":mean(v),"std":pstdev(v),
                                              "min":min(v),"max":max(v)} for k,v in zip(FEATURE_NAMES,columns)],
            "constant_train_features":[k for k,v in zip(FEATURE_NAMES,columns) if min(v)==max(v)],
            "dataset_ranking_ready":r["ranking_ready"],"dataset_classification_ready":r["classification_ready"],
            "holdout_files_read":False,"labels_in_export":False,"training_performed":False}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("ENGINEERING_FEATURE_AUDIT "+json.dumps({k:v for k,v in report.items() if k!="train_only_feature_statistics"},allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,required=True)
    p.add_argument("--source-commit",required=True)
    p.add_argument("--output",type=Path,default=Path("results/engineering-features"))
    a=p.parse_args();run(a.dataset,a.output,a.source_commit)
if __name__=="__main__":main()
