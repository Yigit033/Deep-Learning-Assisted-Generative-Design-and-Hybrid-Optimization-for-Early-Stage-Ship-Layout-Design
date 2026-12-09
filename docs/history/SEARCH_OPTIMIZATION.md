# P5.3 — Search implementation optimization
> v0.12 · Behavior-preserving development ablation

## Motivation and scope

P5.1's validated integration run showed 0.010 s local, 0.050 s ML and 0.089 s GNN for a single 300-attempt development case. Source inspection identified repeated full-domain compatibility scans and repeated graph construction for candidates in the same state. P5.2's wider comparison is separate evidence; do not assume a learned policy wins or tune on test/OOD. This change targets implementation overhead only, not model accuracy.

## Changes

- Incremental feature context reuses the exact forward-filtered domains of the current DFS state. For each candidate, remaining-room domain ratios only test compatibility with that candidate; denominators remain the original full domain sizes. No approximate features, global cache, or learned pruning. Explicit state binding prevents reuse across backtracking states.
- GNN reuses the partial state's graph representation across all candidates and directly batches 64 graphs, retaining the original model weights, features and batch size.
- Original path is preserved as default; opt in via solve_hybrid(..., optimized=True). Frozen model artifacts and training are unchanged. Adaptive model selection and retraining are deferred until performance evidence supports them.
- Deadline checks during incremental domain counting; deadlines remain cooperative, not strict. Independent full layout validator and archive remain unchanged.

## Verification protocol

Compare exact features on small and generated scenarios, graph tensor parity, fixed-branch search archive and counts, unbound-state rejection. Run 144 paired implementation experiments (six validation families × two seeds × three expensive policies × two budget types × two versions). Branch budget 100, wall budget 0.2 s; randomized block/variant order; warmed resident models, same machine and frozen inputs. Require identical status, final representative archive digest, raw objective vectors, completed count and attempt count for fixed-branch pairs. This is an endpoint parity check, not an exhaustive trace proof. Compare runtime and feature ratios at fixed branches; wall mode reports paired HV and feasible return. Timing differences are noisy and two width groups do not establish statistical superiority. No fallback or model retraining. Test/OOD unopened. Keep original default until verified and reviewed.

## Reproduce

Install CPU stack per GNN_PILOT.md, download original dataset and model artifacts per workflow. Run:
```bash
python -m unittest discover -s tests -v
python -m ship_layout.search_optimization
```
CI publishes JSON with per-run data and summary. Realistic civilian data and independent scientific validation remain open.
