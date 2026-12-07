import unittest
import importlib.util
from ship_layout.metric_learning_curve import nested,train_pairwise
class LearningCurveTests(unittest.TestCase):
    def test_nested_geometry_groups(self):
        rows=[{"component":str(i//3)} for i in range(36)]
        a=nested(rows,7)
        self.assertEqual(a,nested(rows,7))
        self.assertEqual([len(x) for f,x in a],[3,6,9,12])
        for (_,x),(_,y) in zip(a,a[1:]):self.assertTrue(set(x)<set(y))
        self.assertEqual(set(a[-1][1]),{r["component"] for r in rows})
    @unittest.skipUnless(importlib.util.find_spec("sklearn") is not None,"optional ML")
    def test_pairwise_export(self):
        import numpy as np
        tr=[{"group":"a","cost":.1,"x":[0.,2.]},{"group":"a","cost":.3,"x":[1.,2.]},
            {"group":"b","cost":.2,"x":[2.,2.]},{"group":"b","cost":.4,"x":[3.,2.]}]
        p,state=train_pairwise(tr,tr)
        self.assertTrue(np.allclose(np.array([r["x"] for r in tr])@np.array(state["coef"])+state["bias"],p))
        self.assertLess(p[0],p[1])
if __name__=="__main__":unittest.main()
