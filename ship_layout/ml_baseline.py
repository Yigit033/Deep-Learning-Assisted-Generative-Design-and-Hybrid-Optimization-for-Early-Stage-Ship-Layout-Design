"""Development-only ML baselines. Train/validation files only."""
import argparse
from collections import defaultdict
from itertools import combinations
from importlib.metadata import version
from pathlib import Path
import hashlib
import json
import math
import statistics

from .dataset import audit_labels
from .learning_data import decode_placement
from .metrics import reference_point
from .model import parse_scenario
from .suite import canonical_hash
from .tabular_features import FeatureContext,FEATURE_NAMES,FEATURE_VERSION,heuristic

FROZEN_HASH="cbdce6097cca94b6cba8add8b3236b2ec74916bbb01aa1366520ec1e5f383376"
FROZEN_SOURCE="0b6a082abf017636ccc2f53569bfb61e707784e1"


def load_development(root):
    """Fail closed on provenance, quality gate or split mismatch.

    Never open test/OOD JSONL, including for normalization or audit.
    """
    m=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    core={k:v for k,v in m.items() if k not in ("source_commit","python","content_sha256")}
    if (m["content_sha256"]!=FROZEN_HASH or canonical_hash(core)!=FROZEN_HASH
        or m["source_commit"]!=FROZEN_SOURCE):
        raise ValueError("unexpected dataset provenance")
    if not m["quality"]["ranking_ready"] or not m["quality"]["classification_ready"]:
        raise ValueError("dataset quality gate failed")
    splits={}
    for split in ("train","validation"):
        data={}
        for kind in ("cases","groups"):
            name=f"{split}.{kind}.jsonl"
            raw=(root/name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=m["file_sha256"][name]:
                raise ValueError("dataset file hash mismatch")
            data[kind]=[json.loads(line) for line in raw.splitlines() if line]
            if any(r["split"]!=split for r in data[kind]):
                raise ValueError("split mismatch")
        audit_labels(data["cases"],data["groups"])
        splits[split]=data
    for key in ("family_id","geometry_sha256","template_group"):
        if {r[key] for r in splits["train"]["cases"]}&{r[key] for r in splits["validation"]["cases"]}:
            raise ValueError("cross-split leakage")
    return m,splits


def rows(data):
    ctx={r["scenario"]["id"]:FeatureContext(parse_scenario(r["scenario"])) for r in data["cases"]}
    output=[]
    for g in data["groups"]:
        c=ctx[g["scenario_id"]]
        ref=reference_point(c.s)
        prefix=tuple(map(decode_placement,g["partial"]))
        for a in g["actions"]:
            x=c.vector(prefix,g["target"],decode_placement(a["action"]))
            label=a["label"]; outcome=label["outcome"]
            output.append({"group":g["state_id"],"family":g["family_id"],"scenario":g["scenario_id"],
                           "x":x,"outcome":outcome,
                           "cost":label["cost_numerator"]/(ref[0]*ref[1]) if outcome=="FOUND" else None})
    return output


def ranking_metrics(records,predictions):
    """Conditional ranking of FOUND actions; group-macro metrics, ties fractional."""
    groups=defaultdict(list)
    for r,p in zip(records,predictions):
        if r["cost"] is not None:
            groups[r["group"]].append((r["cost"],float(p),r["family"]))
    group_scores=[]; strict=0
    for group in groups.values():
        if len({x[0] for x in group})<2:
            continue
        concord=[]
        for a,b in combinations(group,2):
            if a[0]==b[0]:
                continue
            strict+=1
            concord.append(.5 if abs(a[1]-b[1])<=1e-10 else float((a[0]<b[0])==(a[1]<b[1])))
        lo=min(x[0] for x in group); hi=max(x[0] for x in group)
        top=[x[0] for x in group if abs(x[1]-min(z[1] for z in group))<=1e-10]
        group_scores.append((statistics.mean(concord),sum(x==lo for x in top)/len(top),
                             (statistics.mean(top)-lo)/(hi-lo),group[0][2]))
    if not group_scores:
        raise ValueError("no informative groups")
    fam=defaultdict(list)
    for p,_,_,f in group_scores:
        fam[f].append(p)
    return {"informative_groups":len(group_scores),"strict_pairs":strict,
            "pairwise_accuracy":statistics.mean(x[0] for x in group_scores),
            "family_macro_pairwise":statistics.mean(statistics.mean(v) for v in fam.values()),
            "top1_best_fraction":statistics.mean(x[1] for x in group_scores),
            "relative_regret":statistics.mean(x[2] for x in group_scores)}


def classification_metrics(records,probabilities):
    from sklearn.metrics import balanced_accuracy_score,average_precision_score,brier_score_loss
    known=[(int(r["outcome"]=="FOUND"),float(p)) for r,p in zip(records,probabilities)
           if r["outcome"]!="UNKNOWN_BUDGET"]
    y,p=zip(*known)
    if len(set(y))<2:
        raise ValueError("classification requires both known classes")
    return {"known_actions":len(y),"unknown_excluded":len(records)-len(y),
            "positive_fraction":sum(y)/len(y),
            "balanced_accuracy":float(balanced_accuracy_score(y,[v>=.5 for v in p])),
            "average_precision":float(average_precision_score(y,p)),
            "brier":float(brier_score_loss(y,p))}


def decision_metrics(records,predictions):
    """Select among all sampled actions, including unknowns; no feasibility claim."""
    groups=defaultdict(list)
    for r,p in zip(records,predictions):
        groups[r["group"]].append((r,float(p)))
    outcomes=defaultdict(float); count=0
    for g in groups.values():
        if not any(r["outcome"]=="FOUND" for r,_ in g):
            continue
        count+=1
        low=min(p for _,p in g)
        top=[r for r,p in g if abs(p-low)<=1e-10]
        for r in top:
            outcomes[r["outcome"]]+=1/len(top)
    return {"groups_with_found":count,**{k:outcomes[k]/max(1,count) for k in ("FOUND","NO_COMPLETION","UNKNOWN_BUDGET")}}


def train(root,out):
    import numpy as np
    import joblib
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import Ridge,LogisticRegression
    from sklearn.ensemble import HistGradientBoostingRegressor
    from xgboost import XGBRegressor,XGBClassifier
    from sklearn.metrics import mean_absolute_error

    manifest,splits=load_development(root)
    tr,va=(rows(splits[k]) for k in ("train","validation"))
    x=np.asarray([r["x"] for r in tr],dtype=float)
    v=np.asarray([r["x"] for r in va],dtype=float)
    found=np.asarray([r["cost"] is not None for r in tr])
    known=np.asarray([r["outcome"]!="UNKNOWN_BUDGET" for r in tr])
    target=np.asarray([r["cost"] for r in tr if r["cost"] is not None])
    y=np.asarray([int(r["outcome"]=="FOUND") for r in tr])[known]
    # Fixed small models; no grid search on validation.
    regs={"ridge":make_pipeline(StandardScaler(),Ridge(alpha=10)),
          "hist_gradient_boosting":HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=15,
                                                                 l2_regularization=1,random_state=7),
          "xgboost":XGBRegressor(n_estimators=120,max_depth=3,learning_rate=.05,
                                  subsample=.9,colsample_bytree=.9,n_jobs=1,random_state=7)}
    cls={"logistic":make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=1000,random_state=7)),
         "xgboost":XGBClassifier(n_estimators=120,max_depth=3,learning_rate=.05,
                                  subsample=.9,colsample_bytree=.9,n_jobs=1,random_state=7,
                                  eval_metric="logloss")}
    rank={"uniform_ties":ranking_metrics(va,[0]*len(va)),
          "handcrafted":ranking_metrics(va,[heuristic(r["x"]) for r in va])}
    pred={}
    for name,model in regs.items():
        model.fit(x[found],target)
        p=model.predict(v)
        pred[name]=p
        m=ranking_metrics(va,p)
        m["mae_found"]=float(mean_absolute_error([r["cost"] for r in va if r["cost"] is not None],
                                              [z for r,z in zip(va,p) if r["cost"] is not None]))
        rank[name]=m
    prior=float(y.mean())
    classification={"train_prior":classification_metrics(va,[prior]*len(va))}
    probs={}
    for name,model in cls.items():
        model.fit(x[known],y)
        p=model.predict_proba(v)[:,1]
        probs[name]=p
        classification[name]=classification_metrics(va,p)
    # Select on validation only; numbers are selection-biased development metrics.
    best_reg=min(regs,key=lambda k:(-rank[k]["family_macro_pairwise"],rank[k]["relative_regret"],k))
    best_cls=min(cls,key=lambda k:(-classification[k]["average_precision"],classification[k]["brier"],k))
    # Fixed combination: observed feasible cost lies in [0,2]; dead-end cost is 2.
    cost=np.clip(pred[best_reg],0,2)
    p=probs[best_cls]
    decision={"uniform_ties":decision_metrics(va,[0]*len(va)),
              "handcrafted":decision_metrics(va,[heuristic(r["x"]) for r in va]),
              "learned_combined":decision_metrics(va,p*cost+(1-p)*2)}
    out.mkdir(parents=True,exist_ok=True)
    bundle={"feature_version":FEATURE_VERSION,"feature_names":FEATURE_NAMES,
            "dataset_hash":manifest["content_sha256"],"regressor":regs[best_reg],
            "classifier":cls[best_cls],"selected":{"regressor":best_reg,"classifier":best_cls}}
    joblib.dump(bundle,out/"development-model.joblib")
    restored=joblib.load(out/"development-model.joblib") # self-produced artifact only
    if not np.allclose(restored["regressor"].predict(v),pred[best_reg]) or not np.allclose(
        restored["classifier"].predict_proba(v)[:,1],probs[best_cls]):
        raise RuntimeError("model roundtrip mismatch")
    report={"schema_version":"0.8","dataset_hash":manifest["content_sha256"],
            "dataset_source_commit":manifest["source_commit"],"feature_version":FEATURE_VERSION,
            "features":list(FEATURE_NAMES),"versions":{k:version(k) for k in ("numpy","scikit-learn","xgboost","joblib")},
            "train_actions":len(tr),"validation_actions":len(va),"train_found":int(found.sum()),
            "train_known":int(known.sum()),"ranking":rank,"classification":classification,
            "selection":bundle["selected"],"decision":decision,
            "ranking_beats_handcrafted":rank[best_reg]["family_macro_pairwise"]>rank["handcrafted"]["family_macro_pairwise"],
            "model_sha256":hashlib.sha256((out/"development-model.joblib").read_bytes()).hexdigest(),
            "holdout_files_read":False,
            "limitations":"Development validation only. Conditional ranking uses observed FOUND labels; unknowns excluded from classification, retained in decision metrics. No end-to-end optimization or real-ship evidence."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/pilot-v3"))
    p.add_argument("--output",type=Path,default=Path("results/ml-pilot"))
    a=p.parse_args()
    print(json.dumps(train(a.dataset,a.output),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
