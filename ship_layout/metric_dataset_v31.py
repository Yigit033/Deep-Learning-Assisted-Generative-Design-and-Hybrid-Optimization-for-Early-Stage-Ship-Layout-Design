"""V3.1: pre-label sampling repair; original V3 kept unchanged."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from pathlib import Path
from .metric_dataset import build
from .metric_dataset_v3 import generate as old_generate,quality,SEED
from .metric_dataset_v2 import cp_challenge
from .dataset import save,audit_labels
from .suite import canonical_hash

VERSION="metric-civilian-v3.1"
OLD_HASH="34baf8e81fbe2c868ddbe0fc8bfa5ece4f894503bc97c81aeb72e111192faabb"

def generate(seed=SEED,variants=2):
    rows=old_generate(seed,variants)
    for r,c in rows:r["generator_version"]=VERSION
    return rows

def diagnosis(cases,groups):
    by={r["scenario"]["id"]:r for r in cases};stats=defaultdict(Counter)
    for g in groups:
        if g["split"] not in ("train","validation"):raise ValueError("development only")
        c=by[g["scenario_id"]];labels=[a["label"] for a in g["actions"]]
        found=[a["cost_numerator"] for a in labels if a["outcome"]=="FOUND"]
        footprints={(a["action"]["x"],a["action"]["y"],a["action"]["w"],a["action"]["h"]) for a in g["actions"]}
        k=f'{g["split"]}/profile-{c["profile"]}/depth-{min(2,3*g["actual_depth"]//len(c["scenario"]["rooms"]))}'
        b=stats[k];b["groups"]+=1;b["actions"]+=len(labels);b["distinct_footprints"]+=len(footprints)
        if len(set(found))>=2:b["informative"]+=1
        elif not found:b["zero_found"]+=1
        elif len(found)==1:b["one_found"]+=1
        else:b["tied_found_only"]+=1
        b["unknown_actions"]+=sum(a["outcome"]=="UNKNOWN_BUDGET" for a in labels)
    return dict(stats)

def old_diagnosis(root):
    m=json.loads((root/"manifest.json").read_text())
    if m["content_sha256"]!=OLD_HASH or canonical_hash({k:v for k,v in m.items() if k not in ("source_commit","python","content_sha256")})!=OLD_HASH:
        raise ValueError("old V3 manifest mismatch")
    cases=[];groups=[]
    for split in ("train","validation"):
        for kind,rows in (("cases",cases),("groups",groups)):
            name=f"{split}.{kind}.jsonl";raw=(root/name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=m["file_sha256"][name]:raise ValueError("old V3 file mismatch")
            rows.extend(json.loads(x) for x in raw.splitlines())
    audit_labels(cases,groups)
    return diagnosis(cases,groups)

def run(old,out):
    diag=old_diagnosis(old)
    print("V31_OLD_DIAGNOSIS "+json.dumps(diag),flush=True)
    # Same cases, splits, 8 groups per case. More diverse actions, 8 vs 6,
    # 120 vs 80 rollout branches. No label-based accept/reject or retries.
    data=build(SEED,2,8,8,120,100,8,generator=generate,quality_hook=quality,sampling_profile="forward_diverse")
    data["manifest"]["schema_version"]="0.30"
    data["manifest"]["limitations"]+=" Same V3 geometry and split assignment, revised pre-label sampling and teacher budget; no independent cross-version claim."
    m=save(data,out)
    cp=cp_challenge(data,limit=24,seconds=3.)
    ready={"dataset_sha256":m["content_sha256"],"ranking_ready":m["quality"]["ranking_ready"] and cp["confirmed_positives"]>=4,
           "classification_ready":m["quality"]["classification_ready"] and cp["confirmed_positives"]>=4 and cp["certified_negatives"]>=4,
           "real_data_ready":False,"cp_challenge":cp}
    (out/"readiness.json").write_text(json.dumps(ready,indent=2,allow_nan=False)+"\n")
    new=diagnosis([r for r in data["cases"] if r["split"] in ("train","validation")],
                  [r for r in data["groups"] if r["split"] in ("train","validation")])
    (out/"sampling-diagnosis.json").write_text(json.dumps({"old":diag,"new":new},indent=2)+"\n")
    print("V31_RESULT "+json.dumps({"counts":m["counts"],"split_counts":m["split_counts"],"quality":m["quality"],
        "hash":m["content_sha256"],"readiness":{k:v for k,v in ready.items() if k!="cp_challenge"},
        "cp":{k:v for k,v in cp.items() if k!="rows"}},allow_nan=False),flush=True)
    return m,ready

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--old",type=Path,default=Path("data/processed/metric-v3"))
    p.add_argument("--output",type=Path,default=Path("data/processed/metric-v31"))
    a=p.parse_args();run(a.old,a.output)
if __name__=="__main__":main()
