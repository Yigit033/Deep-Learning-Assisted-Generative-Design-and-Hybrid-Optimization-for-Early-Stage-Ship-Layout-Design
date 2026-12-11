"""Versioned single-deck concept project input and validated portfolio generation."""
import argparse,copy,hashlib,json,math,csv
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from .model import keys
from .engineering import compile_engineering
from .metric_geometry import polygon
from .hybrid import solve_hybrid
from .advanced import solve_nsga2
from .adaptive_policy import AdaptiveConfig
from .search import insert
from .metrics import archive_metrics
from .validator import objectives
from .suite import canonical_hash
from .concept_export import export_design

VERSION="concept-project-v1"
NETWORK_VERSION="concept-project-v2"
# v3: v2 whose rooms follow the deck. Each room is a grid rectangle clipped by
# the deck outline and fixed spaces, with an area range (min/max_area_m2),
# under rule contract metric-engineering-v2 (min_fill).
HULL_VERSION="concept-project-v3"
NETWORK_VERSIONS=(NETWORK_VERSION,HULL_VERSION)
# robust (product default): exact CP-SAT packing first, then constructive search,
# NSGA-II and Pareto repair. legacy, repair and nsga2 are kept unchanged so
# frozen thesis evaluations stay reproducible.
# blocks (experimental): robust whose exact phase first splits the deck into
# blocks separated by corridors and fixed spaces (``decompose``).
STRATEGIES=("robust","legacy","repair","nsga2","blocks")
HULL_SCOPE="Declared civilian single-deck concept geometry, fixed orthogonal corridor network; rooms are grid rectangles clipped by the deck outline and fixed spaces (straight bulkheads, outboard side following the hull); no certification."
SCOPE="Civilian single-deck concept design, declared geometry and requirements only. Fixed rectangular corridor and rectangular rooms. No ship-class, escape, stability or structural certification."

def compile_project(project):
    if not isinstance(project,dict):raise ValueError("project object required")
    version=project.get("version")
    if version not in (VERSION,)+NETWORK_VERSIONS:raise ValueError("unsupported project schema")
    expanded=version in NETWORK_VERSIONS
    keys(project,("version","design","requirements","corridor_segments") if expanded else ("version","design","requirements"))
    if expanded and (not isinstance(project["corridor_segments"],list) or not project["corridor_segments"]):
        raise ValueError("v2 requires explicit nonempty corridor_segments")
    raw=project["design"];spec=project["requirements"]
    keys(raw,("id","source_kind","units","delta_m","boundary","circulation","exclusions","access_points_m","rooms","relations","required","forbidden"))
    if raw["source_kind"]!="declared_concept_design":raise ValueError("explicit declared concept geometry required; real source admission is separate")
    if not isinstance(raw["rooms"],list):raise ValueError("room program must be a list")
    hull=version==HULL_VERSION
    for r in raw["rooms"]:keys(r,("id","min_area_m2","max_area_m2","shapes_m") if hull else ("id","min_area_m2","shapes_m"))
    c=compile_engineering(raw,spec,corridor_segments=project["corridor_segments"] if expanded else None,expanded=expanded,hull=hull)
    if hull:
        if sum(r["min_area_m2"] for r in raw["rooms"])>c.mapping["available_grid_area_m2"]+1e-7:
            raise ValueError("room minimum areas exceed grid capacity")
    elif sum(r.min_area_cells for r in c.scenario.rooms)>c.mapping["available_grid_area_m2"]/c.scenario.delta_m**2+1e-7:
        raise ValueError("room minimum areas exceed grid capacity")
    return c

def generate(project,seconds,seed,models=None,*,strategy="legacy",design_preferences=None,block_guide=None):
    """Sequential multi-start portfolio; same absolute solver deadline across phases."""
    if strategy not in STRATEGIES:raise ValueError("unknown optimization strategy")
    network=project.get("version") in NETWORK_VERSIONS
    if strategy=="repair" and not network:raise ValueError("repair strategy requires network project")
    if models is not None and project.get("version")==HULL_VERSION:
        raise ValueError("learned rankers were trained on rectangular rooms; they are not admitted for rooms that follow the hull")
    if strategy=="nsga2" and models is not None:raise ValueError("NSGA-only strategy cannot accept learned models")
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<seconds<=120:
        raise ValueError("search budget must be positive and at most 120 seconds")
    if type(seed) is not int or not 0<=seed<=2**32-4:raise ValueError("invalid seed")
    t=perf_counter();c=compile_project(project);compile_s=perf_counter()-t;s=c.scenario
    if project["version"]==NETWORK_VERSION and models is not None:
        from .network_rankers import NetworkModels
        if not isinstance(models,NetworkModels):raise ValueError("frozen V2 models not admitted for expanded corridor-network projects")
    # Import cost excluded equally; reported separately. Frozen model is loaded by caller.
    t=perf_counter()
    import pymoo.optimize,pymoo.algorithms.moo.nsga2
    if models is not None:
        import torch
    if strategy in ("robust","blocks"):
        from ortools.sat.python import cp_model  # noqa: F401  first import is ~1 s; keep it out of the budget
    warm_s=perf_counter()-t
    plan=(("local",.25),("nsga2",.75)) if models is None else (("local",.20),("pairwise",.25),("gnn",.25),("nsga2",.30))
    if strategy=="repair":plan=(("local",.20),("nsga2",.40),("repair",.40))
    elif strategy=="nsga2":plan=(("nsga2",1.),)
    elif strategy=="robust":
        guide="local" if models is None else "pairwise"
        # Exact packing first: it stops after a few structurally different
        # feasible designs (well under a second on ordinary programmes) or at
        # half the budget on tightly packed ones. Unused time flows onward to
        # constructive search, NSGA-II and Pareto repair.
        plan=(("pack",.50),(guide,.10),("nsga2",.10),("repair",.30)) if network else (("pack",.50),(guide,.20),("nsga2",.30))
    elif strategy=="blocks":
        guide="local" if models is None else "pairwise"
        # Block decomposition first; monolithic packing only if it found nothing
        # and proved nothing. A proof of infeasibility ends the search.
        plan=(("decompose",.30),("pack",.20),(guide,.10),("nsga2",.10),("repair",.30)) if network else (("decompose",.30),("pack",.20),(guide,.20),("nsga2",.30))
    config=AdaptiveConfig(local_first=False,diverse_shortlist=True,total_fraction=.35,max_pair_checks=200000,call_limit_s=.12) if network else AdaptiveConfig(local_first=False,diverse_shortlist=True,total_fraction=.35)
    pool=None
    if design_preferences is not None:
        from .design_intelligence import ObservedPool,preferences
        preferences(design_preferences);pool=ObservedPool()
    front={};origins={};phases=[];events=[];first=None;decomposed=None
    start=perf_counter();deadline=start+seconds;fraction=0.
    for i,(method,share) in enumerate(plan):
        fraction+=share;cutoff=min(deadline,start+seconds*fraction)
        remaining=cutoff-perf_counter()
        if remaining<=0:
            phases.append({"method":method,"status":"SKIPPED_DEADLINE","successful_ai_calls":0,"late_incumbents":0})
            continue
        if decomposed=="INFEASIBLE" or (method=="pack" and decomposed=="FOUND"):
            phases.append({"method":method,"status":"SKIPPED_DECOMPOSED","successful_ai_calls":0,"late_incumbents":0})
            continue
        phase_start=perf_counter();late=0;phase_front={}
        def observe(elapsed,q,layout):
            nonlocal first,late
            t=perf_counter()
            if t>cutoff or t>deadline:
                late+=1;return
            # Solver callbacks occur only after independent validity checks.
            insert(phase_front,q,layout)
            if first is None:first=t-start
            if pool is not None:pool.add(q,layout,method,t-start)
            insert(front,q,layout)
            if front.get(q) is layout:
                origins[q]=method
                events.append({"elapsed_s":t-start,"method":method,"objectives":list(q)})
        if method=="decompose":
            from .decompose import solve_decomposed
            # block_guide (research): a (room, block) scorer that orders the master, see assignment_model.
            r=solve_decomposed(c,max(1e-9,cutoff-perf_counter()),seed+i,max_designs=3,on_incumbent=observe,guide=block_guide)
            decomposed="FOUND" if r.archive else ("INFEASIBLE" if r.status=="INFEASIBLE" else None)
        elif method=="pack":
            from .packing import solve_pack
            r=solve_pack(c,max(1e-9,cutoff-perf_counter()),seed+i,max_designs=3,on_incumbent=observe)
        elif method=="repair":
            seeds=tuple(sorted(front.items()))
            from .neighborhood import solve_repair
            rankers=() if models is None else (models.ranker(c,"pairwise"),models.ranker(c,"gnn"))
            r=solve_repair(c,seeds,max(1e-9,cutoff-perf_counter()),seed+i,rankers=rankers,on_incumbent=observe)
        elif method=="nsga2":
            r=solve_nsga2(s,32,100000,seed+i,seconds=max(1e-9,cutoff-perf_counter()),constraints=c,on_incumbent=observe)
        else:
            policy="local" if method=="local" else ("ml" if method=="pairwise" else "gnn")
            ranker=None if method=="local" else models.ranker(c,method)
            r=solve_hybrid(s,policy,ranker=ranker,seconds=max(1e-9,cutoff-perf_counter()),budget=10**12,
                           seed=seed+i,optimized=True,constraints=c,on_incumbent=observe,
                           adaptive=config if ranker is not None else None)
            if r.work["fallback_count"]:raise RuntimeError("unexpected silent fallback")
        phases.append({"method":method,"allocated_s":remaining,"elapsed_s":perf_counter()-phase_start,
                       "status":r.status,"strict_archive_size":len(phase_front),"late_incumbents":late,
                       "successful_ai_calls":r.work.get("adaptive_rank_success",0),"work":r.work})
    search_s=perf_counter()-start
    archive=tuple(sorted(front.items()));audit_start=perf_counter()
    designs=[]
    for i,(q,layout) in enumerate(archive):
        if objectives(s,layout)!=q:raise RuntimeError("objective mismatch")
        audit=c.validate(layout)
        if not audit["engineering_pass"]:raise RuntimeError("engineering audit failed")
        occupied=sum(r["area_m2"] for r in audit["rooms"])
        weight=sum(w for _,_,w in s.relations)
        designs.append({"id":f"design-{i+1:03d}","origin_method":origins[q],"objectives":list(q),
                        "weighted_mean_access_m":q[0]*s.delta_m/weight if weight else None,
                        "bounding_box_gap_m2":q[1]*s.delta_m**2,
                        "room_area_m2":occupied,
                        "available_area_occupancy":occupied/c.mapping["available_continuous_area_m2"],
                        "placements":[asdict(p) for p in layout],"audit":audit})
    report={"version":project["version"],"optimization_strategy":strategy,"phase_plan":[list(v) for v in plan],"project_sha256":canonical_hash(project),"scope":SCOPE if project["version"]==VERSION else HULL_SCOPE if project["version"]==HULL_VERSION else "Declared civilian single-deck concept geometry, fixed orthogonal corridor network and rectangular rooms; no certification.","seed":seed,
            "circulation_network":c.circulation_network,"learned_policy_admitted":models is not None,
            "declared_project":True,"verified_real_vessel":False,"model_digests":models.digests if models is not None else None,
            "search_budget_s":seconds,"search_elapsed_s":search_s,"compile_s":compile_s,"warm_import_s":warm_s,
            "first_feasible_s":first,"audit_s":perf_counter()-audit_start,"mapping":c.mapping,
            "room_count":len(s.rooms),"grid_cells":s.width*s.height,
            "status":"FEASIBLE_ALTERNATIVES" if designs else "NO_FEASIBLE_FOUND_WITHIN_BUDGET",
            "metrics":archive_metrics(s,archive),"phases":phases,"events":events,"designs":designs,
            "notes":["Search budget excludes compilation, import/model load and final audits/exports. Cooperative deadline, not hard realtime.",
                     "Pareto representatives of observed designs, not global optimality proof. Bounding-box gap is not unused usable area.",
                     "Early learned ranking is experimental. No model benefit asserted from this portfolio."] }
    if pool is not None:
        from .design_intelligence import build
        t=perf_counter();report["design_intelligence"],_=build(c,archive,pool,design_preferences)
        report["intelligence_s"]=perf_counter()-t
    return c,archive,report

def run(project,output,seconds=10.,seed=7,models=None,*,strategy="legacy",design_preferences=None):
    output=Path(output)
    if output.exists():raise FileExistsError("choose a new output directory")
    c,archive,report=generate(project,seconds,seed,models,strategy=strategy,design_preferences=design_preferences)
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        p=Path(tmp)/"bundle";p.mkdir()
        start=perf_counter()
        (p/"project.json").write_text(json.dumps(project,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        for row,(_,layout) in zip(report["designs"],archive):
            row["exports"]=export_design(c,layout,p,row["id"])
        with (p/"alternatives.csv").open("w",newline="",encoding="utf-8") as f:
            cols=["id","origin_method","weighted_mean_access_m","bounding_box_gap_m2","room_area_m2","available_area_occupancy"]
            w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
            for row in report["designs"]:w.writerow({k:row[k] for k in cols})
        if "design_intelligence" in report:
            from .design_intelligence import html_report
            from .learning_data import decode_placement
            intel=report["design_intelligence"];existing={v["id"]:v["exports"] for v in report["designs"]}
            for row in intel["alternatives"]:
                did=row["id"]
                if did in existing:row["exports"]=existing[did]
                elif did in intel["shortlist_ids"]:
                    row["exports"]=export_design(c,tuple(map(decode_placement,row["placements"])),p,did)
            (p/"design-intelligence.json").write_text(json.dumps(intel,indent=2,allow_nan=False)+"\n",encoding="utf-8")
            (p/"design-intelligence.html").write_text(html_report(intel),encoding="utf-8")
            with (p/"design-intelligence.csv").open("w",newline="",encoding="utf-8") as f:
                cols=["id","preference_rank","preference_loss","pareto_representative","dominated_on_original_objectives","unallocated_m2","largest_free_component_m2","weighted_mean_relationship_path_m","max_room_endpoint_path_m"]
                w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
                for row in intel["alternatives"]:
                    data={**row,**row["assessment"]["area"],**row["assessment"]["access"]}
                    w.writerow({k:data[k] for k in cols})
        report["export_s"]=perf_counter()-start
        (p/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        manifest={q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in sorted(p.iterdir()) if q.is_file()}
        (p/"manifest.json").write_text(json.dumps({"file_sha256":manifest},indent=2)+"\n",encoding="utf-8")
        p.rename(output)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--seconds",type=float,default=10.);p.add_argument("--seed",type=int,default=7)
    p.add_argument("--preferences",type=Path,help="optional design preference JSON; produces intelligence report and diverse shortlist")
    p.add_argument("--strategy",choices=STRATEGIES,default="robust")
    p.add_argument("--models",type=Path);p.add_argument("--trusted-models",action="store_true")
    a=p.parse_args();models=None
    project=json.loads(a.project.read_text(encoding="utf-8"))
    if a.models is not None:
        if project.get("version")==NETWORK_VERSION:
            from .network_rankers import NetworkModels
            models=NetworkModels(a.models,trusted=a.trusted_models)
        else:
            from .metric_rankers import MetricModels
            models=MetricModels(a.models,trusted=a.trusted_models)
    elif a.trusted_models:p.error("--trusted-models requires --models")
    prefs=json.loads(a.preferences.read_text(encoding="utf-8")) if a.preferences else None
    r=run(project,a.output,a.seconds,a.seed,models,strategy=a.strategy,design_preferences=prefs)
    print("CONCEPT_RESULT "+json.dumps({k:r[k] for k in ("room_count","grid_cells","status","search_elapsed_s","first_feasible_s","metrics","phases","designs")},allow_nan=False),flush=True)
if __name__=="__main__":main()
