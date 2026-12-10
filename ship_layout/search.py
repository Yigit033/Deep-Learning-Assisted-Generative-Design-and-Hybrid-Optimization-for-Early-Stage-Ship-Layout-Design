"""Finite-grid reference search. Complete enumeration is for tiny cases."""
from dataclasses import dataclass
from random import Random
from math import isfinite
from time import perf_counter
from .model import Placement, neighbors, HULL_EPS
from .validator import violations, _score_valid, AREA_MARGIN_M2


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


def _domain(s,r,check=None):
    if s.hull is not None:
        yield from hull_domain(s,r,check)
        return
    if s.width*s.height>2500 or len(s.rooms)>20:
        yield from fast_domain(s,r,check)
        return
    reserved=s.corridor|s.blocked
    for w,h in r.shapes:
        for y in range(s.height-h+1):
            for x in range(s.width-w+1):
                if check is not None and x%16==0:check()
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


def solve(s,budget=25000,seed=None,*,seconds=None):
    if type(budget) is not int or budget<1:
        raise ValueError("budget must be positive integer")
    if seconds is not None and (not isfinite(seconds) or seconds<=0):
        raise ValueError('seconds must be finite and positive')
    start=perf_counter()
    deadline=None if seconds is None else start+seconds
    def timed_out():
        return deadline is not None and perf_counter()>=deadline
    domains={}
    for r in s.rooms:
        d=[]
        for item in _domain(s,r):
            if timed_out():
                return Result('TIME_LIMIT',0,0,0,perf_counter()-start,None,())
            d.append(item)
        domains[r.id]=d
        if timed_out():
            return Result('TIME_LIMIT',0,0,0,perf_counter()-start,None,())
    order=sorted(domains,key=lambda k:(len(domains[k]),k))
    if seed is not None:
        rng=Random(seed)
        for rid in order:
            rng.shuffle(domains[rid])
    archive={}
    attempts=valid=invalid=0
    first=None
    exhausted=False
    timed=False
    chosen=[]
    def dfs(level,occupied):
        nonlocal attempts,valid,invalid,first,exhausted,timed
        if timed_out():
            exhausted=timed=True
            return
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
            if timed_out():
                exhausted=timed=True
                return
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
    return Result("TIME_LIMIT" if timed else ("BUDGET_EXHAUSTED" if exhausted else "COMPLETE"),attempts,valid,invalid,
                  perf_counter()-start,first,tuple(sorted(archive.items())))

def fast_domain(s,r,check=None):
    """Exact bitboard rectangle enumeration; no per-candidate cell-set construction."""
    W,H=s.width,s.height
    reserved=sum(1<<(y*W+x) for x,y in s.blocked|s.corridor)
    corridor=sum(1<<(y*W+x) for x,y in s.corridor)
    for w,h in r.shapes:
        if w>W or h>H:continue
        row=(1<<w)-1
        base=sum(row<<(j*W) for j in range(h))
        side=sum(1<<(j*W) for j in range(h))
        for y in range(H-h+1):
            for x in range(W-w+1):
                if check is not None and x%16==0:check()
                shift=y*W+x
                mask=base<<shift
                if mask&reserved:continue
                border=0
                if x:border|=side<<(shift-1)
                if x+w<W:border|=side<<(shift+w)
                if y:border|=row<<(shift-W)
                if y+h<H:border|=row<<(shift+h*W)
                access=border&corridor
                if not access:continue
                doors=[]
                while access:
                    bit=access&-access;i=bit.bit_length()-1;access^=bit
                    doors.append((i%W,i//W))
                for door in sorted(doors):
                    yield Placement(r.id,x,y,w,h,door),mask,border


def _hull_tables(s):
    """Bitboards and an area prefix sum for ``hull_domain``; cached per scenario."""
    key=(s.width,s.height,s.blocked,s.corridor)
    cached=s.hull.__dict__.get("_tables")
    if cached is not None and all(a is b for a,b in zip(cached[0],key)):return cached[1]
    W,H=s.width,s.height
    bit=lambda c:1<<(c[1]*W+c[0])
    closed_r=closed_u=partial_r=partial_u=cut=0
    for (a,b),v in s.hull.edge:
        horizontal=a[1]==b[1]
        if v<=HULL_EPS:
            if horizontal:closed_r|=bit(a)
            else:closed_u|=bit(a)
        if v<1-HULL_EPS:
            if horizontal:partial_r|=bit(a)
            else:partial_u|=bit(a)
    for c,v in s.hull.share:
        if v<1:cut|=bit(c)
    reserved=s.blocked|s.corridor
    prefix=[[0.0]*(W+1) for _ in range(H+1)]
    for y in range(H):
        run=0.0
        for x in range(W):
            if (x,y) not in reserved:run+=s.hull.cell((x,y))
            prefix[y+1][x+1]=prefix[y][x+1]+run
    tables=(closed_r,closed_u,partial_r,partial_u,cut,prefix)
    s.hull.__dict__["_tables"]=(key,tables)
    return tables


def hull_domain(s,r,check=None):
    """Rectangles clipped by the free deck (``Scenario.hull``).

    Same enumeration order as ``fast_domain``. Rooms touch only through cell
    edges with a positive shared length, and a door needs a whole edge on
    the corridor. A room's area (its free-deck part) must lie within the
    room's limits; a cut rectangle must be one connected piece and must not
    surround a fixed space or hole. Decisions match ``validator.hull_room``.
    """
    W,H=s.width,s.height
    reserved=sum(1<<(y*W+x) for x,y in s.blocked|s.corridor)
    corridor=sum(1<<(y*W+x) for x,y in s.corridor)
    closed_r,closed_u,partial_r,partial_u,cut,prefix=_hull_tables(s)
    d2=s.delta_m**2;low,high=s.hull.limits(r.id)
    low+=AREA_MARGIN_M2;high-=AREA_MARGIN_M2
    for w,h in r.shapes:
        if w>W or h>H:continue
        row=(1<<w)-1
        base=sum(row<<(j*W) for j in range(h))
        side=sum(1<<(j*W) for j in range(h))
        for y in range(H-h+1):
            for x in range(W-w+1):
                if check is not None and x%16==0:check()
                shift=y*W+x
                mask=base<<shift
                if mask&reserved:continue
                touch=full=0
                if x:
                    f=side<<(shift-1);touch|=f&~closed_r;full|=f&~partial_r
                if x+w<W:
                    f=side<<(shift+w);touch|=f&~(closed_r<<1);full|=f&~(partial_r<<1)
                if y:
                    f=row<<(shift-W);touch|=f&~closed_u;full|=f&~partial_u
                if y+h<H:
                    f=row<<(shift+h*W);touch|=f&~(closed_u<<W);full|=f&~(partial_u<<W)
                access=full&corridor
                if not access:continue
                if mask&cut:
                    # Prefix sums reject quickly; the decision uses the
                    # validator's own exactly rounded sum.
                    area=(prefix[y+h][x+w]-prefix[y][x+w]-prefix[y+h][x]+prefix[y][x])*d2
                    if area<low-1e-6 or area>high+1e-6:continue
                    cells=[(a,b) for a in range(x,x+w) for b in range(y,y+h)]
                    area=s.hull.area(cells)*d2
                    if area<low or area>high or not s.hull.connected(cells) or s.hull.surrounds(x,y,w,h):continue
                elif w*h*d2>high:continue
                doors=[]
                while access:
                    bit=access&-access;i=bit.bit_length()-1;access^=bit
                    doors.append((i%W,i//W))
                for door in sorted(doors):
                    yield Placement(r.id,x,y,w,h,door),mask,touch
