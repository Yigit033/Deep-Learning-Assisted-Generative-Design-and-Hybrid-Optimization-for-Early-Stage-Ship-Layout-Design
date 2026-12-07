"""Action-level bounded expert rollouts; features never depend on outcomes."""
from dataclasses import asdict
from random import Random
from .model import Placement
from .search import _domain
from .advanced import compatible
from .validator import objectives
from .metrics import reference_point
from .suite import canonical_hash


def _allowed(s,item,chosen):
    p,mask,border=item
    return all(compatible(s,p,mask,border,q,qmask) for q,qmask,_ in chosen)


def _placement(p):
    # JSON-native representation; stable hash across serialization.
    return {"room_id":p.room_id,"x":p.x,"y":p.y,"w":p.w,"h":p.h,"access":list(p.access)}


def decode_placement(d):
    return Placement(d["room_id"],d["x"],d["y"],d["w"],d["h"],tuple(d["access"]))


def graph_features(s, chosen, target):
    """Room graph, partial geometry and static context only; no solved information."""
    placed={p.room_id:p for p,_,_ in chosen}
    ids=[r.id for r in s.rooms]; idx={rid:i for i,rid in enumerate(ids)}
    nodes=[]
    for r in s.rooms:
        p=placed.get(r.id)
        nodes.append([r.min_area_cells/(s.width*s.height),
                      min(x for x,_ in r.shapes)/s.width,
                      max(x for x,_ in r.shapes)/s.width,
                      min(y for _,y in r.shapes)/s.height,
                      max(y for _,y in r.shapes)/s.height,
                      float(p is not None),float(r.id==target),
                      p.x/s.width if p else 0,p.y/s.height if p else 0,
                      p.w/s.width if p else 0,p.h/s.height if p else 0,
                      p.access[0]/s.width if p else 0,p.access[1]/s.height if p else 0])
    weights={(a,b):w for a,b,w in s.relations}
    max_weight=max(weights.values(),default=1) or 1
    edges=[]; edge_attr=[]
    for a,b in sorted(set(weights)|s.required|s.forbidden):
        feature=[weights.get((a,b),0)/max_weight,float((a,b) in s.required),
                 float((a,b) in s.forbidden)]
        edges.extend([[idx[a],idx[b]],[idx[b],idx[a]]])
        edge_attr.extend([feature,feature.copy()])
    occupied=sorted({cell for p in placed.values() for cell in p.cells()})
    return {"node_ids":ids,"node_features":nodes,"edges":edges,"edge_features":edge_attr,
            "target_index":idx[target],"width":s.width,"height":s.height,
            "delta_m":s.delta_m,"max_relation_weight":max_weight,
            "corridor":[list(x) for x in sorted(s.corridor)],
            "blocked":[list(x) for x in sorted(s.blocked)],
            "exits":[list(x) for x in sorted(s.exits)],
            "occupied":[list(x) for x in occupied],
            "allowed_shapes":[[list(z) for z in r.shapes] for r in s.rooms]}


def _rollout(s,ds,order,prefix,budget):
    chosen=list(prefix); attempts=valid=0; exhausted=False
    best=None; best_layout=None; ref=reference_point(s)
    # Scalar preference fixed per scenario: sum of normalized raw objectives.
    # Exact integer cross multiplication avoids floating-point tie issues.
    def cost(score):
        return score[0]*ref[1]+score[1]*ref[0]
    def dfs(level):
        nonlocal attempts,valid,exhausted,best,best_layout
        if level==len(order):
            layout=tuple(sorted(p for p,_,_ in chosen))
            score=objectives(s,layout)
            valid+=1
            if best is None or (cost(score),score,layout)<(cost(best),best,best_layout):
                best,best_layout=score,layout
            return
        for item in ds[order[level]]:
            if attempts>=budget:
                exhausted=True
                return
            attempts+=1
            if _allowed(s,item,chosen):
                chosen.append(item); dfs(level+1); chosen.pop()
            if exhausted:
                return
    dfs(len(prefix))
    return {"status":"BUDGET_EXHAUSTED" if exhausted else "COMPLETE",
            "outcome":"FOUND" if best is not None else ("UNKNOWN_BUDGET" if exhausted else "NO_COMPLETION"),
            "attempts":attempts,"valid_completions":valid,
            "best_objectives":list(best) if best is not None else None,
            "cost_numerator":cost(best) if best is not None else None,
            "best_layout":[_placement(p) for p in best_layout] if best_layout is not None else None}


def diverse_actions(candidates,limit,rng):
    """Label-free, one representative per footprint first; retain access variants."""
    pools={}
    for item in candidates:
        p=item[0]
        pools.setdefault((p.x,p.y,p.w,p.h),[]).append(item)
    keys=list(pools);rng.shuffle(keys)
    for pool in pools.values():rng.shuffle(pool)
    result=[]
    while keys and len(result)<limit:
        nxt=[]
        for k in keys:
            if len(result)==limit:break
            result.append(pools[k].pop())
            if pools[k]:nxt.append(k)
        keys=nxt
    return result


def action_groups(s, seed, groups=3, actions=6, budget=300, *, profile='uniform', teacher=None, constraints=None):
    if any(type(x) is not int or x<1 for x in (groups,actions,budget)):
        raise ValueError("positive integer group/action/rollout budgets required")
    if profile not in ('uniform','stratified','forward_diverse'):
        raise ValueError('unknown state sampling profile')
    if constraints is not None:
        if constraints.scenario!=s or teacher is not None:
            raise ValueError('engineering sampling requires matching contract and built-in expert')
        from .expert import rollout
        teacher=lambda s,ds,order,prefix,budget:rollout(s,ds,order,prefix,budget,constraints=constraints)
    teacher=_rollout if teacher is None else teacher
    rng=Random(seed)
    base={r.id:[v for v in _domain(s,r) if constraints is None or constraints.accepts(v[0])] for r in s.rooms}
    order=sorted(base,key=lambda rid:(len(base[rid]),rid))
    output=[]; seen=set()
    for attempt in range(groups*12):
        if len(output)>=groups:
            break
        # Sample a partial state using only legal local actions.
        if profile in ('stratified','forward_diverse'):
            # Cycle early/middle/late states; never sample using label outcomes.
            phase=len(output)%3
            lo=phase*len(order)//3
            hi=max(lo+1,(phase+1)*len(order)//3)
            depth=rng.randrange(lo,hi)
        else:
            depth=rng.randrange(len(order))
        prefix=[]
        for rid in order[:depth]:
            valid=[v for v in base[rid] if _allowed(s,v,prefix)]
            if not valid:
                break
            if profile=="forward_diverse" and len(output)%3!=2:
                rng.shuffle(valid)
                # Bounded lookahead: support in every remaining room, not proof of completion.
                remaining=order[len(prefix)+1:]
                choice=next((v for v in valid[:32] if all(
                    any(_allowed(s,w,prefix+[v]) for w in base[k]) for k in remaining)),valid[0])
                prefix.append(choice)
            else:
                prefix.append(rng.choice(valid))
        target=order[len(prefix)]
        state=[_placement(p) for p,_,_ in prefix]
        state_hash=canonical_hash({"scenario_id":s.id,"state":state,"target":target})
        if state_hash in seen:
            continue
        seen.add(state_hash)
        candidates=[v for v in base[target] if _allowed(s,v,prefix)]
        if not candidates:
            continue
        if profile=="forward_diverse":
            sampled=diverse_actions(candidates,actions,rng)
        else:
            sampled=rng.sample(candidates,min(actions,len(candidates)))
        # Identical downstream candidate ordering and budget for competing actions.
        ds={rid:list(domain) for rid,domain in base.items()}
        rollout_seed=rng.randrange(2**63) if profile in ('stratified','forward_diverse') else None
        ordering_rng=Random(rollout_seed) if rollout_seed is not None else rng
        for rid in order:
            ordering_rng.shuffle(ds[rid])
        records=[]
        for item in sampled:
            p=item[0]
            label=teacher(s,ds,order,prefix+[item],budget)
            records.append({"action":_placement(p),
                            "action_features":[p.x/s.width,p.y/s.height,p.w/s.width,p.h/s.height,
                                               p.access[0]/s.width,p.access[1]/s.height],
                            "label":label})
        costs=sorted({r["label"]["cost_numerator"] for r in records if r["label"]["outcome"]=="FOUND"})
        for r in records:
            label=r["label"]
            # Unknown/failed searches have no quality rank; do not pretend globally infeasible.
            label["observed_rank"]=costs.index(label["cost_numerator"]) if label["outcome"]=="FOUND" else None
        output.append({"state_id":state_hash,"scenario_id":s.id,"partial":state,
                       "target":target,"graph":graph_features(s,prefix,target),
                       "candidate_pool_size":len(candidates),"rollout_budget":budget,
                       "actions":records})
        if profile in ("stratified","forward_diverse"):
            output[-1].update(rollout_seed=rollout_seed,sampling_profile=profile,
                              requested_depth=depth,actual_depth=len(prefix))
    return output
