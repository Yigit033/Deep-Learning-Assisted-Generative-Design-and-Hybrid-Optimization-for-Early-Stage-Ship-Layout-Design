"""Run a reproducible smoke comparison; budgets are deliberately method-specific."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import platform
from importlib.metadata import version

from .model import parse_scenario
from .search import solve
from .advanced import solve_cp_sat, solve_nsga2


def pack(s, archive):
    total=sum(w for _,_,w in s.relations)
    return [{"raw_objectives":list(score),
             "access_m":score[0]*s.delta_m/total if total else 0,
             "compactness_gap":score[1]/(s.width*s.height),
             "placements":[asdict(p) for p in layout]}
            for score,layout in archive]


def compare(s, seed=1, nodes=25000, seconds=10.0, population=32, generations=20):
    r=solve(s,nodes,seed)
    results=[{"method":"reference","status":r.status,"elapsed_s":r.elapsed_s,
              "budget":{"nodes":nodes,"seed":seed},
              "work":{"attempts":r.attempts,"valid_completed":r.valid_completed},
              "archive":pack(s,r.archive)}]
    for result in (solve_cp_sat(s,seconds,seed),solve_nsga2(s,population,generations,seed)):
        row=asdict(result)
        row["archive"]=pack(s,result.archive)
        results.append(row)
    return {"schema_version":"0.3","scenario_id":s.id,
            "environment":{"python":platform.python_version(),"platform":platform.platform(),
                           "ortools":version("ortools"),"pymoo":version("pymoo"),
                           "numpy":version("numpy")},
            "warning":"Method-specific budgets; smoke comparison, not a fair performance ranking.",
            "results":results}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scenario",type=Path)
    p.add_argument("--nodes",type=int,default=25000)
    p.add_argument("--seconds",type=float,default=10)
    p.add_argument("--population",type=int,default=32)
    p.add_argument("--generations",type=int,default=20)
    p.add_argument("--seed",type=int,default=1)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    try:
        s=parse_scenario(json.loads(a.scenario.read_text(encoding="utf-8")))
        d=compare(s,a.seed,a.nodes,a.seconds,a.population,a.generations)
        out=json.dumps(d,indent=2,allow_nan=False)+"\n"
        if a.output:
            a.output.write_text(out,encoding="utf-8")
        else:
            print(out,end="")
    except (ValueError,TypeError,OSError,ImportError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
