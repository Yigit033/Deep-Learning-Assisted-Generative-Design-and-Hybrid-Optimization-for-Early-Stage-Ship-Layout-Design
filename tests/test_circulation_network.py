import unittest,importlib.util,json
from pathlib import Path
from ship_layout.model import parse_scenario,distances
from ship_layout.search import _domain,fast_domain
from ship_layout.tabular_features import LazyPaths
from ship_layout.concept_project import compile_project,generate
from ship_layout.engineering_comparison import rect
from ship_layout.circulation_network import validate_segments
HAS=importlib.util.find_spec("shapely") is not None

class NetworkTests(unittest.TestCase):
    def test_fast_bitboards_exact(self):
        import random
        for seed in range(12):
            rng=random.Random(seed)
            raw={"id":"parity","width":8,"height":6,"delta_m":.5,
                 "corridor":[[x,2] for x in range(8)]+[[4,y] for y in (0,1,3,4,5)],
                 "blocked":[[x,y] for x in range(8) for y in (0,1,3,4,5) if x!=4 and rng.random()<.12],
                 "exits":[[0,2]],"rooms":[{"id":"a","min_area_cells":1,"shapes":[[1,1],[2,3],[3,2],[1,4]]}],
                 "relations":[],"required":[],"forbidden":[]}
            s=parse_scenario(raw)
            self.assertEqual(list(_domain(s,s.rooms[0])),list(fast_domain(s,s.rooms[0])))
    def test_lazy_path_cache_exact_and_bounded(self):
        hall=frozenset((i,0) for i in range(20));p=LazyPaths(hall,capacity=3)
        for c in sorted(hall):self.assertEqual(p[c],distances(hall,c))
        self.assertLessEqual(len(p.cache),3)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_network_capacity_and_model_guard(self):
        for n in (24,32):
            p=json.loads(Path(f"examples/concept_project_{n}_network.json").read_text())
            c=compile_project(p);self.assertEqual(len(c.scenario.rooms),n)
            self.assertGreater(c.scenario.width*c.scenario.height,2500)
            self.assertEqual(c.circulation_network["full_width_joins"],1)
            self.assertEqual(len(distances(c.scenario.corridor,min(c.scenario.exits))),len(c.scenario.corridor))
            with self.assertRaisesRegex(ValueError,"not admitted"):generate(p,1,7,object())
            from ship_layout.engineering_features import EngineeringEncoder
            with self.assertRaisesRegex(ValueError,"not validated"):EngineeringEncoder(c)
    def test_null_segments_rejected(self):
        p=json.loads(Path("examples/concept_project_24_network.json").read_text())
        p["corridor_segments"]=None
        with self.assertRaisesRegex(ValueError,"corridor_segments"):compile_project(p)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_narrow_joint_and_mismatched_union_rejected(self):
        raw={"delta_m":.5,"circulation":rect(0,0,4,2)}
        with self.assertRaisesRegex(ValueError,"union"):validate_segments(raw,[rect(0,0,3,2)],2,(0,0))
        raw["circulation"]={"shell":[[0,0],[3,0],[3,1],[5,1],[5,3],[2,3],[2,2],[0,2],[0,0]],"holes":[]}
        with self.assertRaisesRegex(ValueError,"joint"):validate_segments(raw,[rect(0,0,3,2),rect(2,1,3,2)],2,(0,0))
    @unittest.skipUnless(HAS,"optional geometry")
    def test_contiguous_contact_at_network_corner(self):
        from shapely.geometry import box,Point
        from shapely.ops import unary_union
        from ship_layout.circulation_network import continuous_contact
        g=box(0,0,2,2);hall=unary_union([box(0,2,1,3),box(1,2,2,4),box(2,0,3,4)])
        self.assertAlmostEqual(continuous_contact(g,hall,Point(1,2)),2)
        self.assertAlmostEqual(continuous_contact(g,hall,Point(2,1)),2)
if __name__=="__main__":unittest.main()
