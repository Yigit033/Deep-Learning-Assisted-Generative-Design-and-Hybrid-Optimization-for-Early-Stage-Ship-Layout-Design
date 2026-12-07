"""CLI: python -m ship_layout scenario.json --budget 25000."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from .model import parse_scenario
from .search import solve


def main():
    parser=argparse.ArgumentParser(description="Civilian concept-layout reference search")
    parser.add_argument("scenario",type=Path)
    parser.add_argument("--budget",type=int,default=25000)
    parser.add_argument("--seed",type=int)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    try:
        s=parse_scenario(json.loads(args.scenario.read_text(encoding="utf-8")))
        r=solve(s,args.budget,args.seed)
        weight=sum(w for _,_,w in s.relations)
        payload={"schema_version":"0.2","scenario_id":s.id,"status":r.status,
                 "budget":args.budget,"seed":args.seed,"attempts":r.attempts,
                 "valid_completed":r.valid_completed,"invalid_completed":r.invalid_completed,
                 "elapsed_s":r.elapsed_s,"first_feasible_s":r.first_feasible_s,
                 "archive":[{"raw_objectives":list(score),
                             "access_m":score[0]*s.delta_m/weight if weight else 0,
                             "compactness_gap":score[1]/(s.width*s.height),
                             "placements":[asdict(p) for p in layout]}
                            for score,layout in r.archive]}
        out=json.dumps(payload,indent=2,allow_nan=False)+"\n"
        if args.output:
            args.output.write_text(out,encoding="utf-8")
        else:
            print(out,end="")
    except (ValueError,OSError,TypeError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
