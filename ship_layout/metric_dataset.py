"""Grouped synthetic metric dataset pilot; no real-vessel calibration claim."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
from random import Random
from dataclasses import asdict

from .engineering import compile_engineering,RULE_VERSION
from .engineering_comparison import rect
from .model import Placement
from .learning_data import action_groups,decode_placement
from .tabular_features import FeatureContext,FEATURE_NAMES
from .expert import rollout
from .hybrid import solve_hybrid
from .dataset import audit_labels,save
from .dataset_quality import geometry_audit,ranking_stats,THRESHOLDS
from .suite import canonical_hash

VERSION="metric-civilian-v1"
FEATURE_VERSION="metric-filtered-tabular-v1"
SPLITS=("train","validation","test","ood")

def grid_dict(s):
    return {"id":s.id,"width":s.width,"height":s.height,"delta_m":s.delta_m,
            "corridor":[list(c) for c in sorted(s.corridor)],
            "blocked":[list(c) for c in sorted(s.blocked)],
            "exits":[list(c) for c in sorted(s.exits)],
            "rooms":[{"id":r.id,"min_area_cells":r.min_area_cells,"shapes":[list(p) for p in r.shapes]} for r in s.rooms],
            "relations":[list(v) for v in s.relations],"required":[list(v) for v in sorted(s.required)],
            "forbidden":[list(v) for v in sorted(s.forbidden)]}

def family(i,profile,variant,seed):
    """Witness-first, variable room program and envelope, synthetic dimensions."""
    rng=Random(seed+1009*i+31*profile)
    length=9+i*.5
    side=3+profile*.5
    height=2*side+1
    # Two held-out width groups in ID test and OOD, respectively.
    split="train" if i<8 else "validation" if i<10 else "test" if i==10 else "ood"
    fid=f"metric-w{i:02d}-p{profile}"
    boundary={"shell":[[0,0],[length-1,0],[length,1],[length,height-1],[length-1,height],[0,height],[0,0]],"holes":[]}
    # OOD changes the taper family, not only room weights. Still a fixed straight corridor.
    if split=="ood":
        boundary["shell"]=[[0,1],[1,0],[length-2,0],[length,1],[length,height-1],[length-2,height],[1,height],[0,height-1],[0,1]]
    hall=rect(0,side,length,1)
    raw={"id":f"{fid}-v{variant:02d}","source_kind":"synthetic_design_demo","units":"m","delta_m":.5,
         "boundary":boundary,"circulation":hall,"exclusions":[rect(0,1,.5,side-1)],
         "access_points_m":[[.25,side+.25],[length-.25,side+.25]],
         "rooms":[],"relations":[],"required":[],"forbidden":[]}
    zones={"accommodation":rect(1,side+1,length-3,side),
           "service":rect(1,0,length-3,side)}
    spec={"rule_version":RULE_VERSION,"basis":"synthetic_research_assumptions",
          "corridor_min_width_m":1,"zones":zones,"rooms":{}}
    witness=[]; groups=[]
    for upper in (False,True):
        names=(["cabin_a","cabin_b","office","washroom"] if upper else ["galley","mess","store","utility"])
        # 2–4 spaces per side, constrained by actual remaining length.
        x=1.; placed=[]
        for j,name in enumerate(names):
            w=rng.choice([2.,2.5,3.] if j<2 else [1.5,2.,2.5])
            depth=rng.choice([2.,2.5,3.]) if j<2 else rng.choice([1.5,2.,2.5])
            if x+w>length-2:
                if j<2:raise RuntimeError("invalid constructive program")
                break
            if profile==0 and j==3:break
            y=side+1 if upper else side-depth
            ax=int(x*2);ay=int((side+.5 if upper else side)*2)
            # Lower room touches first corridor row, upper room touches last.
            if upper:ay=int((side+.5)*2)
            p=Placement(name,int(x*2),int(y*2),int(w*2),int(depth*2),(ax,ay))
            witness.append(p);placed.append(name)
            raw["rooms"].append({"id":name,"min_area_m2":w*depth,"shapes_m":[[w,depth]]})
            # Path limit never excludes the constructive witness, but limits other positions.
            distance=min(ax,int(length*2)-1-ax)*.5+(0.5 if upper else 0)
            spec["rooms"][name]={"zone":("accommodation" if upper else "service") if profile or j<2 else None,
                                  "min_side_m":min(w,depth),"min_contact_m":min(1.,w),
                                  "max_corridor_path_m":max(2.,distance+(.5 if profile else 2.))}
            x+=w
        groups.append(placed)
    # Adjacent witness pairs: at least the first two in the dense profile.
    for names in groups:
        if profile:raw["required"].append(names[:2])
        if len(names)>2:raw["forbidden"].append([names[0],names[2]])
        for a,b in zip(names,names[1:]):raw["relations"].append([a,b,1])
    raw["relations"].append([groups[0][0],groups[1][0],1])
    weights=Random(seed+1009*i+31*profile+7919*variant)
    for row in raw["relations"]:row[2]=weights.randint(1,5)
    c=compile_engineering(raw,spec)
    c.validate(tuple(sorted(witness)))
    if not all(c.accepts(p) for p in witness):
        raise RuntimeError("constructive witness not admitted")
    grid=grid_dict(c.scenario)
    record={"family_id":fid,"template_group":f"metric-width-{i:02d}","split":split,
            "profile":profile,"generator_version":VERSION,"source":"synthetic_research_assumptions",
            "expected_feasible":True,"scenario":grid,"scenario_sha256":canonical_hash(grid),
            "design":raw,"requirements":spec,"contract_sha256":canonical_hash({"design":raw,"requirements":spec}),
            "witness_verified":True}
    return record,c

def generate(seed=2026,variants=2):
    if type(variants) is not int or not 1<=variants<=4:raise ValueError("variants 1..4")
    if type(seed) is not int:raise ValueError("integer seed required")
    return [family(i,p,v,seed) for i in range(12) for p in (0,1) for v in range(variants)]

def audit_splits(cases):
    families={};contracts=set();ids=set();hashes=set()
    for r in cases:
        f=r["family_id"];split=r["split"]
        if split not in SPLITS or (f in families and families[f]!=split):
            raise ValueError("family split leakage")
        families[f]=split
        if r["contract_sha256"] in contracts or r["scenario"]["id"] in ids or r["scenario_sha256"] in hashes:
            raise ValueError("duplicate scenario")
        if canonical_hash(r["scenario"])!=r["scenario_sha256"] or canonical_hash({"design":r["design"],"requirements":r["requirements"]})!=r["contract_sha256"]:
            raise ValueError("scenario identity mismatch")
        contracts.add(r["contract_sha256"]);ids.add(r["scenario"]["id"]);hashes.add(r["scenario_sha256"])
    return geometry_audit(cases)

def replay(contexts,groups,limit=6):
    """Exact original-order replay and alternate-order sensitivity on development only."""
    checked=compared=agree=lost=ties=0
    for split in ("train","validation"):
        selected=[g for g in groups if g["split"]==split]
        Random(7001).shuffle(selected)
        for g in selected[:limit]:
            c,ctx=contexts[g["scenario_id"]];s=c.scenario
            order=sorted(ctx.domains,key=lambda k:(len(ctx.domains[k]),k))
            prefix=[ctx.by_p[decode_placement(p)] for p in g["partial"]]
            def ordered(seed):
                d={k:list(ctx.domains[k]) for k in order};rng=Random(seed)
                for k in order:rng.shuffle(d[k])
                return d
            a=ordered(g["rollout_seed"]);b=ordered(g["rollout_seed"]+1)
            costs=[]
            for row in g["actions"]:
                action=ctx.by_p[decode_placement(row["action"])]
                x=rollout(s,a,order,prefix+[action],g["rollout_budget"],constraints=c)
                if any(row["label"][k]!=v for k,v in x.items()):raise RuntimeError("engineering label replay mismatch")
                y=rollout(s,b,order,prefix+[action],g["rollout_budget"],constraints=c)
                costs.append((x["cost_numerator"],y["cost_numerator"]));checked+=1
            for (x,xx),(y,yy) in combinations(costs,2):
                if x is None or y is None or x==y:continue
                if xx is None or yy is None:lost+=1;continue
                compared+=1
                if xx==yy:ties+=1
                elif (x<y)==(xx<yy):agree+=1
    return {"replayed_actions":checked,"comparable_strict_original_pairs":compared,
            "agree":agree,"alternate_ties":ties,"lost_comparisons":lost,
            "agreement":agree/compared if compared else None}

def assess(cases,groups,contexts,geometry,replay_limit):
    stats={k:ranking_stats([g for g in groups if g["split"]==k]) for k in ("train","validation")}
    rep=replay(contexts,groups,replay_limit);t=THRESHOLDS
    rank={"train_group_count":stats["train"]["informative_groups"]>=t["train_min_informative_groups"],
          "validation_group_count":stats["validation"]["informative_groups"]>=t["validation_min_informative_groups"],
          "informative_fraction":all(s["informative_fraction"]>=t["min_informative_fraction"] for s in stats.values()),
          "unknown_fraction":all(s["unknown_fraction"]<=t["max_unknown_fraction"] for s in stats.values()),
          "near_geometry_review":geometry["id_near_pairs"]==0,
          "stability_pairs":rep["comparable_strict_original_pairs"]>=t["min_stability_pairs"],
          "stability_agreement":rep["agreement"] is not None and rep["agreement"]>=t["min_stability_agreement"]}
    clf={"train_negatives":stats["train"]["labels"].get("NO_COMPLETION",0)>=t["train_min_no_completion"],
         "validation_negatives":stats["validation"]["labels"].get("NO_COMPLETION",0)>=t["validation_min_no_completion"],
         "negative_fraction":all(s["no_completion_fraction"]>=t["min_negative_fraction"] for s in stats.values())}
    return {"thresholds":t,"geometry":geometry,"train_validation":stats,"replay":rep,"ranking_checks":rank,
            "classification_checks":clf,"ranking_ready":all(rank.values()),"classification_ready":all(clf.values()),
            "real_data_ready":False,"limitations":"Development pilot; thresholds not statistical power; no real-vessel calibration or blind final benchmark."}

def build(seed=2026,variants=2,groups=6,actions=5,budget=80,baseline_nodes=100,replay_limit=6,*,generator=None,quality_hook=None,sampling_profile='stratified'):
    if any(type(x) is not int or x<1 for x in (groups,actions,budget,baseline_nodes,replay_limit)):
        raise ValueError("positive integer budgets required")
    generated=(generate if generator is None else generator)(seed,variants);cases=[r for r,_ in generated]
    geometry=audit_splits(cases)
    samples=[];baselines=[];coverage=[];contexts={}
    for i,(row,c) in enumerate(generated):
        s=c.scenario;local_seed=seed+7919*i
        ctx=FeatureContext(s,c.accepts);contexts[s.id]=(c,ctx)
        r=solve_hybrid(s,"local",budget=baseline_nodes,seed=local_seed,optimized=True,constraints=c)
        if r.status=="COMPLETE" and not r.archive:raise RuntimeError("witness contradiction")
        baselines.append({"scenario_id":s.id,"family_id":row["family_id"],"split":row["split"],
                          "status":r.status,"valid_completed":r.work["valid_completed"],"attempts":r.work["attempts"],
                          "archive":[{"objectives":list(q),"placements":[asdict(p) for p in layout],
                                      "audit":c.validate(layout)} for q,layout in r.archive]})
        g=action_groups(s,local_seed,groups,actions,budget,profile=sampling_profile,constraints=c)
        coverage.append({"scenario_id":s.id,"requested_groups":groups,"actual_groups":len(g)})
        for item in g:
            item.update(family_id=row["family_id"],split=row["split"],scenario_sha256=row["scenario_sha256"],
                        contract_sha256=row["contract_sha256"],feature_version=FEATURE_VERSION,seed=local_seed)
            partial=tuple(decode_placement(p) for p in item["partial"])
            if any(p not in ctx.by_p for p in partial):raise RuntimeError("invalid engineering prefix")
            for a in item["actions"]:
                p=decode_placement(a["action"])
                if p not in ctx.by_p:raise RuntimeError("invalid engineering action")
                a["features"]=ctx.vector(partial,item["target"],p)
                if a["label"]["outcome"]=="FOUND":
                    c.validate(tuple(decode_placement(p) for p in a["label"]["best_layout"]))
            samples.append(item)
        if (i+1)%8==0:print(f"METRIC_DATA_PROGRESS {i+1}/{len(cases)}",flush=True)
    counts=audit_labels(cases,samples)
    quality=assess(cases,samples,contexts,geometry,replay_limit)
    if quality_hook is not None:
        quality=quality_hook(cases,samples,contexts,quality)
    splits={}
    for split in SPLITS:
        cc=[r for r in cases if r["split"]==split];gg=[g for g in samples if g["split"]==split]
        # Only coverage for held-out splits. No outcome breakdown used for tuning.
        splits[split]={"families":len({r["family_id"] for r in cc}),"scenarios":len(cc),
                       "groups":len(gg),"actions":sum(len(g["actions"]) for g in gg)}
    manifest={"schema_version":"0.21" if generator is None else "0.22","generator_version":cases[0]["generator_version"],"feature_version":FEATURE_VERSION,
              "feature_names":list(FEATURE_NAMES),"rule_version":RULE_VERSION,"source":"synthetic metric engineering program; no real geometry",
              "parameters":{"seed":seed,"variants":variants,"groups":groups,"actions":actions,"rollout_budget":budget,
                            "baseline_nodes":baseline_nodes,"replay_limit":replay_limit},
              "counts":{"families":len({r["family_id"] for r in cases}),"scenarios":len(cases),"groups":len(samples),"actions":sum(counts.values()),
                        "verified_constructive_witnesses":len(cases)},
              "split_counts":splits,"coverage":coverage,"quality":quality,
              "limitations":"Synthetic straight corridors, rectangular rooms, no real calibration. Held-out files generated and audited, not blind final evidence. Bounded labels are not global optima." if generator is not None else "12 width template groups; synthetic straight corridors, rectangular rooms, no real calibration. Held-out files generated and audited, not blind final evidence. Bounded labels are not global optima."}
    if sampling_profile!="stratified":manifest["parameters"]["sampling_profile"]=sampling_profile
    return {"cases":cases,"groups":samples,"baselines":baselines,"manifest":manifest}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=int,default=2026);p.add_argument("--variants",type=int,default=2)
    p.add_argument("--groups",type=int,default=6);p.add_argument("--actions",type=int,default=5)
    p.add_argument("--budget",type=int,default=80);p.add_argument("--baseline-nodes",type=int,default=100)
    p.add_argument("--replay-limit",type=int,default=6)
    p.add_argument("--output",type=Path,default=Path("data/processed/metric-v1"))
    a=p.parse_args()
    m=save(build(a.seed,a.variants,a.groups,a.actions,a.budget,a.baseline_nodes,a.replay_limit),a.output)
    print("METRIC_DATASET "+json.dumps({k:m[k] for k in ("counts","split_counts","quality","content_sha256")},allow_nan=False),flush=True)
if __name__=="__main__":main()
