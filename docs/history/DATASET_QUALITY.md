# P3.2 — Dataset quality and scaling
> v0.6 · Development pilot, not final thesis benchmark

## Motivation

P3.1 produced 852 decisions, of which 848 reached a valid completion, two were exhaustively dead-ended and two had unknown outcomes. This is too imbalanced for reliable binary classification. Ranking among observed valid completions is a separate task; test whether there is sufficient non-tied signal and whether teacher rankings are stable.

## Changes

- 48 synthetic base geometry families, 96 scenarios at two variants: 36 straight (three profiles per width) and 12 bent (OOD only). All straight instances sharing longitudinal grid width are assigned to one split. Geometric witnesses are validated but not exported as features.
- Crowded 80–100% slot occupancy, variable room shapes, randomized exclusion cells and witness-compatible required/forbidden adjacency constraints. The model remains a simplified civilian grid; obstacle patterns are synthetic, not ship-specific engineering prescriptions.
- Stratified requested early/middle/late partial states, recorded actual depth and reproducible rollout-order seed. The sampler does not choose states using their outcomes.
- Recompute serialized graph and action features from the scenario and partial state; validate positive labels; replay a deterministic sample of train/validation action labels exactly.
- Audit exact reflection-equivalent geometry and width-template group collisions. Report normalized 16×16 coarse geometry similarity across splits; flag ID pairs at ≥0.98. This is a heuristic, not comprehensive semantic/near-duplicate detection.
- Compare sampled original strict ranking pairs with alternate downstream candidate ordering. Count alternate ties against agreement and report comparisons lost when a completion is not found.

## Provisional gates (frozen before pilot)

| Ranking gate | Threshold |
|---|---|
| Informative groups (≥2 distinct FOUND costs) | Train ≥100, validation ≥20 |
| Informative fraction | ≥60% in both |
| UNKNOWN_BUDGET fraction | ≤30% in both |
| ID near-neighbor flags | zero at heuristic threshold 0.98 |
| Alternate-order comparable pairs | ≥30 |
| Agreement with original strict ordering | ≥65% |

Separate classification gate: train ≥30 exhaustive NO_COMPLETION, validation ≥10, negative fraction ≥5% in both among known outcomes. Unknown-budget outcomes are never treated as infeasible. Classification readiness does not control the ranking gate; binary training is deferred if its own gate fails. These are pilot engineering thresholds, not sample-size calculations or a proof of generalization.

Quality gate false is a legitimate experimental result. CI verifies execution and integrity, not that scientific readiness must pass. Test/OOD labels are generated and integrity-audited but excluded from readiness calculations. All existing pilot splits are development artifacts; a fresh, blinded final benchmark is still required.

## Reproduction

```bash
python -m unittest discover -s tests -v
python -m ship_layout.dataset_quality --variants 2 --groups 4 --actions 6 --budget 300 --baseline-nodes 2000 --output data/processed/pilot-v2
```

The manifest contains the quality report and split file hashes; quality.json is a readable copy. CI publishes files as artifacts. See actual run logs for measured counts. Generator v1 remains available; v2 uses the existing v0.5 record schema with additive metadata.

## Boundaries

Labels are observed under a finite deterministic teacher budget, not global optimality. Same teacher replay is implementation verification, alternate ordering is a limited noise audit. Class balance, ranking stability, near-duplicate review, real-data rights and supervisor approval may block P4. No model has been trained.
