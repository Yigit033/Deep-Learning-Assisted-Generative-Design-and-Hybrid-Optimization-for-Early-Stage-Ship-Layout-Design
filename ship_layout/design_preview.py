"""Actual solver outputs for inspectable synthetic design alternatives."""
import argparse
from dataclasses import asdict
from html import escape
import json
from pathlib import Path

from .model import parse_scenario
from .hybrid import solve_hybrid
from .metric_bridge import compile_design,validate_metric
from .metrics import archive_metrics
from .rankers import TabularRanker
from .validator import objectives

COLORS=("#91b7d5","#add4c5","#e1c6a0","#c6bce0","#9fced8","#d8b6b6","#c4d4a6","#e2d8aa")

def svg(s,archive,title,raw=None,mapping=None):
    # Render actual coordinates, not a generated illustration. One panel per Pareto representative.
    scale=min(32,760/max(s.width,s.height))
    pad=24; top=56; panel_h=s.height*scale+100
    height=top+max(1,len(archive))*panel_h
    width=max(660,s.width*scale+2*pad)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
         '<rect width="100%" height="100%" fill="#f8fafc"/>',
         f'<text x="24" y="27" font-family="sans-serif" font-size="18" font-weight="bold" fill="#152b40">{escape(title)}</text>',
         '<text x="24" y="46" font-family="sans-serif" font-size="11" fill="#475569">SYNTHETIC RESEARCH DEMO • not a real vessel or certified layout</text>']
    def rect(x,y,w,h,fill,stroke="#cbd5e1"):
        return f'<rect x="{pad+x*scale}" y="{base+y*scale}" width="{w*scale}" height="{h*scale}" fill="{fill}" stroke="{stroke}" stroke-width=".7"/>'
    for i,(score,layout) in enumerate(archive):
        base=top+i*panel_h+27
        out.append(f'<text x="24" y="{base-9}" font-family="sans-serif" font-size="13" fill="#152b40">Alternative {i+1} | objectives {score[0]}, {score[1]} | cell {s.delta_m:g} m</text>')
        out.append(rect(0,0,s.width,s.height,"white"))
        for x,y in sorted(s.blocked):out.append(rect(x,y,1,1,"#cbd5e1"))
        for x,y in sorted(s.corridor):out.append(rect(x,y,1,1,"#64748b"))
        for x,y in sorted(s.exits):out.append(rect(x,y,1,1,"#f59e0b"))
        for j,p in enumerate(layout):
            out.append(rect(p.x,p.y,p.w,p.h,COLORS[j%len(COLORS)],"#334155"))
            label=escape(p.room_id.replace("_"," "))
            font=min(12,scale*p.w/max(len(label)*.55,1))
            out.append(f'<text x="{pad+(p.x+p.w/2)*scale}" y="{base+(p.y+p.h/2)*scale}" font-family="sans-serif" font-size="{font}" text-anchor="middle" fill="#0f172a">{label}</text>')
            ax,ay=p.access
            out.append(f'<circle cx="{pad+(ax+.5)*scale}" cy="{base+(ay+.5)*scale}" r="{scale*.13}" fill="#f8fafc" stroke="#0f172a"/>')
        if raw is not None:
            x0,y0=mapping["origin_m"];d=s.delta_m
            for ring in [raw["boundary"]["shell"]]+raw["boundary"]["holes"]:
                points=" ".join(f"{pad+(x-x0)/d*scale},{base+(y-y0)/d*scale}" for x,y in ring)
                out.append(f'<polyline points="{points}" fill="none" stroke="#0f172a" stroke-width="2"/>')
        out.append(f'<text x="24" y="{base+s.height*scale+20}" font-family="sans-serif" font-size="11" fill="#475569">Slate: corridor | gray: excluded grid | amber: access endpoints | dots: room access cells</text>')
    if not archive:
        out.append('<text x="24" y="85" font-family="sans-serif" fill="#475569">No feasible design returned within budget.</text>')
    return "\n".join(out+["</svg>"])

def run(out,ml_dir):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    ranker=TabularRanker(ml_dir/"development-model.joblib",ml_dir/"report.json",trusted=True)
    metric=json.loads(Path("examples/metric_civilian_demo.json").read_text())
    simple=json.loads(Path("examples/civilian_deck.json").read_text())
    rows=[]
    for raw in (simple,metric):
        is_metric=raw is metric
        s,mapping=compile_design(raw) if is_metric else (parse_scenario(raw),None)
        for method in ("local","ml"):
            r=solve_hybrid(s,method,ranker=ranker if method=="ml" else None,
                           seed=7,budget=500,seconds=10.,optimized=True)
            m=archive_metrics(s,r.archive)
            designs=[]
            for score,layout in r.archive:
                if objectives(s,layout)!=score:raise RuntimeError("archive verification failed")
                decoded=validate_metric(raw,s,mapping["origin_m"],layout) if is_metric else None
                designs.append({"objectives":list(score),"placements":[asdict(p) for p in layout],
                                "metric_audit":decoded})
            filename=f'{"metric" if is_metric else "toy"}-{method}.svg'
            (out/filename).write_text(svg(s,r.archive,f'{s.id} | {method}',raw if is_metric else None,mapping),encoding="utf-8")
            row={"scenario":s.id,"method":method,"source_kind":"synthetic","status":r.status,
                 "budget":500,"seconds":10.,"seed":7,"elapsed_s":r.elapsed_s,
                 "work":r.work,"metrics":m,"mapping":mapping,"designs":designs,"preview":filename,
                 "model_note":"frozen toy-domain ML, exploratory transfer only" if is_metric and method=="ml" else None}
            rows.append(row)
            print("DESIGN_OUTPUT "+json.dumps({"scenario":s.id,"method":method,"status":r.status,
                  "metrics":m,"mapping":mapping,"valid_completed":r.work["valid_completed"],
                  "elapsed_s":r.elapsed_s,"first_design":designs[0] if designs else None},allow_nan=False),flush=True)
    report={"schema_version":"0.18","runs":rows,"holdout_files_read":False,
            "real_vessel_geometry_used":False,"warning":"Synthetic demonstrators, not matched-budget scientific comparisons or real vessel validation. Fixed corridor and grid rectangles only."}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("results/design-preview"))
    p.add_argument("--ml",type=Path,default=Path("results/ml-pilot"))
    a=p.parse_args()
    run(a.output,a.ml)
if __name__=="__main__":
    main()
