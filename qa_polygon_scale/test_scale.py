import unittest
from itertools import product
import numpy as np
import torch
from ship_layout.polygon_research.scale_engine import ScaleEncoder,teacher,search
from ship_layout.polygon_research.scale_dataset import compile_family,label_groups,split
from ship_layout.polygon_research.scale_models import ScaleGNN,predict
from ship_layout.polygon_research.advanced_polygon import oracle
from ship_layout.polygon_research.scale_training import admission

class ScaleQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1);cls.c,cls.e,cls.home=compile_family(0,n=4,alternatives=4)
    def test_exact_state(self):
        c,e=self.c,self.e
        for g in product(*c.domains):
            v,q=c.evaluate(g);s=e.follow(g)
            self.assertEqual(s is None,bool(v))
            if s is not None:self.assertEqual(s.lower,q)
    def test_front_parity(self):
        c,e=self.c,self.e;truth,_=oracle(c)
        for m in (None,lambda f:np.arange(len(f))[::-1]):
            r=search(e,m,seconds=10)
            self.assertTrue(r["complete_finite_search"]);self.assertEqual({tuple(q) for q in r["front"]},set(truth))
    def test_teacher(self):
        e=self.e;r=teacher(e,e.root(),node_cap=1,leaf_cap=2)
        self.assertIsNone(r["score"]);self.assertFalse(r["complete"])
        r=teacher(e,e.follow(self.home))
        self.assertTrue(r["complete"]);self.assertAlmostEqual(r["score"],e.scalar(self.c.evaluate(self.home)[1]))
    def test_graph_shape_mask(self):
        e=self.e;s=e.follow(self.home[:1]);m=ScaleGNN().eval()
        a=e.encode(s);b=e.encode(s,pad=32)
        np.testing.assert_allclose(predict(m,[a]),predict(m,[b]),rtol=1e-5,atol=1e-6)
    def test_large_shape_and_seed(self):
        for n in (16,24,32):
            c,e,home=compile_family(100+n,n=n,alternatives=4)
            self.assertEqual(e.encode(e.root())[1].shape,(n,16))
            self.assertTrue(c.certify(home)["independent_audit"]["pass"])
            self.assertIsNotNone(e.follow(home));e.clear();c.p.road.route.cache_clear()
    def test_admission_negative(self):
        rows=[{"method":name,"family":i,"hv":.1,"certified_designs":1} for i in range(4) for name in ("bound","linear","xgb7","gnn7","noedge7")]
        self.assertEqual(admission(rows)[0],"bound")
    def test_split(self):
        self.assertEqual([sum(split(i)==s for i in range(26)) for s in ("train","validation","test")],[16,4,6])
    def test_budget(self):
        r=search(self.e,seconds=1e-12);self.assertFalse(r["complete_finite_search"]);self.assertFalse(r["front"])
if __name__=="__main__":unittest.main()
