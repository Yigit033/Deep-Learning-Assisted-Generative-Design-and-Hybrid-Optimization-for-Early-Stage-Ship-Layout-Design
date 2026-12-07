"""Metadata-conditioned synthetic stress cases, never reconstructed real decks."""
import argparse,hashlib,json,statistics
from pathlib import Path
from random import Random
from math import ceil
from collections import defaultdict
from .real_sources import acquire,REVISION,ASSETS,LICENSE,SOURCE_URL
from .real_data_audit import audit_metadata
from .engineering import compile_engineering,RULE_VERSION
from .engineering_comparison import rect
from .model import Placement
from .metric_benchmark import execute
from .metric_rankers import MetricModels
from .suite import canonical_hash

VERSION="gunnerus-reported-area-challenge-v1"
ROOM_IDS=("wet_lab","dry_lab","washroom","data_room","master_cabin","cabin_a","cabin_b")
EXPECTED_NAMES=("Wet lab","Dry lab","Wardrobe / wash room","Data room","Master cabin","1-person cabin","1-person cabin")

def observations(data):
    summary,entries=audit_metadata(data)
    rows=[r for r in entries if r["deck"]=="1-Deck" and r["observed_area_m2"] is not None]
    if tuple(r["name"] for r in rows)!=EXPECTED_NAMES:raise ValueError("pinned 1-Deck inventory changed")
    return {"source_revision":REVISION,"source_blob":ASSETS["metadata"].git_blob,
            "source_url":SOURCE_URL,"license":LICENSE,"lineage":"gunnerus","deck":"1-Deck",
            "breadth_upper_bound_m":summary["dimensions_as_reported_m"]["breadth_moulded_m"],
            "length_upper_bound_m":summary["dimensions_as_reported_m"]["length_bpp_m"],
            "observations":[{"room_id":rid,"source_pointer":r["source_pointer"],"observed_area_m2":r["observed_area_m2"]}
                            for rid,r in zip(ROOM_IDS,rows)],
            "geometry_verified":False,"area_is_observation_not_requirement":True}

def shapes(area,depth_limit):
    """Declared rectangular approximation, never derive aspect ratio from area alone."""
    options=[]
    for w in range(2,17):
        for h in range(2,int(depth_limit*2)+1):
            a=w*h*.25
            if area<=a<=area*1.10+1e-9 and max(w,h)/min(w,h)<=4:
                options.append((w*.5,h*.5))
    if not options:raise ValueError("no rectangle within declared area approximation")
    return sorted(options,key=lambda x:(x[0]*x[1]-area,abs(x[0]-x[1]),x))

def scenario(obs,i):
    if not 0<=i<12:raise ValueError("challenge index")
    # All boundaries, room aspect ratios, corridors, fixed geometry and relationships are assumptions.
    # Vary independently of the real arrangement; do not infer its corridor or room position.
    lower,upper,cw=((4.,4.,1.),(3.5,4.,1.5),(4.,3.5,1.5))[i%3]
    width=lower+upper+cw
    if width>obs["breadth_upper_bound_m"]:raise ValueError("breadth assumption out of range")
    rows={r["room_id"]:r for r in obs["observations"]}
    sides=[["wet_lab","dry_lab","data_room"],["master_cabin","cabin_a","cabin_b","washroom"]]
    if i%2:sides[0].reverse();sides[1].reverse()
    selected={};options={};lengths=[]
    for side,names in enumerate(sides):
        depth=upper if side else lower
        for rid in names:
            opts=shapes(rows[rid]["observed_area_m2"],depth)
            # Always include the closest-area shape; vary declared witness shape.
            selected[rid]=opts[(i//3)%min(3,len(opts))]
            options[rid]=[selected[rid]]+[p for p in opts[:3] if p!=selected[rid]]
        lengths.append(sum(selected[r][0] for r in names))
    length=max(lengths)+2.+.5*(i//6)
    if length>obs["length_upper_bound_m"]:raise ValueError("length assumption out of range")
    raw={"id":f"gunnerus-area-surrogate-{i:02d}","source_kind":"synthetic_design_demo","units":"m","delta_m":.5,
         "boundary":rect(0,0,length,width),"circulation":rect(0,lower,length,cw),
         "exclusions":[],"access_points_m":[[.25,lower+.25],[length-.25,lower+cw-.25]],
         "rooms":[],"relations":[],"required":[],"forbidden":[]}
    spec={"rule_version":RULE_VERSION,"basis":"synthetic_research_assumptions","corridor_min_width_m":cw,
          "zones":{"service":rect(0,0,length,lower),"accommodation":rect(0,lower+cw,length,upper)},"rooms":{}}
    witness=[];rng=Random(8917+i)
    for side,names in enumerate(sides):
        x=1.
        for rid in names:
            w,h=selected[rid];y=lower+cw if side else lower-h
            ax=int(x*2);ay=int((lower+cw-.5 if side else lower)*2)
            witness.append(Placement(rid,int(x*2),int(y*2),int(w*2),int(h*2),(ax,ay)))
            raw["rooms"].append({"id":rid,"min_area_m2":rows[rid]["observed_area_m2"],
                                 "shapes_m":[list(p) for p in options[rid]]})
            spec["rooms"][rid]={"zone":"accommodation" if side else "service",
                                "min_side_m":min(min(p) for p in options[rid]),"min_contact_m":.8,
                                "max_corridor_path_m":length+cw}
            x+=w
        for a,b in zip(names,names[1:]):raw["relations"].append([a,b,rng.randint(1,5)])
        if i%3==2:raw["required"].append(names[:2])
    raw["relations"].append(["data_room","master_cabin",rng.randint(1,5)])
    c=compile_engineering(raw,spec);audit=c.validate(tuple(sorted(witness)))
    if not all(c.accepts(p) for p in witness):raise RuntimeError("witness rejected")
    errors=[(r["area_m2"]-rows[r["room_id"]]["observed_area_m2"])/rows[r["room_id"]]["observed_area_m2"]
            for r in audit["rooms"]]
    if any(e< -1e-9 or e>.10+1e-9 for e in errors):raise RuntimeError("area approximation outside tolerance")
    return c,{"scenario_id":c.scenario.id,"length_m":length,"width_m":width,"corridor_width_m":cw,
              "witness_verified":True,"max_witness_relative_area_excess":max(errors),
              "mean_witness_relative_area_excess":statistics.mean(errors),
              "contract_sha256":canonical_hash({"design":raw,"requirements":spec}),
              "real_geometry":False,"source_lineage":"gunnerus"}

def run(raw,out,models_dir,*,academic_noncommercial=False):
    if not academic_noncommercial:raise PermissionError("academic noncommercial acknowledgement required")
    import torch
    import ortools.sat.python.cp_model,pymoo.algorithms.moo.nsga2,pymoo.optimize
    torch.set_num_threads(1)
    path,provenance=acquire("metadata",Path(raw)/REVISION,academic_noncommercial=True)
    obs=observations(json.loads(path.read_text(encoding="utf-8")))
    models=MetricModels(models_dir,trusted=True)
    contracts=[scenario(obs,i) for i in range(12)]
    methods=("local","handcrafted","pairwise","gnn","nsga2")
    rows=[]
    for i,(c,case) in enumerate(contracts):
        for seed in (7,19):
            order=list(methods);Random(1009*i+seed).shuffle(order)
            for method in order:
                r,_=execute(c,models,method,"wall",.5,seed)
                # Aggregate provenance only; no restricted source-derived layouts or label files published.
                rows.append({"scenario_id":case["scenario_id"],"method":method,"seed":seed,
                             "hv":r["metrics"]["normalized_hypervolume"],"feasible":r["metrics"]["has_feasible"],
                             "first_feasible_s":r["first_feasible_s"],"elapsed_s":r["elapsed_s"],
                             "archive_size":r["metrics"]["archive_size"],"late_incumbents":r["late_incumbents"],
                             "audited_layouts":r["audited_returned_layouts"]})
        print(f"AREA_CHALLENGE_PROGRESS {i+1}/12",flush=True)
    summary={}
    for method in methods:
        rr=[r for r in rows if r["method"]==method];first=[r["first_feasible_s"] for r in rr if r["feasible"]]
        summary[method]={"runs":len(rr),"mean_hv":statistics.mean(r["hv"] for r in rr),
                         "feasible_runs":len(first),"median_first_s_success_only":statistics.median(first) if first else None,
                         "audited_layouts":sum(r["audited_layouts"] for r in rr)}
    report={"version":VERSION,"source_revision":REVISION,"source_provenance":provenance,"source_url":SOURCE_URL,
            "license":LICENSE,"source_lineages":1,"observed_room_count":len(obs["observations"]),
            "observed_area_total_m2":sum(r["observed_area_m2"] for r in obs["observations"]),
            "observed_area_range_m2":[min(r["observed_area_m2"] for r in obs["observations"]),max(r["observed_area_m2"] for r in obs["observations"])],
            "cases":[r for c,r in contracts],"model_digests":models.digests,"runs":rows,"summary":summary,
            "real_deck_geometry_admitted":0,"real_training_actions":0,"holdout_files_read":False,
            "note":"One real lineage; seven reported areas, upper bounds from main dimensions. All positions, widths, aspect ratios, corridors, relationships and envelope are synthetic assumptions. 10% rectangle rounding cap is a research assumption, not a regulatory tolerance. Correlated cases, not independent vessels. No real-world validation or training. Source CC BY-NC 4.0; academic noncommercial aggregate only."}
    out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("AREA_CHALLENGE "+json.dumps({k:v for k,v in report.items() if k not in ("runs","cases")},allow_nan=False),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("results/real-area-challenge"))
    p.add_argument("--models",type=Path,default=Path("results/metric-training"))
    a=p.parse_args();run(a.raw,a.output,a.models,academic_noncommercial=a.academic_noncommercial)
if __name__=="__main__":main()
