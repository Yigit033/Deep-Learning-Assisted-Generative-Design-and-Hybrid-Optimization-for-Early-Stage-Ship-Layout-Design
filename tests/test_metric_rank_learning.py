import importlib.util
import unittest
from ship_layout.metric_rank_learning import ordered_pairs,group_loss

TORCH=all(importlib.util.find_spec(k) is not None for k in ("torch","torch_geometric"))
HAS=TORCH and importlib.util.find_spec("shapely") is not None

class GroupedRankTests(unittest.TestCase):
    def test_only_known_strict_within_state_pairs(self):
        rs=[{"scenario":s,"group":"a","cost":c,"outcome":o} for s,c,o in
            [("x",.1,"FOUND"),("x",.3,"FOUND"),("x",.1,"FOUND"),
             ("x",None,"NO_COMPLETION"),("x",None,"UNKNOWN_BUDGET"),("y",.2,"FOUND")]]
        c,f=ordered_pairs(rs)
        self.assertEqual(c,[[(0,1),(2,1)]])
        self.assertEqual(f,[[(0,3),(1,3),(2,3)]])
    @unittest.skipUnless(TORCH,"optional GNN stack")
    def test_loss_direction_and_gradient(self):
        import torch
        good=torch.tensor([.1,.9,.8],requires_grad=True)
        bad=torch.tensor([.9,.1,.8])
        self.assertLess(group_loss(good,[[(0,1)]]).item(),group_loss(bad,[[(0,1)]]).item())
        group_loss(good,[[(0,1)]]).backward()
        self.assertGreater(good.grad[0],0);self.assertLess(good.grad[1],0)
        self.assertEqual(good.grad[2],0)
if __name__=="__main__":unittest.main()
