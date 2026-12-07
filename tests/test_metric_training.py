import importlib.util
import unittest
from ship_layout.metric_training import pairwise_training

@unittest.skipUnless(importlib.util.find_spec("numpy") is not None,"optional learning dependencies")
class MetricTrainingTests(unittest.TestCase):
    def test_pairwise_found_only_and_group_weights(self):
        import numpy as np
        x=np.array([[0.],[2.],[4.],[9.],[1.],[3.]])
        records=[{"group":"a","cost":0.1},{"group":"a","cost":0.2},{"group":"a","cost":0.3},{"group":"a","cost":None},{"group":"b","cost":0.4},{"group":"b","cost":0.5}]
        d,y,w=pairwise_training(x,records)
        self.assertEqual(len(y),8)
        self.assertAlmostEqual(w[:6].sum(),1.)
        self.assertAlmostEqual(w[6:].sum(),1.)
        self.assertTrue(np.allclose(d[::2],-d[1::2]))
        self.assertTrue(np.all(y[::2]+y[1::2]==1))
        self.assertTrue(np.all(np.abs(d)<=4))
if __name__=="__main__":unittest.main()
