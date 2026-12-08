import copy, itertools, unittest
from shapely.geometry import box, LineString, mapping
from ship_layout.polygon_research.advanced_polygon import Compiled, oracle
from ship_layout.polygon_research.integration import run

def fixture():
    return {'version':'polygon-access-pilot-v2','source_kind':'declared_synthetic_research',
            'boundary':mapping(box(0,0,4,3)), 'corridor':mapping(box(0,1,4,2)),
            'exclusions':[], 'rooms':[{'id':rid,'shape':mapping(box(0,0,1,1)),
                'door':mapping(LineString([(.1,0),(.9,0)])), 'min_area_m2':1,
                'poses':[[x,2] for x in range(4)]} for rid in ('a','b')],
            'relations':[['a','b',1]], 'access':{'clearance_radius_m':.2,'min_door_width_m':.7,
                'max_door_to_access_m':10,'access_points':{'left':[.5,1.5]},'waypoints':[]}}

class IntegrationTests(unittest.TestCase):
    def check_exact(self, backend):
        p=fixture(); c=Compiled(p); expected,n=oracle(c)
        self.assertEqual(n,12); r=run(p,backend=backend,seconds=10)
        self.assertEqual(r['status'],'FINITE_FRONT_COMPLETE')
        self.assertEqual({tuple(d['objectives_mm']) for d in r['designs']},set(expected))
        self.assertTrue(all(d['independent_audit']['pass'] for d in r['designs']))
        p['rooms'][0]['poses']=p['rooms'][1]['poses']=[[0,2]]
        self.assertEqual(run(p,backend=backend)['status'],'FINITE_INFEASIBLE')
    def test_highs(self):self.check_exact('highs_milp')
    def test_cp_sat(self):
        # Mandatory in CI. No skip, no substitute backend.
        self.check_exact('cp_sat')
    def test_nsga(self):
        r=run(fixture(),backend='reference_nsga2',seconds=1)
        self.assertTrue(r['designs']);self.assertFalse(r['meta']['complete_finite_quantized_front'])
    def test_real_rejected(self):
        p=fixture();p['source_kind']='real_cad_review_candidate'
        for b in ('cp_sat','highs_milp','reference_nsga2'):
            with self.assertRaises(ValueError):run(p,backend=b)
    def test_bad_backend(self):
        with self.assertRaises(ValueError):run(fixture(),backend='auto')
    def test_unknown_not_infeasible(self):
        r=run(fixture(),backend='highs_milp',seconds=1e-12)
        self.assertNotEqual(r['status'],'FINITE_INFEASIBLE')
    def test_hash_stable(self):
        a=run(fixture(),backend='highs_milp'); b=run(copy.deepcopy(fixture()),backend='highs_milp')
        self.assertEqual(a['input_sha256'],b['input_sha256'])
        self.assertFalse(a['verified_real_vessel']);self.assertFalse(a['training_eligible'])
    def test_shared_grid_geometry(self):
        from ship_layout.model import parse_scenario, Placement
        from ship_layout.validator import violations, objectives
        s=parse_scenario({'id':'shared','width':4,'height':3,'delta_m':1,
            'corridor':[[x,1] for x in range(4)],'blocked':[], 'exits':[[0,1]],
            'rooms':[{'id':r,'min_area_cells':1,'shapes':[[1,1]]} for r in ('a','b')],
            'relations':[['a','b',1]],'required':[],'forbidden':[]})
        c=Compiled(fixture()); count=0
        for g in itertools.product(*c.domains):
            ps=[c.candidates[i].pose for i in g]; layout=tuple(Placement(r,int(p.x),2,1,1,(int(p.x),1)) for r,p in zip(c.rooms,ps))
            v,q=c.evaluate(g); self.assertEqual(not v,not violations(s,layout));count+=1
            if not v:
                self.assertEqual(q[0],1000*objectives(s,layout)[0]+400)
        self.assertEqual(count,16)

if __name__=='__main__':unittest.main()
