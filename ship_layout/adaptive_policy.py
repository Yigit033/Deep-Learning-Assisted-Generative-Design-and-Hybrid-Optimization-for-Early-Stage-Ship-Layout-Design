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
    def __post_init__(self):
        if type(self.shortlist) is not int or self.shortlist<2 or type(self.max_pair_checks) is not int or self.max_pair_checks<1:
            raise ValueError("invalid adaptive candidate bounds")
        if not all(isfinite(x) and x>0 for x in (self.total_fraction,self.call_limit_s,self.reserve_s)) or self.total_fraction>=1:
            raise ValueError("invalid adaptive time bounds")
