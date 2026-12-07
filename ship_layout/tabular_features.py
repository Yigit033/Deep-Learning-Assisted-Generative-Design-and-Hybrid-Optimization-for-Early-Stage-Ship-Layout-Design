"""Inference-available tabular features shared by future learned search."""
from .advanced import compatible
from .model import distances
from .search import _domain
from collections import OrderedDict

FEATURE_VERSION="tabular-v1"
FEATURE_NAMES=(
    "width","height","delta_m","room_count","placed_fraction","blocked_fraction",
    "corridor_fraction","occupied_fraction","minimum_area_fraction",
    "target_min_area_fraction","target_shape_count","target_weight_fraction",
    "target_required_fraction","target_forbidden_fraction","candidate_x","candidate_y",
    "candidate_w","candidate_h","candidate_door_x","candidate_door_y",
    "incremental_access","partial_bbox_gap","remaining_domain_mean",
    "remaining_domain_min","empty_domain_fraction","target_domain_fraction",
)


class LazyPaths:
    """Bounded per-context BFS cache; no approximated path distances."""
    def __init__(self,corridor,check=None,capacity=128):
        self.corridor=corridor;self.check=check;self.capacity=capacity;self.cache=OrderedDict()
    def __getitem__(self,cell):
        if cell in self.cache:
            self.cache.move_to_end(cell);return self.cache[cell]
        if self.check is not None:self.check()
        v=distances(self.corridor,cell)
        self.cache[cell]=v
        if len(self.cache)>self.capacity:self.cache.popitem(last=False)
        return v

class FeatureContext:
    """Precompute static domains and path distances for one scenario."""
    def __init__(self,s,domain_filter=None,*,setup_check=None):
        self.s=s
        self._domain_evidence=None
        self._domain_filter=domain_filter
        if setup_check is None:
            self.domains={r.id:[v for v in _domain(s,r) if domain_filter is None or domain_filter(v[0])] for r in s.rooms}
        else:
            self.domains={};self._domain_evidence={}
            for r in s.rooms:
                total=0;admitted=[]
                for v in _domain(s,r,setup_check):
                    total+=1
                    if total%64==0:setup_check()
                    if domain_filter is None or domain_filter(v[0]):admitted.append(v)
                self.domains[r.id]=admitted
                self._domain_evidence[r.id]=(total,tuple(admitted))
        self.by_p={v[0]:v for d in self.domains.values() for v in d}
        if s.width*s.height>2500 or len(s.rooms)>20:
            self.paths=LazyPaths(s.corridor,setup_check)
        else:
            self.paths={}
            for c in s.corridor:
                if setup_check is not None:setup_check()
                self.paths[c]=distances(s.corridor,c)
        self.weights={(a,b):w for a,b,w in s.relations}
        self.rooms={r.id:r for r in s.rooms}
        self.total_weight=max(1,sum(self.weights.values()))
    def legal(self,item,fixed):
        s=self.s
        p,m,b=item
        return all(compatible(s,p,m,b,q,n) for q,n,_ in fixed)
    def vector(self,partial,target,candidate):
        return self._vector(partial,target,candidate)

    def _vector(self,partial,target,candidate,active=None,check=None,remaining_cache=None):
        s=self.s; n=len(s.rooms); area=s.width*s.height
        p=candidate
        if p.room_id!=target or target in {q.room_id for q in partial}:
            raise ValueError("invalid target")
        fixed=[self.by_p[q] for q in partial]
        item=self.by_p[p]
        if not self.legal(item,fixed):
            raise ValueError("illegal candidate")
        if active is not None and (item not in active[target] or set(active)!=set(self.domains)-{q.room_id for q in partial}):
            raise ValueError('incremental state mismatch')
        with_p=fixed+[item]
        placements=tuple(partial)+(p,)
        chosen={q.room_id for q in placements}
        remaining=[]
        cache_key=(item[1],item[2])
        cached=remaining_cache.get(cache_key) if remaining_cache is not None else None
        for rid,domain in self.domains.items():
            if rid not in chosen:
                if cached is not None:
                    remaining.append(cached[rid]);continue
                if active is None:
                    count=sum(self.legal(v,with_p) for v in domain)
                else:
                    # The controller already removed all placements incompatible
                    # with the prefix. Only the new candidate needs checking.
                    count=0
                    for i,v in enumerate(active[rid]):
                        if check is not None and i%256==0:
                            check()
                        count+=self.legal(v,[item])
                remaining.append(count/max(1,len(domain)))
        if remaining_cache is not None and cached is None:
            remaining_cache[cache_key]=dict(zip((rid for rid in self.domains if rid not in chosen),remaining))
        path_norm=max(1,len(s.corridor)-1)*self.total_weight
        incremental=sum(self.weights.get(tuple(sorted((target,q.room_id))),0)*
                        self.paths[p.access][q.access] for q in partial)/path_norm
        gap=(max(q.x+q.w for q in placements)-min(q.x for q in placements))*(
            max(q.y+q.h for q in placements)-min(q.y for q in placements))-sum(q.w*q.h for q in placements)
        room=self.rooms[target]
        values=[s.width,s.height,s.delta_m,n,len(partial)/n,len(s.blocked)/area,
                len(s.corridor)/area,sum(q.w*q.h for q in partial)/area,
                sum(r.min_area_cells for r in s.rooms)/area,
                room.min_area_cells/area,len(room.shapes),
                sum(w for e,w in self.weights.items() if target in e)/self.total_weight,
                sum(target in e for e in s.required)/max(1,n-1),
                sum(target in e for e in s.forbidden)/max(1,n-1),
                p.x/s.width,p.y/s.height,p.w/s.width,p.h/s.height,p.access[0]/s.width,p.access[1]/s.height,
                incremental,gap/area,sum(remaining)/len(remaining) if remaining else 1,
                min(remaining,default=1),sum(v==0 for v in remaining)/max(1,len(remaining)),
                (len(active[target]) if active is not None else sum(self.legal(v,fixed) for v in self.domains[target]))/max(1,len(self.domains[target]))]
        return values


class IncrementalFeatureContext(FeatureContext):
    """Reuse the controller's exact current domains; no persistent/global cache."""
    optimized=True

    def __init__(self,s,domain_filter=None,*,setup_check=None):
        super().__init__(s,domain_filter,setup_check=setup_check)
        self.cache_geometry=False
        self._remaining_cache={}
        self._active=None
        self._prefix=None
        self._target=None
        self._check=None

    def bind(self,partial,target,domains,check):
        # Controller owns these lists and never mutates them in place.
        self._remaining_cache={}
        self._prefix=tuple(partial)
        self._target=target
        self._active=domains
        self._check=check

    def vector(self,partial,target,candidate):
        if tuple(partial)!=self._prefix or target!=self._target or self._active is None:
            raise ValueError("feature context not bound to current search state")
        return self._vector(partial,target,candidate,self._active,self._check,self._remaining_cache if self.cache_geometry else None)


def heuristic(values):
    """Lower is preferred. Fixed, untuned local cost and domain pressure."""
    return values[20]+values[21]+(1-values[23])+2*values[24]
