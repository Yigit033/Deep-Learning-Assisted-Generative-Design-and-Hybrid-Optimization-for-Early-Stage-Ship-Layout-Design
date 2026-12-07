# P3.3 — Constraint-aware expert labeling
> v0.7 · civilian single-deck development pilot

P3.2 failed ranking readiness: 321 FOUND, 521 NO_COMPLETION, 819 UNKNOWN_BUDGET; only 22/163 informative train groups and 4/40 validation groups. Thresholds from DATASET_QUALITY.md remain unchanged.

## Implementation

- Dynamic minimum remaining values (MRV), constraint-degree tie break, forward filtering of each remaining room domain after every placement. Empty domains prune soundly. Candidate ordering uses weighted corridor distance to already placed rooms, with stable ties. The independent full-layout evaluator remains mandatory.
- Bounded DFS teacher retains the best observed equal-normalized-weight scalar solution. COMPLETE exhausts the discrete search under the fixed prefix; UNKNOWN_BUDGET is never infeasibility. Propagation compatibility checks and forward cuts are logged separately; numeric attempt caps differ semantically from the old teacher.
- Curriculum v3 retains group/width split isolation with easier, moderate, and crowded profiles (occupancy and obstacle/adjacency rates). Same-family variants stay together. Bent topology is OOD. V1/v2 remain reproducible historical generators.
- Identical state/action pairs sampled from train/validation compare old/new teachers at the same numeric attempt cap (not equal time). Replays and alternate ordering check label stability.
- CP-SAT supports fixed prefix/action and the same normalized scalar objective. A stratified sample is checked independently. CP TIME_LIMIT does not prove infeasibility; certified contradictions fail the experiment. CP results are separate audit evidence, not overwritten labels; wall-time outcomes are excluded from deterministic dataset content hash.

## Reproduce

```bash
python -m pip install -r requirements-optimization.txt
python -m unittest discover -s tests -v
python -m ship_layout.expert_pilot --output data/processed/pilot-v3
```

CI exports the split JSONL, manifest and CP audit. Gate failure is a valid result, not a software failure. No training occurs. Small exact oracle, fixed-prefix CP scalar equality, budget and dead-end semantics, and prior regressions are tested.

## Limits and decisions

The two-objective scalar preference is a provisional equal-weight normalization, not a universal engineering preference. Curriculum changes and propagation change simultaneously; aggregate v2/v3 differences are descriptive, not a controlled causal claim. The paired teacher sample controls states/actions, but not work units or elapsed time. The CP audit is deliberately small; it is not proof of dataset-wide optimality. A fresh blind evaluation, real civilian data and supervisor approval remain outstanding. If ranking gates fail, inspect informative states, censored outcomes and alternate-order sensitivity before training; do not relax thresholds post hoc.
