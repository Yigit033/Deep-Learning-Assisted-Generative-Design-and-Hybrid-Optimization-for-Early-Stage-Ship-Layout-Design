"""Small reproducible development demonstration; no matched-budget superiority claim."""
import json
from test_continuous import fixture
from ship_layout.polygon_research.continuous import run, refine, evaluate
from ship_layout.polygon_research.access_engine import AccessProblem
from ship_layout.polygon_research.polygon_engine import Pose
def main():
    rows=[]
    for n in (2,6):
        p=fixture(n);seed={r['id']:r['poses'][0]+[0] for r in p['rooms']}
        q=evaluate(AccessProblem(p),{k:Pose(*v) for k,v in seed.items()})
        a,am=refine(p,[seed],seconds=3)
        r=run(p,per_room=8,search_seconds=3,refinement_seconds=3)
        rows.append({'rooms':n,'seed_objectives_mm':q,'seed_refined':[d['objectives_mm'] for d in a],
                     'seed_refinement':am,'generation':r['generation'],'finite_front':[d['objectives_mm'] for d in r['baseline']],
                     'refined_front':[d['objectives_mm'] for d in r['designs']],'refinement':r['refinement'],'timing_s':r['timing_s']})
        assert r['designs'] and all(d['independent_audit']['pass'] for d in r['designs'])
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
