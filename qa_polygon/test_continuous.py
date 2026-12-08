import unittest, copy, json
from shapely.geometry import box, LineString, mapping
from ship_layout.polygon_research.continuous import generate, refine, run, evaluate, materialize, digest
from ship_layout.polygon_research.access_engine import AccessProblem
from ship_layout.polygon_research.polygon_engine import Pose
from ship_layout.polygon_research.independent_access_audit import audit

def fixture(n=2):
    width=3*n
    return {'version':'polygon-access-pilot-v2','source_kind':'declared_synthetic_research',
            'boundary':mapping(box(0,0,width,3)), 'corridor':mapping(box(0,1,width,2)),
            'exclusions':[], 'rooms':[{'id':str(i),'shape':mapping(box(0,0,1,1)),
                'door':mapping(LineString([(.1,0),(.9,0)])), 'min_area_m2':1,
                'poses':[[1.3+2*i,2]]} for i in range(n)],
            'relations':[[str(i),str(i+1),1] for i in range(n-1)], 'access':{'clearance_radius_m':.2,'min_door_width_m':.7,
                'max_door_to_access_m':width+1,'access_points':{'left':[.5,1.5]},'waypoints':[]}}

class ContinuousTests(unittest.TestCase):
    def test_generation(self):
        p=fixture();before=copy.deepcopy(p)
        g,m=generate(p,per_room=12)
        self.assertEqual(p,before)
        self.assertEqual(g['boundary'],p['boundary'])
        self.assertTrue(all(v>1 for v in m['valid_candidates'].values()))
        ap=AccessProblem(g)
        for r in g['rooms']:
            self.assertTrue(all(ap.local_valid(ap.candidate(r['id'],Pose(*v))) for v in r['poses']))
        self.assertTrue(any(v[2]%360==180 for r in g['rooms'] for v in r['poses']))
    def test_refinement_strict(self):
        p=fixture();seed={r['id']:r['poses'][0]+[0] for r in p['rooms']}
        initial=evaluate(AccessProblem(p),{k:Pose(*v) for k,v in seed.items()})
        out,m=refine(p,[seed],seconds=4)
        self.assertGreater(m['accepted'],0)
        self.assertTrue(any(d['objectives_mm'][1]<initial[1] for d in out))
        self.assertTrue(any(d['layout']!=seed for d in out))
        for d in out:
            declared=materialize(p,{k:Pose(*v) for k,v in d['layout'].items()})
            self.assertEqual(d['materialized_project_sha256'],digest(declared))
            self.assertTrue(audit(declared,d['layout'],d['certificates'])['pass'])
    def test_cp_sat_pipeline(self):
        r=run(fixture(),per_room=10,search_seconds=3,refinement_seconds=2)
        self.assertTrue(r['baseline']);self.assertTrue(r['designs'])
        self.assertFalse(r['continuous_complete'])
        for b in r['baseline']:
            self.assertTrue(any(all(x<=y for x,y in zip(d['objectives_mm'],b['objectives_mm'])) for d in r['designs']))
    def test_no_feasible_not_global_infeasible(self):
        p=fixture();p['access']['min_door_width_m']=2
        r=run(p,per_room=4,backend='cp_sat',search_seconds=1,refinement_seconds=1)
        self.assertEqual(r['status'],'NO_FEASIBLE_FOUND')
        self.assertFalse(r['continuous_complete'])
    def test_gate(self):
        p=fixture();p['source_kind']='real_cad_review_candidate'
        with self.assertRaises(ValueError):run(p)
    def test_obstacle_and_overlap(self):
        p=fixture();p['exclusions']=[mapping(box(0,2,1.2,3))]
        g,m=generate(p,per_room=12);ap=AccessProblem(g)
        self.assertIsNone(evaluate(ap,{'0':Pose(0,2),'1':Pose(2,2)}))
        self.assertIsNone(evaluate(ap,{'0':Pose(2,2),'1':Pose(2,2)}))
    def test_budgets(self):
        with self.assertRaises(ValueError):generate(fixture(),per_room=301)
        with self.assertRaises(ValueError):refine(fixture(),[],initial_step_m=.01,min_step_m=.1)
        with self.assertRaises(TimeoutError):generate(fixture(),seconds=1e-12)
    def test_nonorthogonal_alignment(self):
        # Check a rotated portal alignment, separately from whole-geometry feasibility.
        from ship_layout.polygon_research.continuous import aligned_pose
        from ship_layout.polygon_research.polygon_engine import transform
        door=LineString([(.1,0),(.9,0)]);edge=((0,0),(4,3))
        p=aligned_pose(door,edge,2.5);d=transform(door,p)
        self.assertAlmostEqual(d.length,.8)
        self.assertTrue(LineString(edge).buffer(1e-9).covers(d))
        self.assertAlmostEqual(p.angle,36.86989764584402)
    def test_empty_nsga_domain(self):
        p=fixture();p['access']['min_door_width_m']=2
        r=run(p,per_room=4,backend='reference_nsga2',search_seconds=1,refinement_seconds=1)
        self.assertEqual(r['status'],'NO_FEASIBLE_FOUND')

if __name__=='__main__':unittest.main()
