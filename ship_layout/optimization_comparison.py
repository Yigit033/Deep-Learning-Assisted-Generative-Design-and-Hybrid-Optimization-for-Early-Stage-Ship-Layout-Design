"""Matched development comparison, actual CAD bundles and immutable report."""
import argparse,json,statistics,hashlib
from pathlib import Path
from random import Random
from .concept_project import run
from .network_data import project
from .network_rankers import NetworkModels
from .suite import canonical_hash

METHODS=("nsga2","legacy_classic","legacy_ai","repair_classic","repair_ai")
SEEDS=(7,19)
def compare(model_dir,out):
    import torch
    torch.set_num_threads(1)
    models=NetworkModels(model_dir,trusted=True)
    training=json.loads((Path(model_dir)/"training.json").read_text())
    cases=[("product24",json.loads(Path("examples/concept_project_24_network.json").read_text()),12.),
           ("product32",json.loads(Path("examples/concept_project_32_network.json").read_text()),24.),
           ("new18",project(18),10.),("new19",project(19),14.)]
    dataset=json.loads((Path(model_dir)/"dataset.json").read_text())
    if canonical_hash(dataset)!=training["protocol"]["dataset_hash"]:raise ValueError("network training dataset mismatch")
    train_ids={p["design"]["id"] for ps in dataset["cases"].values() for p in ps}
    if any(p["design"]["id"] in train_ids for _,p,_ in cases):raise ValueError("development identity overlap")
    protocol={"version":"pareto-neighborhood-dev-v1","model_digests":models.digests,"training_protocol":training["protocol_sha256"],
              "cases":[{"name":name,"project_hash":canonical_hash(p),"seconds":s} for name,p,s in cases],
              "methods":list(METHODS),"seeds":list(SEEDS),"repair_shares":[.2,.4,.4],
              "notes":"Fixed development protocol, not blind test; two known product examples and two new parametric roots from same generator. No final holdout. Search only, same per-case wall budget, cold compile/model load/export excluded and measured separately."}
    out.mkdir(parents=True,exist_ok=True)
    blocks=[(name,p,s,seed) for name,p,s in cases for seed in SEEDS]
    Random(809).shuffle(blocks);rows=[]
    for i,(name,p,s,seed) in enumerate(blocks):
        methods=list(METHODS);Random(809+i).shuffle(methods)
        for method in methods:
            use=models if method.endswith("_ai") else None
            strategy="nsga2" if method=="nsga2" else method.split("_")[0]
            dest=out/"bundles"/f"{name}-{seed}-{method}"
            r=run(p,dest,s,seed,use,strategy=strategy)
            for k,v in json.loads((dest/"manifest.json").read_text())["file_sha256"].items():
                if hashlib.sha256((dest/k).read_bytes()).hexdigest()!=v:raise RuntimeError("bundle digest mismatch")
            if any(e["elapsed_s"]>s for e in r["events"]):raise RuntimeError("late accepted event")
            if not all(d["audit"]["engineering_pass"] and d["exports"]["dxf_roundtrip_pass"] for d in r["designs"]):raise RuntimeError("invalid design output")
            repair=next((x.get("work",{}) for x in r["phases"] if x["method"]=="repair"),{})
            row={"case":name,"seed":seed,"method":method,"seconds":s,"hv":r["metrics"]["normalized_hypervolume"],
                 "feasible":r["metrics"]["has_feasible"],"first_s":r["first_feasible_s"],"designs":len(r["designs"]),
                 "representative_diversity":r["metrics"]["representative_diversity"],
                 "best_access_raw":r["metrics"]["best_access_raw"],"best_gap_raw":r["metrics"]["best_gap_raw"],
                 "elapsed_s":r["search_elapsed_s"],"compile_s":r["compile_s"],"audit_s":r["audit_s"],"export_s":r["export_s"],
                 "ai_calls":sum(x["successful_ai_calls"] for x in r["phases"]),
                 "late_incumbents":sum(x["late_incumbents"] for x in r["phases"]),
                 "repair_neighborhoods":repair.get("neighborhoods",0),"repair_improvements":repair.get("validated_improvements",0),
                 "repair_ranking_s":repair.get("ranking_s",0.),"repair_completed":repair.get("completed_candidates",0),
                 "bundle":str(dest.relative_to(out))}
            rows.append(row);print("OPTIMIZATION_RUN "+json.dumps(row,allow_nan=False),flush=True)
    summary=[]
    for m in METHODS:
        rr=[r for r in rows if r["method"]==m]
        summary.append({"method":m,"runs":len(rr),"feasible_runs":sum(r["feasible"] for r in rr),
                        "macro_hv":statistics.mean(r["hv"] for r in rr),
                        "restricted_mean_first_s":statistics.mean(r["first_s"] if r["first_s"] is not None else r["seconds"] for r in rr),
                        "ai_calls":sum(r["ai_calls"] for r in rr),"audited_designs":sum(r["designs"] for r in rr),
                        "repair_improvements":sum(r["repair_improvements"] for r in rr),
                        "overruns":sum(r["elapsed_s"]>r["seconds"]+max(.01,.05*r["seconds"]) for r in rr)})
    paired=[]
    for a,b in (("repair_ai","repair_classic"),("repair_ai","legacy_ai"),("repair_ai","nsga2"),("repair_classic","legacy_classic")):
        aa={(r["case"],r["seed"]):r["hv"] for r in rows if r["method"]==a};bb={(r["case"],r["seed"]):r["hv"] for r in rows if r["method"]==b}
        ds=[aa[k]-bb[k] for k in sorted(aa)]
        paired.append({"method":a,"baseline":b,"mean_delta_hv":statistics.mean(ds),
                       "wins":sum(d>1e-9 for d in ds),"ties":sum(abs(d)<=1e-9 for d in ds),"losses":sum(d< -1e-9 for d in ds)})
    report={"protocol":protocol,"protocol_sha256":canonical_hash(protocol),"runs":rows,"summary":summary,"paired":paired,
            "real_geometry_used":False,"final_holdout_read":False,"default_promotion":False}
    (out/"comparison.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("OPTIMIZATION_SUMMARY "+json.dumps({k:report[k] for k in ("summary","paired","protocol_sha256")},allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--models",type=Path,default=Path("results/network-learning"));p.add_argument("--output",type=Path,default=Path("results/optimization-comparison"))
    a=p.parse_args();compare(a.models,a.output)
if __name__=="__main__":main()
