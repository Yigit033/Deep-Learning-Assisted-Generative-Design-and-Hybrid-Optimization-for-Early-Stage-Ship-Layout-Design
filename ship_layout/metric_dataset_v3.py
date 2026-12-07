"""Fresh, larger synthetic curriculum; not real-vessel geometry or blind evidence."""
import argparse,json
from collections import Counter
from pathlib import Path
from .metric_dataset import build
from .metric_dataset_v2 import root,assign,quality_hook,cp_challenge
from .dataset import save

VERSION="metric-civilian-v3"
ROOTS=72
SEED=42026

def generate(seed=SEED,variants=2):
    if type(seed) is not int or type(variants) is not int or not 1<=variants<=4:
        raise ValueError("invalid seed or variants")
    # New seed families, no old dataset loaded. Split before teacher labels.
    first=[root(i,0,seed+104729*36*k,prefix=f"metric3-b{k}") for k in range(2) for i in range(36)]
    allocation=assign([r for r,c in first],targets={"train":44,"validation":12,"test":8})
    result=[]
    for k in range(2):
        for i in range(36):
            r,c=first[k*36+i]
            split,component=allocation[r["family_id"]]
            for v in range(variants):
                row,contract=(r,c) if v==0 else root(i,v,seed+104729*36*k,prefix=f"metric3-b{k}")
                row.update(split=split,template_group=component,generator_version=VERSION)
                result.append((row,contract))
    return result

def quality(cases,groups,contexts,q):
    q=quality_hook(cases,groups,contexts,q)
    coverage=q["diversity"]
    gates={"scaled_geometry_components":all(coverage[s]["geometry_components"]>=n for s,n in
            (("train",24),("validation",7),("test",5),("ood",5))),
           "scaled_informative_groups":q["train_validation"]["train"]["informative_groups"]>=250 and
                 q["train_validation"]["validation"]["informative_groups"]>=50,
           "all_four_development_profiles":all(len(coverage[s]["profiles"])==4 for s in ("train","validation")),
           "all_three_development_programs":all(coverage[s]["programs"]==3 for s in ("train","validation"))}
    q["ranking_checks"].update(gates);q["classification_checks"].update({k:v for k,v in gates.items() if k!="scaled_informative_groups"})
    q["ranking_ready"]=all(q["ranking_checks"].values());q["classification_ready"]=all(q["classification_checks"].values())
    q["scale_checks"]=gates
    return q

def run(out):
    data=build(SEED,2,8,6,80,100,8,generator=generate,quality_hook=quality)
    data["manifest"]["schema_version"]="0.27"
    data["manifest"]["limitations"]+=" Fresh v3 split independent of v2 labels; no cross-version blind independence claim. No real metadata or geometry in this generator."
    m=save(data,out)
    print("METRIC_V3 "+json.dumps({k:m[k] for k in ("counts","split_counts","quality","content_sha256")},allow_nan=False),flush=True)
    cp=cp_challenge(data,limit=24,seconds=3.)
    ready={"dataset_sha256":m["content_sha256"],"ranking_ready":m["quality"]["ranking_ready"] and cp["confirmed_positives"]>=4,
           "classification_ready":m["quality"]["classification_ready"] and cp["confirmed_positives"]>=4 and cp["certified_negatives"]>=4,
           "real_data_ready":False,"cp_challenge":cp}
    (out/"readiness.json").write_text(json.dumps(ready,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("METRIC_V3_READINESS "+json.dumps({k:v for k,v in ready.items() if k!="cp_challenge"}|{"cp_summary":{k:v for k,v in cp.items() if k!="rows"}},allow_nan=False),flush=True)
    return m,ready

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("data/processed/metric-v3"))
    a=p.parse_args();run(a.output)
if __name__=="__main__":main()
