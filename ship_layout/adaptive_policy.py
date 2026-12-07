"""Explicit bounded soft-ranking policy. No candidate pruning."""
from dataclasses import dataclass
from math import isfinite

class RankAllowanceExpired(Exception):
    """Only the AI sub-budget expired; classical search may continue."""

@dataclass(frozen=True)
class AdaptiveConfig:
    shortlist:int=16
    max_pair_checks:int=12000
    total_fraction:float=.20
    call_limit_s:float=.04
    reserve_s:float=.03
    local_first:bool=True
    diverse_shortlist:bool=False
    def __post_init__(self):
        if type(self.local_first) is not bool or type(self.diverse_shortlist) is not bool:
            raise ValueError('invalid policy switches')
        if type(self.shortlist) is not int or self.shortlist<2 or type(self.max_pair_checks) is not int or self.max_pair_checks<1:
            raise ValueError("invalid adaptive candidate bounds")
        if not all(isfinite(x) and x>0 for x in (self.total_fraction,self.call_limit_s,self.reserve_s)) or self.total_fraction>=1:
            raise ValueError("invalid adaptive time bounds")

def diverse_partition(values,count):
    """Sample distinct footprint positions across the geometric domain; preserve entire tail."""
    if not 1<=count<=len(values):raise ValueError("invalid shortlist size")
    groups={}
    for i,item in enumerate(values):
        p=item[0];groups.setdefault((p.x,p.y,p.w,p.h),[]).append(i)
    keys=sorted(groups)
    chosen=[]
    n=min(count,len(keys))
    for j in range(n):
        k=keys[j*(len(keys)-1)//max(1,n-1)]
        chosen.append(groups[k][0])
    used=set(chosen)
    if len(chosen)<count:
        for i in range(len(values)):
            if i not in used:
                chosen.append(i);used.add(i)
                if len(chosen)==count:break
    return [values[i] for i in chosen],[v for i,v in enumerate(values) if i not in used]
