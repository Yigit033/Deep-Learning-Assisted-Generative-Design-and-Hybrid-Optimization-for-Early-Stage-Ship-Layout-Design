"""Frozen evaluation, no fitting or model selection. Synthetic only."""
import argparse,hashlib,json,math,statistics,os
from collections import Counter,defaultdict
from pathlib import Path
from random import Random
from dataclasses import asdict
from .suite import canonical_hash
from .model import Placement
from .concept_project import compile_project,generate,NETWORK_VERSION
from .engineering_comparison import rect
from .metric_geometry import polygon
from .metrics import reference_point
from .validator import objectives
from .learning_data import decode_placement
from .ml_baseline import ranking_metrics,decision_metrics,classification_metrics
from .tabular_features import heuristic

VERSION="frozen-scientific-evaluation-v1"
DATA_HASH="18ebf47da768c67461d2fc1824adb5eec9a5a800e5a1035a34b57a3fcecc3104"
CURVE_HASH="8d2112a47aa99c5c562c6365f97d086c4dcc762027b0efbdbde93dfe19ede2dd"
CURVE_DIGESTS={"pairwise.json":"040fd467dda7a4a37d0ae34e79944b3da1daae64d51b824917608417385a7b27",
 "graph.pt":"00d051e17283eb22a8d0e33fe70df7913dbeb4c1b75dbc0665360be8d69011cc",
 "no_edges.pt":"3339858dd1d33eb4febe1f2e1f5eadcdfce283819bdaa3317698dc2ebeb0479f",
 "tabular.pt":"3ca0ff4f803e8cc802a39378bec7dde048404d6a5ee6499fd76337680ecefcbe"}
NETWORK_DIGESTS={"pairwise.json":"73b572568acd07600b93e888559c17f40e185fa6aa1cbb4f581b973ef518ebe0",
 "graph.pt":"164eb042331ed8871016cce1aa9765a1f643dc5fcb825e0f97d4e3108947ba10",
 "no_edges.pt":"133d813d0e0e1d9acd5a94db722c6b2207c8adf7468f8fc6480188555dcb8a60",
 "tabular.pt":"4ce7f7ccd25b6dec8153c82d176b91f2d046627cd03cb4d273862d9079d46e41"}
METHODS=("nsga2","legacy_classic","legacy_ai","repair_classic","repair_ai")
SEEDS=(7,19)
# Entire matrix is specified before any new solver results are inspected.
# Length, width, vertical branch starts, search seconds.
CASES=((24,10,(8,),6.),(28,12,(12,),8.),(30,10,(8,20),8.),(32,14,(10,22),10.),
       (34,12,(10,24),10.),(36,14,(12,26),12.),(40,12,(14,28),12.),(44,14,(14,30),14.))

def verify_hashes(root,expected):
    for name,digest in expected.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:
            raise ValueError("frozen file digest mismatch: "+name)

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def read_split(root,m,split,kinds):
    rows={}
    for kind in kinds:
        name=f"{split}.{kind}.jsonl"
        verify_hashes(root,{name:m["file_sha256"][name]})
        rows[kind]=[json.loads(line) for line in (root/name).read_text().splitlines()]
        if any(r["split"]!=split for r in rows[kind]):raise ValueError("split identity mismatch")
    return rows

def heldout_records(sub):
    from .engineering_feature_audit import encode_split
    from .engineering import compile_engineering
    from .dataset import audit_labels
    audit_labels(sub["cases"],sub["groups"])
    enc,n,t=encode_split(sub)
    if n!=t or n!=len(enc) or n==0:raise ValueError("feature audit incomplete")
    key=lambda state,action:(state,canonical_hash(action))
    by={key(r["state_id"],r["action"]):r for r in enc}
    if len(by)!=n:raise ValueError("duplicate heldout feature key")
    contracts={r["scenario"]["id"]:compile_engineering(r["design"],r["requirements"]) for r in sub["cases"]}
    out=[]
    for g in sub["groups"]:
        c=contracts[g["scenario_id"]];ref=reference_point(c.scenario)
        for a in g["actions"]:
            x=by.pop(key(g["state_id"],a["action"]));l=a["label"]
            if x["scenario_id"]!=g["scenario_id"] or x["x"][:26]!=a["features"]:raise ValueError("feature join mismatch")
            if l["outcome"]=="FOUND":
                if not c.validate(tuple(map(decode_placement,l["best_layout"])))["engineering_pass"]:raise ValueError("witness audit")
            out.append({"group":g["state_id"],"family":g["family_id"],"scenario":g["scenario_id"],
                        "x":x["x"],"graph":x["graph"],"outcome":l["outcome"],
                        "cost":l["cost_numerator"]/(ref[0]*ref[1]) if l["outcome"]=="FOUND" else None})
    if by or len(out)!=n:raise ValueError("unmatched heldout features")
    return out

def offline(root,models,out):
    import torch
    from .metric_graph_model import MetricGNN
    from .metric_rank_learning import predict
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    m=json.loads((root/"manifest.json").read_text())
    if m["content_sha256"]!=DATA_HASH or canonical_hash({k:v for k,v in m.items() if k not in ("source_commit","python","content_sha256")})!=DATA_HASH:
        raise ValueError("frozen dataset mismatch")
    r=json.loads((models/"report.json").read_text());p=r["protocol"]
    if r["protocol_sha256"]!=CURVE_HASH or canonical_hash(p)!=CURVE_HASH or p["dataset_hash"]!=DATA_HASH or r["checkpoints"]!=CURVE_DIGESTS or r["holdout_files_read"]:
        raise ValueError("frozen training report mismatch")
    verify_hashes(models,CURVE_DIGESTS)
    # Only development case metadata for separation audit, never fit on these or on heldout.
    data={s:read_split(root,m,s,("cases",) if s in ("train","validation") else ("cases","groups"))
          for s in ("train","validation","test","ood")}
    for a,b in __import__("itertools").combinations(data,2):
        for k in ("family_id","template_group"):
            if {v[k] for v in data[a]["cases"]}&{v[k] for v in data[b]["cases"]}:raise ValueError("geometry split overlap")
    cp=json.loads((models/"pairwise.json").read_text())
    if cp["protocol_sha256"]!=CURVE_HASH:raise ValueError("linear provenance mismatch")
    coef=cp["state"]["coef"];bias=cp["state"]["bias"]
    if len(coef)!=44 or not all(math.isfinite(v) for v in [*coef,bias]):raise ValueError("invalid linear state")
    neural={}
    for mode in ("graph","no_edges","tabular"):
        cp=torch.load(models/(mode+".pt"),weights_only=True,map_location="cpu")
        if cp["protocol_sha256"]!=CURVE_HASH or cp["mode"]!=mode:raise ValueError("neural provenance mismatch")
        st=cp["state_dict"];net=MetricGNN(mode,*(st[k] for k in ("tm","ts","nm","ns","em","es")))
        net.load_state_dict(st,strict=True);net.eval();neural[mode]=net
    results={}
    for split in ("test","ood"):
        rows=heldout_records(data[split])
        if len(rows)!=m["split_counts"][split]["actions"]:raise ValueError("heldout count mismatch")
        scores={"uniform":[0.]*len(rows),"handcrafted":[heuristic(r["x"][:26]) for r in rows],
                "pairwise":[sum(a*b for a,b in zip(r["x"],coef))+bias for r in rows]}
        probs={}
        for mode,net in neural.items():scores[mode],probs[mode]=predict(net,rows)
        metrics={}
        for mode,ss in scores.items():
            if len(ss)!=len(rows) or not all(math.isfinite(v) for v in ss):raise ValueError("invalid inference")
            metrics[mode]={"ranking":ranking_metrics(rows,ss),"decision":decision_metrics(rows,ss)}
            if mode in probs:
                known={r["outcome"] for r in rows if r["outcome"]!="UNKNOWN_BUDGET"}
                metrics[mode]["classification"]=classification_metrics(rows,probs[mode]) if len(known)==2 else None
        results[split]={"actions":len(rows),"groups":len({r["group"] for r in rows}),
                        "families":len({r["family"] for r in rows}),"geometry_components":len({r["template_group"] for r in data[split]["cases"]}),
                        "outcomes":dict(Counter(r["outcome"] for r in rows)),"models":metrics}
    report={"version":VERSION,"dataset_sha256":DATA_HASH,"training_protocol_sha256":CURVE_HASH,"checkpoint_hashes":CURVE_DIGESTS,
            "source_commit":os.environ.get("GITHUB_SHA","local"),"splits":results,"fitting_performed":False,"real_vessel_validation":False,
            "note":"Previously sequestered synthetic test/OOD files; bounded teacher labels are not exact global optima. Seed 7 frozen checkpoint only. No result-dependent tuning."}
    save(out/"heldout.json",report);print("FINAL_HELDOUT "+json.dumps(report,allow_nan=False),flush=True)

def dense_case(index):
    """Constructive witness for dense civilian programs; never passed to solver."""
    from shapely.ops import unary_union
    L,W,branches,seconds=CASES[index];cy=W/2-1;cw=2
    segments=[rect(0,cy,L,cw)]+[rect(x,0,2,W) for x in branches]
    hall={"shell":[list(p) for p in unary_union([polygon(v) for v in segments]).exterior.coords],"holes":[]}
    spans=list(zip([0]+[x+2 for x in branches],list(branches)+[L]))
    zones={};rooms=[];rules={};witness=[];relations=[];required=[]
    bay_ids=[]
    for side in range(2):
        height=cy-.5; y=.5 if side==0 else cy+cw
        for i,(a,b) in enumerate(spans):
            zone=f"bay-{side}-{i}"
            zones[zone]=rect(a,0 if side==0 else cy+cw,b-a,cy)
            n=max(1,int((b-a)//3.5));width=math.floor(2*((b-a)/n-.5))/2
            group=[]
            for j in range(n):
                rid=f"r{len(rooms):02d}";x=a+j*width;group.append(rid)
                shapes=[[width,height]]
                if width!=height:shapes.append([height,width])
                rooms.append({"id":rid,"min_area_m2":width*height,"shapes_m":shapes})
                rules[rid]={"zone":zone,"min_side_m":min(width,height),"min_contact_m":1.5,"max_corridor_path_m":L+W}
                witness.append(Placement(rid,round(x*2),round(y*2),round(width*2),round(height*2),
                                         (round(x*2),round(cy*2) if side==0 else round((cy+cw)*2)-1)))
            for a0,b0 in zip(group,group[1:]):relations.append([a0,b0,3])
            if len(group)>=2:required.append(group[:2])
            bay_ids.append(group)
    for i in range(len(spans)):
        for a,b in zip(bay_ids[i],bay_ids[i+len(spans)]):relations.append([a,b,2])
    raw={"id":f"frozen-dense-{index:02d}","source_kind":"declared_concept_design","units":"m","delta_m":.5,
         "boundary":rect(0,0,L,W),"circulation":hall,"exclusions":[rect(0,0,.5,.5)],
         "access_points_m":[[.25,cy+.25],[L-.25,cy+cw-.25]],"rooms":rooms,"relations":relations,"required":required,"forbidden":[]}
    project={"version":NETWORK_VERSION,"design":raw,"requirements":{"rule_version":"metric-engineering-v1","basis":"declared_project_requirements",
             "corridor_min_width_m":2,"zones":zones,"rooms":rules},"corridor_segments":segments}
    c=compile_project(project);witness=tuple(sorted(witness))
    audit=c.validate(witness)
    if not audit["engineering_pass"]:raise ValueError("constructive witness invalid")
    density=sum(r["area_m2"] for r in audit["rooms"])/c.mapping["available_continuous_area_m2"]
    if density<.60:raise ValueError("predeclared density target unmet")
    return project,{"rooms":len(rooms),"density":density,"grid_cells":c.scenario.width*c.scenario.height,
                    "project_sha256":canonical_hash(project),"witness_objectives":list(objectives(c.scenario,witness)),"seconds":seconds}

def paired(rows,a,b):
    aa={(r["case"],r["seed"]):r["hv"] for r in rows if r["method"]==a}
    bb={(r["case"],r["seed"]):r["hv"] for r in rows if r["method"]==b}
    if set(aa)!=set(bb) or not aa:raise ValueError("incomplete paired blocks")
    groups=defaultdict(list)
    for k in sorted(aa):groups[k[0]].append(aa[k]-bb[k])
    ds=[statistics.mean(v) for v in groups.values()]
    rng=Random(90411);boot=sorted(statistics.mean(rng.choices(ds,k=len(ds))) for _ in range(5000))
    return {"method":a,"control":b,"mean_delta_hv":statistics.mean(ds),"root_count":len(ds),
            "root_deltas":dict(zip(groups,ds)),"root_wins":sum(v>1e-9 for v in ds),
            "root_ties":sum(abs(v)<=1e-9 for v in ds),"root_losses":sum(v< -1e-9 for v in ds),
            "descriptive_cluster_bootstrap_95":[boot[125],boot[4874]]}

def online(models_dir,out):
    import torch
    from .network_rankers import NetworkModels
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    verify_hashes(models_dir,NETWORK_DIGESTS);models=NetworkModels(models_dir,trusted=True)
    if models.digests!=NETWORK_DIGESTS:raise ValueError("network freeze mismatch")
    cases=[dense_case(i) for i in range(len(CASES))]
    dataset=json.loads((models_dir/"dataset.json").read_text());tr=json.loads((models_dir/"training.json").read_text())
    if canonical_hash(dataset)!=tr["protocol"]["dataset_hash"]:raise ValueError("training dataset digest mismatch")
    # Compare actual corridor/boundary geometry, not just IDs; not a near-duplicate proof.
    def signature(p):return canonical_hash([p["design"]["boundary"],p["design"]["circulation"]])
    seen={signature(p) for ps in dataset["cases"].values() for p in ps}
    signatures=[signature(p) for p,_ in cases]
    if len(set(signatures))!=len(cases) or set(signatures)&seen:raise ValueError("exact geometry overlap")
    protocol={"version":VERSION,"source_commit":os.environ.get("GITHUB_SHA","local"),"methods":list(METHODS),"seeds":list(SEEDS),
              "cases":[m for _,m in cases],"checkpoint_hashes":NETWORK_DIGESTS,"primary":"repair_ai vs repair_classic",
              "note":"Fresh dense synthetic cases, not external validation; shared generator and only eight roots. No fitting, no tuning. Equal search budgets, not equal total end-to-end time."}
    save(out/"protocol.json",protocol)
    blocks=[(i,seed) for i in range(len(cases)) for seed in SEEDS];Random(9021).shuffle(blocks)
    rows=[]
    for j,(i,seed) in enumerate(blocks):
        p,meta=cases[i];methods=list(METHODS);Random(9021+j).shuffle(methods)
        for method in methods:
            strategy="nsga2" if method=="nsga2" else method.split("_")[0]
            c,archive,r=generate(p,meta["seconds"],seed,models if method.endswith("_ai") else None,strategy=strategy)
            if not all(d["audit"]["engineering_pass"] for d in r["designs"]) or any(e["elapsed_s"]>meta["seconds"] for e in r["events"]):raise RuntimeError("invalid retained result")
            row={"case":i,"seed":seed,"method":method,"hv":r["metrics"]["normalized_hypervolume"],"feasible":r["metrics"]["has_feasible"],
                 "first_s":r["first_feasible_s"],"seconds":meta["seconds"],"elapsed_s":r["search_elapsed_s"],
                 "compile_s":r["compile_s"],"audit_s":r["audit_s"],"ai_calls":sum(v["successful_ai_calls"] for v in r["phases"]),
                 "designs":len(archive),"diversity":r["metrics"]["representative_diversity"]}
            save(out/"runs"/f"{i}-{seed}-{method}.json",{"result":row,"report":r});rows.append(row)
            print("FINAL_RUN "+json.dumps(row,allow_nan=False),flush=True)
    summary=[]
    for method in METHODS:
        rr=[r for r in rows if r["method"]==method]
        summary.append({"method":method,"runs":len(rr),"feasible_runs":sum(r["feasible"] for r in rr),"macro_hv":statistics.mean(r["hv"] for r in rr),
                        "restricted_mean_first_s":statistics.mean(r["first_s"] if r["first_s"] is not None else r["seconds"] for r in rr),
                        "ai_calls":sum(r["ai_calls"] for r in rr),"audited_designs":sum(r["designs"] for r in rr),
                        "overruns":sum(r["elapsed_s"]>r["seconds"]*1.05 for r in rr)})
    report={"protocol_sha256":canonical_hash(protocol),"runs":rows,"summary":summary,
            "paired":[paired(rows,a,b) for a,b in (("repair_ai","repair_classic"),("repair_ai","nsga2"),("repair_ai","legacy_ai"),("repair_classic","legacy_classic"))],
            "real_vessel_validation":False,"fitting_performed":False,"default_promotion":False}
    save(out/"online.json",report)
    print("FINAL_ONLINE "+json.dumps({k:v for k,v in report.items() if k!="runs"},allow_nan=False),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("offline","online"));p.add_argument("--models",type=Path,required=True)
    p.add_argument("--dataset",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    if a.mode=="offline":
        if a.dataset is None:p.error("--dataset required")
        offline(a.dataset,a.models,a.output)
    else:online(a.models,a.output)
if __name__=="__main__":main()
