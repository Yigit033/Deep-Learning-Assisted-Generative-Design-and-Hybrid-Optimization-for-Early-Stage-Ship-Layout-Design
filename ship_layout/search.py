"""Finite-grid reference search. Complete enumeration is for tiny cases."""
from dataclasses import dataclass
from random import Random
from time import perf_counter
from .model import Placement, neighbors
from .validator import violations, _score_valid


@dataclass(frozen=True)
class Result:
    status: str
    attempts: int
    valid_completed: int
    invalid_completed: int
    elapsed_s: float
    first_feasible_s: float | None
    archive: tuple


def dominates(a,b):
    return a!=b and all(x<=y for x,y in zip(a,b))


def insert(archive,score,layout):
    if score in archive or any(dominates(old,score) for old in archive):
        return
    for old in list(archive):
        if dominates(score,old):
            del archive[old]
    archive[score]=layout


def _domain(s,r):
    reserved=s.corridor|s.blocked
    for w,h in r.shapes:
        for y in range(s.height-h+1):
            for x in range(s.width-w+1):
                cells=frozenset((a,b) for a in range(x,x+w) for b in range(y,y+h))
                if cells & reserved:
                    continue
                access=sorted({n for c in cells for n in neighbors(c) if n in s.corridor})
                if not access:
                    continue
                mask=sum(1 << (b*s.width+a) for a,b in cells)
                fringe={n for c in cells for n in neighbors(c) if n not in cells and
                        0<=n[0]<s.width and 0<=n[1]<s.height}
                border=sum(1 << (b*s.width+a) for a,b in fringe)
                for door in access:
                    yield Placement(r.id,x,y,w,h,door),mask,border


def solve(s,budget=25000,seed=None):
    if type(budget) is not int or budget<1:
        raise ValueError("budget must be positive integer")
    start=perf_counter()
    domains={r.id:list(_domain(s,r)) for r in s.rooms}
    order=sorted(domains,key=lambda k:(len(domains[k]),k))
    if seed is not None:
        rng=Random(seed)
        for rid in order:
            rng.shuffle(domains[rid])
    archive={}
    attempts=valid=invalid=0
    first=None
    exhausted=False
    chosen=[]
    def dfs(level,occupied):
        nonlocal attempts,valid,invalid,first,exhausted
        if level==len(order):
            layout=tuple(sorted(p for p,_,_ in chosen))
            if violations(s,layout):
                invalid+=1
                # A disagreement means the solver cannot certify correctness.
                raise RuntimeError("candidate generator and independent validator disagree")
            valid+=1
            if first is None:
                first=perf_counter()-start
            insert(archive,_score_valid(s,layout),layout)
            return
        rid=order[level]
        for p,mask,border in domains[rid]:
            if attempts>=budget:
                exhausted=True
                return
            attempts+=1
            if mask & occupied:
                continue
            conflict=False
            for q,qmask,_ in chosen:
                edge=tuple(sorted((p.room_id,q.room_id)))
                touches=bool(border & qmask)
                if (edge in s.required and not touches) or (edge in s.forbidden and touches):
                    conflict=True
                    break
            if conflict:
                continue
            chosen.append((p,mask,border))
            dfs(level+1,occupied|mask)
            chosen.pop()
            if exhausted:
                return
    if all(domains.values()):
        dfs(0,0)
    return Result("BUDGET_EXHAUSTED" if exhausted else "COMPLETE",attempts,valid,invalid,
                  perf_counter()-start,first,tuple(sorted(archive.items())))
