import itertools
import json
import unittest
from pathlib import Path
from ship_layout.model import parse_scenario, Placement
from ship_layout.validator import violations, objectives
from ship_layout.search import solve, dominates


def tiny(**overrides):
    d={"id":"tiny","width":3,"height":3,"delta_m":0.5,
       "corridor":[[0,1],[1,1],[2,1]],"blocked":[],"exits":[[0,1]],
       "rooms":[{"id":"a","min_area_cells":1,"shapes":[[1,1]]},
                {"id":"b","min_area_cells":1,"shapes":[[1,1]]}],
       "relations":[["a","b",2]],"required":[],"forbidden":[]}
    d.update(overrides)
    return parse_scenario(d)


def p(r,x,y):
    return Placement(r,x,y,1,1,(x,1))


class ReferenceTests(unittest.TestCase):
    def test_schema(self):
        with self.assertRaises(ValueError): tiny(width=3.0)
        with self.assertRaises(ValueError): tiny(unsupported=True)
        with self.assertRaises(ValueError): tiny(corridor=[[0,1],[2,1]])
        with self.assertRaises(ValueError): tiny(blocked=[[0,1]])
        with self.assertRaises(ValueError): tiny(required=[["a","b"]],forbidden=[["b","a"]])

    def test_validation(self):
        s=tiny()
        self.assertEqual(violations(s,(p("a",0,0),p("b",1,0))),())
        self.assertTrue(violations(s,(p("a",0,0),p("b",0,0))))
        self.assertTrue(violations(s,(p("a",0,0),p("b",1,1))))
        self.assertTrue(violations(s,(p("a",0,0),)))
        self.assertTrue(violations(s,(p("a",0,0),p("b",3,0))))
        self.assertTrue(violations(tiny(blocked=[[0,0]]),(p("a",0,0),p("b",1,0))))
        self.assertTrue(violations(s,(Placement("a",0,0,1,1,(2,1)),p("b",1,0))))

    def test_adjacency(self):
        same_side=(p("a",0,0),p("b",1,0))
        other_side=(p("a",0,0),p("b",0,2))
        self.assertFalse(violations(tiny(required=[["a","b"]]),same_side))
        self.assertTrue(violations(tiny(required=[["a","b"]]),other_side))
        self.assertTrue(violations(tiny(forbidden=[["a","b"]]),same_side))

    def test_objectives(self):
        self.assertEqual(objectives(tiny(),(p("a",0,0),p("b",1,0))),(2,0))
        self.assertEqual(objectives(tiny(),(p("a",0,0),p("b",0,2))),(0,1))
        self.assertTrue(dominates((0,1),(1,1)))
        self.assertFalse(dominates((0,1),(1,0)))

    def test_exhaustive_oracle(self):
        s=tiny()
        cells=list(itertools.product(range(3),(0,2)))
        scores=set()
        count=0
        for a,b in itertools.product(cells,repeat=2):
            layout=(p("a",*a),p("b",*b))
            if not violations(s,layout):
                count+=1
                scores.add(objectives(s,layout))
        frontier={q for q in scores if not any(dominates(o,q) for o in scores)}
        r=solve(s,1000)
        self.assertEqual(r.status,"COMPLETE")
        self.assertEqual(r.valid_completed,count)
        self.assertEqual(count,30)
        self.assertEqual({q for q,_ in r.archive},frontier)
        self.assertEqual(frontier,{(0,1),(2,0)})

    def test_budget_and_infeasible(self):
        self.assertEqual(solve(tiny(),1).status,"BUDGET_EXHAUSTED")
        s=tiny(blocked=[[0,0],[1,0],[2,0],[0,2],[1,2],[2,2]])
        r=solve(s,100)
        self.assertEqual(r.status,"COMPLETE")
        self.assertFalse(r.archive)

    def test_seed(self):
        a=solve(tiny(),20,seed=5)
        b=solve(tiny(),20,seed=5)
        self.assertEqual((a.status,a.attempts,a.archive),(b.status,b.attempts,b.archive))

    def test_civilian_smoke(self):
        source=Path(__file__).resolve().parents[1]/"examples"/"civilian_deck.json"
        s=parse_scenario(json.loads(source.read_text(encoding="utf-8")))
        r=solve(s,25000)
        self.assertGreater(r.valid_completed,0)
        self.assertTrue(r.archive)
        self.assertEqual(r.invalid_completed,0)
        for score,layout in r.archive:
            self.assertFalse(violations(s,layout))
            self.assertEqual(objectives(s,layout),score)


if __name__=="__main__":
    unittest.main()
