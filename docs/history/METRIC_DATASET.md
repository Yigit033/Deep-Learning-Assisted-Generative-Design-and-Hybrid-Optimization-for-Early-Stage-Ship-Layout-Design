# P6.4 — Metric engineering dataset pilot
> v0.21 · synthetic research data, not a calibrated real-vessel dataset

P6.3b verified 87 tests (84 executed, 3 graph skips), exact 148-layout feasible control and empty infeasible control, and 36 FOUND action labels. Single larger development case at nominal 2 s: NSGA-II HV 0.851489, handcrafted 0.808564, local 0.789384, frozen ML 0.691516, CP-SAT no returned solution. No scientific ranking claim.

## New generator
24 families, 48 scenarios at default two weight variants, 12 width template groups (8 train, 2 validation, 1 test, 1 OOD). Length 9–14.5 m, variable side depth, tapered envelope and distinct OOD taper, fixed 1 m rectangular corridor, protected zone, variable rooms/shapes, functional zones, explicit path/contact limits and adjacency. All numbers are research assumptions; Gunnerus supplies neither polygon nor program calibration. A constructive witness is independently checked for every scenario but is not an input feature and is not exported as a target. No seed selection based on labels. Same width group stays within one split. Exact reflection/template and coarse near-duplicate audit; only two validation widths and one test width, not statistical generalization.

## Labels and quality
Defaults 6 groups, up to 5 actions/group and 80 attempted branches/action, at most 1440 sampled action labels (actual counts can be lower). Each FOUND completion is independently validated against engineering and grid requirements; existing audit rechecks state hashes, graph/action features, objective, rank, budget and outcome. Exhausted with no solution = UNKNOWN_BUDGET; NO_COMPLETION requires COMPLETE. Replay and alternate-order stability on development only. Separate ranking and classification quality gates reuse prespecified pilot thresholds; false gates are valid scientific outcomes and block corresponding training. Old frozen model not reused for new training. Feature contract metric-filtered-tabular-v1 retains 26 fields with domain ratios relative to engineering-filtered candidates; future graph model should encode explicit zone/access constraints, not assume old graph weights transfer. No claim of real calibration.

## Artifacts
Separate train/validation/test/OOD JSONL case, action-group and baseline files. SHA-256 for each and canonical manifest hash. Manifest contains development outcome statistics, held-out coverage counts only. CI publishes development and held-out files separately. Generation/audit sees all splits, so held-out pilot is not a blind final benchmark; no training or tuning may read test/OOD. Baseline archive includes actual metric coordinates through audit; action label best layouts are retained, not independent physical ships.

```bash
python -m pip install -r requirements-real-data.txt
python -m ship_layout.metric_dataset
python -m unittest discover -s tests -v
```

## Next
Inspect actual gates before P6.5. If ranking quality insufficient, revise teacher budget/sampling on development only and freeze a new manifest. If classification insufficient, do not train a misleading classifier. Real-vessel geometry review and additional independent lineages remain open. Final experiment needs fresh blind cases and stronger grouped coverage. Do not expand CAD automation, UI or stability work before core optimization evidence.
