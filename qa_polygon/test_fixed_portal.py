import copy,unittest
from shapely.geometry import box,LineString,mapping
from ship_layout.polygon_research.fixed_portal import adapt,run,verify,VERSION

def line(a,b):return mapping(LineString([a,b]))
def fixture(gap=.05):
    y=2+gap
    return {"version":VERSION,"source_kind":"declared_synthetic_research",
        "boundary":mapping(box(0,0,5,4)),"corridor":mapping(box(0,1,5,2)),"exclusions":[],
        "rooms":[{"id":"a","shape":mapping(box(0,0,1,1)),"door":line((.1,0),(.9,0)),
                  "min_area_m2":1,"poses":[[0,y],[1,y]]},
                 {"id":"b","shape":mapping(box(0,0,1,1)),"door":line((.1,0),(.9,0)),
                  "min_area_m2":1,"poses":[[3,2]]}],
        "relations":[["a","b",1]],"access":{"clearance_radius_m":.2,"min_door_width_m":.7,"max_door_to_access_m":10,
            "access_points":{"left":[.5,1.5]},"waypoints":[[.5,1.5],[3.5,1.5]]},
        "max_passage_depth_m":.3,"fixed_passages":[{"id":"P1","room_id":"a","room_face":line((.1,y),(.9,y)),
            "corridor_face":line((.1,2),(.9,2)),"polygon":mapping(box(.1,2,.9,y))}]}

class PortalQA(unittest.TestCase):
    def test_gaps_and_route(self):
        for gap in (.05,.15,.25):
            p=fixture(gap);old=copy.deepcopy(p);r=run(p,seconds=5,backend="cp_sat")
            self.assertEqual(p,old);self.assertEqual(len(r["designs"]),1)
            d=r["designs"][0];self.assertTrue(verify(p,d)["pass"]);self.assertAlmostEqual(d["certificates"]["access"]["a"]["length_m"],.5+gap)
            self.assertAlmostEqual(r["passages"][0]["depth_m"],gap);self.assertFalse(r["verified_real_vessel"])
            self.assertEqual(len(adapt(p)[0]["rooms"][0]["poses"]),1)
    def test_finite_roadmap_missing_waypoints(self):
        p=fixture();p["access"]["waypoints"]=[]
        r=run(p,backend="cp_sat");self.assertFalse(r["designs"])
        self.assertTrue(r["finite_search"]["complete_finite_quantized_front"])
        # No route in this finite roadmap does not prove physical impossibility.
    def test_wrong_face(self):
        p=fixture();p["fixed_passages"][0]["corridor_face"]=line((.1,1.9),(.9,1.9))
        with self.assertRaises(ValueError):adapt(p)
    def test_obstacle(self):
        p=fixture();p["exclusions"]=[mapping(box(.4,2.01,.6,2.04))]
        with self.assertRaises(ValueError):adapt(p)
    def test_width(self):
        p=fixture();p["access"]["min_door_width_m"]=.9
        with self.assertRaises(ValueError):adapt(p)
    def test_depth(self):
        with self.assertRaises(ValueError):adapt(fixture(.4))
    def test_wrong_shape(self):
        p=fixture();p["fixed_passages"][0]["polygon"]=mapping(box(.1,2,.95,2.05))
        with self.assertRaises(ValueError):adapt(p)
    def test_ownership(self):
        p=fixture();p["rooms"][1]["poses"]=[[0,2.05]]
        with self.assertRaises(ValueError):adapt(p)
    def test_gate(self):
        p=fixture();p["source_kind"]="real_cad_review_candidate"
        with self.assertRaises(ValueError):adapt(p)
    def test_duplicate(self):
        p=fixture();p["fixed_passages"].append(copy.deepcopy(p["fixed_passages"][0]))
        with self.assertRaises(ValueError):adapt(p)
    def test_tampered_certificate(self):
        p=fixture();r=run(p,backend="cp_sat");d=copy.deepcopy(r["designs"][0]);d["certificates"]["access"]["a"]["length_m"]=.5
        self.assertFalse(verify(p,d)["pass"])
if __name__=="__main__":unittest.main()
