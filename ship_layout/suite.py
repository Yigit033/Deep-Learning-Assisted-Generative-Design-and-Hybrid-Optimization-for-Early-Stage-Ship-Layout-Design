"""Versioned civilian pilot cases; not training data or a final test set."""
from copy import deepcopy
import hashlib
import json

from .model import parse_scenario

SUITE_VERSION = "pilot-v1"


def canonical_hash(data):
    raw=json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _case(name,w,h,corridor,n,shape=(2,2),blocked=(),required=(),forbidden=()):
    ids=[f"space_{i:02d}" for i in range(n)]
    return {"id":name,"width":w,"height":h,"delta_m":0.5,
            "corridor":[list(c) for c in sorted(corridor)],
            "blocked":[list(c) for c in sorted(blocked)],
            "exits":[list(min(corridor))],
            "rooms":[{"id":rid,"min_area_cells":shape[0]*shape[1],"shapes":[list(shape)]} for rid in ids],
            "relations":[[ids[i],ids[i+1],1+i%3] for i in range(n-1)],
            "required":[list(x) for x in required],"forbidden":[list(x) for x in forbidden]}


def pilot_cases():
    tiny=_case("tiny-tradeoff",3,3,{(x,1) for x in range(3)},2,(1,1))
    straight=_case("straight-6",10,7,{(x,3) for x in range(10)},6,blocked=[(9,0)])
    bend=_case("bent-8",12,8,{(x,3) for x in range(7)}|{(6,y) for y in range(3,5)}|
               {(x,4) for x in range(6,12)},8,blocked=[(11,0),(0,7)])
    mixed=_case("mixed-10",14,7,{(x,3) for x in range(14)},10,
                required=[("space_00","space_01")],forbidden=[("space_02","space_03")])
    mixed["rooms"][2]["shapes"]=[[1,4],[2,2],[4,1]]
    mixed["rooms"][5]["shapes"]=[[2,2],[3,2]]
    impossible=_case("impossible-tiny",3,3,{(x,1) for x in range(3)},2,(1,1),
                     blocked=[(1,0),(2,0),(0,2),(1,2),(2,2)])
    result=[]
    for family,expected,data in [
        ("tiny",True,tiny),("straight",True,straight),("bent",None,bend),
        ("mixed",None,mixed),("impossible",False,impossible)]:
        parse_scenario(data)
        result.append({"family_id":family,"expected_feasible":expected,
                       "sha256":canonical_hash(data),"scenario":deepcopy(data)})
    return result
