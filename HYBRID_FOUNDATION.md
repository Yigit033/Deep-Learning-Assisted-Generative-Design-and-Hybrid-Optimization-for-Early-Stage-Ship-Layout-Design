# P5.1 — Hybrid optimization foundation
> v0.10 · Development integration, not final scientific benchmark

## Verified P4.2 outcome
[GNN CI 47768671878](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47768671878): 36 tests, nine runs passed. Family-macro pairwise accuracy: Ridge 72.08%; graph mean 69.36% (SD 10.51 percentage points), no-edge 67.32%, tabular neural 65.77%. Graph is not established as superior. Seed-7 graph checkpoint is frozen by predeclared rule (57.30%); do not cherry-pick seed 19.

## Shared controller
Five ordering policies: seeded random, inexpensive local distance heuristic, existing handcrafted 26-feature heuristic, ridge/logistic combined score, and GNN combined score. All use identical candidate domains, dynamic MRV/constraint-degree variable selection, forward checking, independent validator and exact Pareto archive. Lower predicted score first; models never reject or prune a candidate. Propagation is the only constraint-based pruning. Search completion certifies only the discrete model. Budget/time exhaustion never certifies infeasibility.

Model adapters verify the frozen dataset and file digest against the original reports. The ML joblib file is trusted only as a self-produced CI artifact; digest alone is not authenticity. GNN weights_only load uses strict model contract. Default inference errors fail closed; explicit fallback switches permanently to local ordering and logs the failure. Scientific comparisons must not silently count fallback runs as learned-model successes.

Budget counts branch attempts; timing is cooperative, including setup, ranking, validation and search. Separate model load, feature extraction, inference, total ranking, forward checks and first validated solution timing. Candidate feature calculation and native operations can overrun a deadline; setup is not interruptible mid-context. On failed ranker calls total ranking time is measured even if stage timings are unavailable. All candidates scored at each state; overhead can dominate. No optimizations claimed yet. Tie ordering uses a seeded RNG; deterministic under attempt-only budget, not guaranteed with time limits.

## Verification
Tiny exact feasible/infeasible controls with all five policies against independent exhaustive reference. One small development validation case with mixed branch/time caps; 15 integration runs. Tests check exact objective fronts and completion counts, invalid scores, fallback, deadlines, deterministic ordering and hash rejection. Actual trained model artifacts are consumed in CI. No test/OOD files opened. This is an integration smoke, not a fair performance ranking.

## Reproduction
Install CPU graph stack per GNN_PILOT.md; download frozen artifacts from CI runs 47766470742 (dataset), 47767872783 (ML), 47768671878 (GNN) to the paths in the workflow. Run:
```bash
python -m unittest discover -s tests -v
python -m ship_layout.hybrid_pilot
```
Artifacts contain full validated layouts, timing and work metrics.

## Next
P5.2: matched wall-clock experiments on development scenarios; equal branch-cap comparison separate, report overhead and failure modes; include strong classical CP-SAT and NSGA-II comparators. P5.3: optimize feature reuse and batched scoring if overhead dominates, improve model only when justified. Final blind evaluation and realistic civilian engineering data are separate gates.
