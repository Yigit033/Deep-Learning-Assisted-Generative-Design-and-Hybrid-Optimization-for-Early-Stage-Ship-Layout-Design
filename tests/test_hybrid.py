import unittest
from ship_layout.hybrid import solve_hybrid
from ship_layout.search import solve
from ship_layout.validator import objectives
from test_reference import tiny


def reverse(ctx,partial,target,candidates,check):
    return list(range(len(candidates),0,-1)),0.,0.


def broken(ctx,partial,target,candidates,check):
    raise RuntimeError("simulated inference failure")


class HybridTests(unittest.TestCase):
    def test_exact_front_and_counts(self):
        for s in (tiny(),tiny(required=[["a","b"]]),tiny(forbidden=[["a","b"]]),
                  tiny(relations=[]),tiny(blocked=[[1,0],[2,0],[0,2],[1,2],[2,2]])):
            oracle=solve(s,10000)
            self.assertEqual(oracle.status,"COMPLETE")
            for policy in ("random","local","handcrafted","ml","gnn"):
                r=solve_hybrid(s,policy,ranker=reverse if policy in ("ml","gnn") else None,budget=10000)
                self.assertEqual(r.status,"COMPLETE")
                self.assertEqual(r.work["valid_completed"],oracle.valid_completed)
                self.assertEqual({q for q,_ in r.archive},{q for q,_ in oracle.archive})
                for q,layout in r.archive:
                    self.assertEqual(objectives(s,layout),q)

    def test_failure_and_explicit_fallback(self):
        with self.assertRaises(RuntimeError):
            solve_hybrid(tiny(),"ml",ranker=broken)
        r=solve_hybrid(tiny(),"ml",ranker=broken,allow_fallback=True)
        self.assertEqual(r.work["fallback_count"],1)
        self.assertEqual(r.work["fallback_reason"],"RuntimeError")
        self.assertEqual(r.status,"COMPLETE")
        self.assertEqual({q for q,_ in r.archive},{q for q,_ in solve(tiny(),1000).archive})

    def test_nonfinite_or_wrong_size(self):
        for values in ([],[float("nan")]*6):
            with self.assertRaises(ValueError):
                solve_hybrid(tiny(),"gnn",ranker=lambda *args:(values,0.,0.))

    def test_budget_and_deadline(self):
        r=solve_hybrid(tiny(),budget=1)
        self.assertEqual(r.status,"BUDGET_EXHAUSTED")
        self.assertEqual(r.work["attempts"],1)
        self.assertEqual(solve_hybrid(tiny(),seconds=1e-12).status,"TIME_LIMIT")

    def test_seed_repeatability(self):
        a=solve_hybrid(tiny(),"handcrafted",budget=20,seed=12)
        b=solve_hybrid(tiny(),"handcrafted",budget=20,seed=12)
        self.assertEqual((a.archive,a.status,a.work["attempts"]),(b.archive,b.status,b.work["attempts"]))

    def test_model_digest_rejected(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        from ship_layout.rankers import verify,TabularRanker
        from ship_layout.ml_baseline import FROZEN_HASH
        from ship_layout.tabular_features import FEATURE_VERSION
        with TemporaryDirectory() as d:
            p=Path(d); model=p/"model"; report=p/"report"
            model.write_bytes(b"not a model")
            report.write_text(json.dumps({"dataset_hash":FROZEN_HASH,"feature_version":FEATURE_VERSION,
                                          "holdout_files_read":False,"model_sha256":"invalid"}))
            with self.assertRaises(ValueError): verify(model,report,"model_sha256")
            with self.assertRaises(ValueError): TabularRanker(model,report)


if __name__=="__main__":
    unittest.main()
