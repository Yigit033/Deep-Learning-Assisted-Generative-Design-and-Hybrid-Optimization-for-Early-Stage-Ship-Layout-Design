"""Geometry-grouped metric curriculum and label-quality challenge.

No real geometry, no model training, no outcome-based split selection.
"""
import argparse
from collections import Counter,defaultdict
from itertools import combinations
import json
from pathlib import Path
from random import Random
from math import isfinite
from .metric_dataset import build,grid_dict,FEATURE_VERSION,SPLITS
from .engineering import compile_engineering,RULE_VERSION
from .engineering_comparison import rect
from .model import Placement
from .dataset_quality import _mirror_key,_similarity
from .dataset import save
from .learning_data import decode_placement
from .expert import rollout
from .advanced import solve_cp_sat
from .metrics import reference_point
from .tabular_features import FeatureContext
from .suite import canonical_hash

VERSION="metric-civilian-v2"
ROOTS=36
NEAR=.98
PROGRAMS=(
    (("galley","mess","store","utility","laundry"),("cabin_a","cabin_b","office","washroom","cabin_c")),
    (("wet_lab","dry_lab","sample_store","utility","workshop"),("cabin_a","office","data_room","washroom","cabin_b")),
    (("galley","mess","provision","laundry","store"),("cabin_a","cabin_b","cabin_c","washroom","office")),
)
def root(i,variant,seed,*,prefix='metric2'):
    if not 0<=i<ROOTS:raise ValueError("invalid template")
    rng=Random(seed+104729*i)
    profile=i%4
    ood=i>=ROOTS-4
    length=rng.choice([10.,11.,12.,13.,14.,15.,16.,17.])
    lower=rng.choice([2.5,3.,3.5,4.,4.5])
    upper=rng.choice([2.5,3.,3.5,4.,4.5])
    cw=rng.choice([1.,1.5,2.])
    height=lower+cw+upper
    # Asymmetric tapered ends; OOD uses larger opposite-end tapers.
    a,b,c,d=[rng.choice([0.,.5,1.,1.5]) for _ in range(4)]
    if ood:a,b,c,d=2.,0.,.5,2.
    boundary={"shell":[[a,0],[length-b,0],[length,lower],[length,lower+cw],
              [length-c,height],[d,height],[0,lower+cw],[0,lower],[a,0]],"holes":[]}
    hall=rect(0,lower,length,cw)
    obstacles=[]
    # Fixed end-margin spaces, outside witness allocation. No guessed ship structures.
    if i%3!=0:obstacles.append(rect(1.,lower-1,1.,1.))
    if i%3!=1:obstacles.append(rect(length-2,lower+cw,.5,1.))
    if ood:obstacles.append(rect(1.,lower+cw,1.,1.))
    exits=[[.25,lower+.25]]
    if i%5!=0:exits.append([length-.25,lower+cw-.25])
    fid=f"{prefix}-t{i:02d}"
    raw={"id":f"{fid}-v{variant:02d}","source_kind":"synthetic_design_demo","units":"m","delta_m":.5,
         "boundary":boundary,"circulation":hall,"exclusions":obstacles,
         "access_points_m":exits,"rooms":[],"relations":[],"required":[],"forbidden":[]}
    spec={"rule_version":RULE_VERSION,"basis":"synthetic_research_assumptions","corridor_min_width_m":cw,
          "zones":{"service":rect(2,0,length-4,lower),
                   "accommodation":rect(2,lower+cw,length-4,upper)},"rooms":{}}
    witness=[]; sides=[]
    program=i%len(PROGRAMS)
    for side,names in enumerate(PROGRAMS[program]):
        depth_limit=upper if side else lower
        x=2.;placed=[]
        target=profile+2
        for j,name in enumerate(names[:target]):
            # Reserve space for the first two rooms; denser profiles use smaller modules.
            w=rng.choice([1.5,2.,2.5] if profile>=2 else [2.,2.5,3.])
            if j==0:w=min(w,length-4-2.5)
            if x+w>length-2:
                w=length-2-x
                if w<1.5:break
            depth=rng.choice([q for q in (1.5,2.,2.5,3.,3.5) if q<=depth_limit])
            y=lower+cw if side else lower-depth
            ay=int((lower+cw-.5 if side else lower)*2);ax=int(x*2)
            p=Placement(name,int(x*2),int(y*2),int(w*2),int(depth*2),(ax,ay))
            witness.append(p);placed.append(name)
            shapes=[[w,depth]]
            if w!=depth and w<=depth_limit and (profile!=3 or j%2==0):
                shapes.append([depth,w])
            raw["rooms"].append({"id":name,"min_area_m2":w*depth,"shapes_m":shapes})
            path=min(abs(ax-int(e[0]*2))+abs(ay-int(e[1]*2)) for e in exits)*.5
            spec["rooms"][name]={"zone":("accommodation" if side else "service") if profile or j==0 else None,
                                 "min_side_m":min(w,depth),"min_contact_m":min(w,depth,1.),
                                 "max_corridor_path_m":max(1.,path+[4.,2.,1.,.5][profile])}
            x+=w
        if len(placed)<2:raise RuntimeError("insufficient witness rooms")
        sides.append(placed)
        if profile>=1:raw["required"].append(placed[:2])
        if len(placed)>=3 and profile>=2:raw["forbidden"].append([placed[0],placed[2]])
        if len(placed)>=4 and profile==3:raw["required"].append(placed[-2:])
        for aa,bb in zip(placed,placed[1:]):raw["relations"].append([aa,bb,1])
    raw["relations"].append([sides[0][0],sides[1][0],1])
    if profile>=2:raw["relations"].append([sides[0][-1],sides[1][-1],1])
    weights=Random(seed+104729*i+7919*variant)
    for row in raw["relations"]:row[2]=weights.randint(1,5)
    c=compile_engineering(raw,spec)
    c.validate(tuple(sorted(witness)))
    if not all(c.accepts(p) for p in witness):raise RuntimeError("witness rejected")
    grid=grid_dict(c.scenario)
    return {"family_id":fid,"template_group":fid,"split":"unassigned",
            "profile":profile,"program":program,"ood_template":ood,
            "generator_version":VERSION,"source":"synthetic_research_assumptions",
            "expected_feasible":True,"scenario":grid,"scenario_sha256":canonical_hash(grid),
            "design":raw,"requirements":spec,"contract_sha256":canonical_hash({"design":raw,"requirements":spec}),
            "witness_verified":True},c

def assign(roots,*,targets=None):
    """Connected near-geometry groups are indivisible, including OOD."""
    parent=list(range(len(roots)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,j in combinations(range(len(roots)),2):
        a,b=roots[i]["scenario"],roots[j]["scenario"]
        if _mirror_key(a)==_mirror_key(b) or _similarity(a,b)>=NEAR:
            parent[find(j)]=find(i)
    components=defaultdict(list)
    for i in range(len(roots)):components[find(i)].append(i)
    groups=sorted(components.values(),key=lambda g:canonical_hash([roots[i]["family_id"] for i in g]))
    totals=Counter();profile_counts=defaultdict(Counter);assignment={}
    targets={"train":24,"validation":5,"test":3} if targets is None else targets
    # Assignment uses only geometry and declared profiles, never teacher outcomes.
    for group in groups:
        if any(roots[i]["ood_template"] for i in group):
            split="ood"
        else:
            # Balance template counts and profile coverage deterministically.
            split=max(targets,key=lambda s:((targets[s]-totals[s])/targets[s]
                +.18*sum(profile_counts[s][roots[i]["profile"]]==0 for i in group)/len(group),-totals[s],s))
        tag="component-"+canonical_hash(sorted(roots[i]["family_id"] for i in group))[:16]
        for i in group:
            assignment[roots[i]["family_id"]]=(split,tag)
            totals[split]+=1;profile_counts[split][roots[i]["profile"]]+=1
    if set(totals)!=set(SPLITS):raise RuntimeError("geometry grouping left an empty split")
    return assignment

def generate(seed=2026,variants=2):
    if type(seed) is not int or type(variants) is not int or not 1<=variants<=4:
        raise ValueError("invalid seed or variants")
    first=[root(i,0,seed) for i in range(ROOTS)]
    allocation=assign([r for r,c in first])
    result=[]
    for i,(r,c) in enumerate(first):
        split,component=allocation[r["family_id"]]
        for v in range(variants):
            row,contract=(r,c) if v==0 else root(i,v,seed)
            row.update(split=split,template_group=component)
            result.append((row,contract))
    return result

def ordered(ctx,seed):
    order=sorted(ctx.domains,key=lambda k:(len(ctx.domains[k]),k))
    d={k:list(ctx.domains[k]) for k in order};rng=Random(seed)
    for k in order:rng.shuffle(d[k])
    return order,d

def budget_probe(groups,contexts,limit=4):
    """Same traversal, twice branch budget, development only. No label overwrite."""
    counts=Counter();pairs=Counter()
    for split in ("train","validation"):
        selected=[g for g in groups if g["split"]==split]
        Random(814).shuffle(selected)
        for g in selected[:limit]:
            c,ctx=contexts[g["scenario_id"]]
            order,ds=ordered(ctx,g["rollout_seed"])
            prefix=[ctx.by_p[decode_placement(p)] for p in g["partial"]]
            costs=[]
            for a in g["actions"]:
                old=a["label"];item=ctx.by_p[decode_placement(a["action"])]
                new=rollout(c.scenario,ds,order,prefix+[item],2*g["rollout_budget"],constraints=c)
                counts["actions"]+=1
                x,y=old["cost_numerator"],new["cost_numerator"]
                if old["status"]=="COMPLETE" and any(old[k]!=v for k,v in new.items()):
                    raise RuntimeError("completed teacher changed with larger budget")
                if x is not None and (y is None or y>x):raise RuntimeError("teacher budget monotonicity violation")
                if x is not None and y<x:counts["improved_found"]+=1
                if old["outcome"]=="UNKNOWN_BUDGET" and new["outcome"]!="UNKNOWN_BUDGET":counts["unknown_resolved"]+=1
                costs.append((x,y))
            for (a,aa),(b,bb) in combinations(costs,2):
                if a is None or b is None or a==b:continue
                pairs["comparable"]+=1
                if aa==bb:pairs["ties"]+=1
                elif (a<b)==(aa<bb):pairs["agree"]+=1
    return {"actions":counts["actions"],"improved_found":counts["improved_found"],
            "unknown_resolved":counts["unknown_resolved"],"comparable_pairs":pairs["comparable"],
            "agree":pairs["agree"],"ties":pairs["ties"],
            "agreement":pairs["agree"]/pairs["comparable"] if pairs["comparable"] else None}

def quality_hook(cases,groups,contexts,q):
    roots={r["family_id"]:r for r in cases}
    near=[]
    for a,b in combinations(roots.values(),2):
        if a["split"]!=b["split"] and _similarity(a["scenario"],b["scenario"])>=NEAR:
            near.append([a["family_id"],b["family_id"]])
    coverage={}
    for split in SPLITS:
        rs=[r for r in roots.values() if r["split"]==split]
        gs=[g for g in groups if g["split"]==split]
        coverage[split]={"families":len(rs),"geometry_components":len({r["template_group"] for r in rs}),
                         "profiles":dict(Counter(r["profile"] for r in rs)),
                         "programs":len({r["program"] for r in rs}),
                         "room_count_range":[min(len(r["scenario"]["rooms"]) for r in rs),max(len(r["scenario"]["rooms"]) for r in rs)],
                         "corridor_widths_m":sorted({r["requirements"]["corridor_min_width_m"] for r in rs}),
                         "realized_depths":dict(Counter(g["actual_depth"] for g in gs)) if split in ("train","validation") else None}
    probe=budget_probe(groups,contexts)
    common={"all_split_near_pairs_zero":not near,
            "independent_component_coverage":all(coverage[s]["geometry_components"]>=n for s,n in
                 (("train",12),("validation",4),("test",3),("ood",3))),
            "development_profile_coverage":len(coverage["train"]["profiles"])==4 and len(coverage["validation"]["profiles"])>=3,
            "development_program_coverage":all(coverage[s]["programs"]>=2 for s in ("train","validation"))}
    q.update(all_split_near_pairs=near,diversity=coverage,budget_probe=probe,common_checks=common)
    q["ranking_checks"].update(common)
    q["ranking_checks"]["budget_stability"]=probe["comparable_pairs"]>=20 and probe["agreement"] is not None and probe["agreement"]>=.65
    q["classification_checks"].update(common)
    q["ranking_ready"]=all(q["ranking_checks"].values())
    q["classification_ready"]=all(q["classification_checks"].values())
    return q

def cp_challenge(data,limit=12,seconds=2.):
    """Independent sample audit, separate from deterministic dataset hash."""
    lookup={r["scenario"]["id"]:r for r in data["cases"] if r["split"] in ("train","validation")}
    pools={k:[] for k in ("FOUND","NO_COMPLETION","UNKNOWN_BUDGET")}
    for g in data["groups"]:
        if g["split"] in ("train","validation"):
            for a in g["actions"]:pools[a["label"]["outcome"]].append((g,a))
    rng=Random(9902)
    for pool in pools.values():rng.shuffle(pool)
    rows=[]
    while len(rows)<limit and any(pools.values()):
        for pool in pools.values():
            if not pool or len(rows)>=limit:continue
            g,a=pool.pop();r=lookup[g["scenario_id"]]
            c=compile_engineering(r["design"],r["requirements"])
            fixed=tuple(decode_placement(p) for p in g["partial"]+[a["action"]])
            result=solve_cp_sat(c.scenario,seconds,7,fixed=fixed,scalar=True,constraints=c)
            ref=reference_point(c.scenario)
            best=min((q[0]*ref[1]+q[1]*ref[0] for q,_ in result.archive),default=None)
            label=a["label"];old=label["cost_numerator"]
            if any(not set(fixed)<=set(layout) for _,layout in result.archive):raise RuntimeError("CP prefix mismatch")
            if label["outcome"]=="NO_COMPLETION" and best is not None:raise RuntimeError("negative label contradicted")
            if old is not None:
                if result.status=="COMPLETE" and (best is None or best>old):raise RuntimeError("CP certificate contradiction")
                if label["status"]=="COMPLETE" and best is not None and (best<old or (result.status=="COMPLETE" and best!=old)):
                    raise RuntimeError("teacher optimum contradicted")
            rows.append({"state_id":g["state_id"],"action":a["action"],"teacher_outcome":label["outcome"],
                         "teacher_status":label["status"],"teacher_cost":old,"cp_status":result.status,"cp_cost":best,
                         "cp_elapsed_s":result.elapsed_s})
    negatives=sum(r["teacher_outcome"]=="NO_COMPLETION" and r["cp_status"]=="COMPLETE" and r["cp_cost"] is None for r in rows)
    positives=sum(r["teacher_outcome"]=="FOUND" and r["cp_cost"] is not None for r in rows)
    return {"sampled":len(rows),"complete":sum(r["cp_status"]=="COMPLETE" for r in rows),
            "certified_negatives":negatives,"confirmed_positives":positives,
            "negative_challenge_ready":negatives>=2,"positive_challenge_ready":positives>=2,
            "rows":rows,"note":"No contradictions allowed. Timeouts inconclusive. Small development sample, not proof of all labels."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("data/processed/metric-v2"))
    p.add_argument("--seed",type=int,default=2026)
    p.add_argument("--variants",type=int,default=2)
    p.add_argument("--groups",type=int,default=6)
    p.add_argument("--actions",type=int,default=5)
    p.add_argument("--budget",type=int,default=80)
    a=p.parse_args()
    data=build(a.seed,a.variants,a.groups,a.actions,a.budget,100,6,generator=generate,quality_hook=quality_hook)
    m=save(data,a.output)
    print("METRIC_V2 "+json.dumps({k:m[k] for k in ("counts","split_counts","quality","content_sha256")},allow_nan=False),flush=True)
    cp=cp_challenge(data)
    readiness={"dataset_sha256":m["content_sha256"],"ranking_ready":m["quality"]["ranking_ready"] and cp["positive_challenge_ready"],
               "classification_ready":m["quality"]["classification_ready"] and cp["negative_challenge_ready"] and cp["positive_challenge_ready"],
               "real_data_ready":False,"cp_challenge":cp}
    (a.output/"readiness.json").write_text(json.dumps(readiness,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("METRIC_V2_READINESS "+json.dumps({k:v for k,v in readiness.items() if k!="cp_challenge"}|{"cp_summary":{k:v for k,v in cp.items() if k!="rows"}},allow_nan=False),flush=True)
if __name__=="__main__":main()
