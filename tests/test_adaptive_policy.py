import unittest,importlib.util
from ship_layout.adaptive_policy import AdaptiveConfig,RankAllowanceExpired
from ship_layout.hybrid import solve_hybrid
from ship_layout.tabular_features import FeatureContext,IncrementalFeatureContext
from ship_layout.engineering_comparison import tiny
HAS=importlib.util.find_spec("shapely") is not None

class AdaptiveTests(unittest.TestCase):
    def test_invalid_config(self):
        for kw in ({"shortlist":1},{"total_fraction":1.},{"call_limit_s":float("nan")}):
            with self.assertRaises(ValueError):AdaptiveConfig(**kw)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_exact_front_and_no_pruning(self):
        c=tiny();s=c.scenario
        ref=solve_hybrid(s,"local",budget=100000,constraints=c)
        def rank(ctx,p,r,candidates,check):
            return [-float(v.x) for v in candidates],0.,0.
        a=solve_hybrid(s,"ml",ranker=rank,seconds=10,budget=100000,optimized=True,constraints=c,adaptive=AdaptiveConfig())
        self.assertEqual(a.status,"COMPLETE")
        self.assertEqual([q for q,_ in a.archive],[q for q,_ in ref.archive])
        self.assertEqual(a.work["valid_completed"],ref.work["valid_completed"])
        self.assertGreater(a.work["adaptive_local_before_first"],0)
        self.assertGreater(a.work["adaptive_rank_success"],0)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_rank_subdeadline_recovers_and_errors_not_hidden(self):
        c=tiny();s=c.scenario
        def rank(*args):raise RankAllowanceExpired
        a=solve_hybrid(s,"ml",ranker=rank,seconds=10,budget=100000,optimized=True,constraints=c,adaptive=AdaptiveConfig())
        b=solve_hybrid(s,"local",budget=100000,constraints=c)
        self.assertEqual(a.work["valid_completed"],b.work["valid_completed"])
        self.assertGreater(a.work["adaptive_rank_expired"],0)
        self.assertEqual(a.work["fallback_count"],0)
        def bad(*args):raise ValueError("bad score")
        with self.assertRaises(ValueError):solve_hybrid(s,"ml",ranker=bad,seconds=10,optimized=True,constraints=c,adaptive=AdaptiveConfig())
    @unittest.skipUnless(HAS,"optional geometry")
    def test_geometry_cache_exact(self):
        c=tiny();s=c.scenario
        ctx=IncrementalFeatureContext(s,c.accepts);ctx.cache_geometry=True
        ref=FeatureContext(s,c.accepts)
        for rid in ctx.domains:
            ctx.bind((),rid,ctx.domains,lambda:None)
            for p,_,_ in ctx.domains[rid]:
                self.assertEqual(ctx.vector((),rid,p),ref.vector((),rid,p))
        self.assertTrue(ctx._remaining_cache)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_setup_evidence_matches_strict_encoder(self):
        from ship_layout.engineering_features import EngineeringEncoder
        c=tiny();s=c.scenario
        ctx=IncrementalFeatureContext(s,c.accepts,setup_check=lambda:None)
        ctx.cache_geometry=True
        e=EngineeringEncoder(c,ctx);ref=EngineeringEncoder(c)
        self.assertEqual(e.domain_fractions,ref.domain_fractions)
        for rid in ctx.domains:
            ctx.bind((),rid,ctx.domains,lambda:None)
            for p,_,_ in ctx.domains[rid]:
                self.assertEqual(e.vector((),rid,p),ref.vector((),rid,p))
                self.assertEqual(e.graph((),rid,p),ref.graph((),rid,p))
        rid=next(iter(ctx.domains));ctx.domains[rid].pop()
        with self.assertRaises(ValueError):EngineeringEncoder(c,ctx)
if __name__=="__main__":unittest.main()

