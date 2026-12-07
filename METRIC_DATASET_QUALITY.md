# P6.4.2–P6.4.3 — Metric dataset quality and diverse curriculum
> v0.22 · synthetic engineering pilot, not real-vessel calibration

## Measured v1
[CI 47807267930](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47807267930), frozen hash 14bc4efc5bfef693e460ab0e7669bae7c564d6b9b29ca6a55e0bb3fa5853e823. 48 scenarios, 258 decision groups, 1140 actions, 48 verified constructive witnesses. Train 707 actions: 607 FOUND, 96 NO_COMPLETION, 4 UNKNOWN_BUDGET; validation 213: 195 FOUND, 18 NO_COMPLETION, zero unknown. Informative groups 141/162 and 43/48. Replay 54 actions, 85/87 comparable strict pairs agreed (97.7%). Ranking gate failed only near-geometry criterion: four cross-split pairs at >=0.98. Classification gate passed its original label-count checks but geometry proximity limits generalization. Do not train v1 as if leakage risk were solved.

## v2 protocol
36 geometry roots × two weight variants = 72 default scenarios, up to 2160 sampled actions. Independent template count means geometry components, not scenarios. Four declared difficulty profiles, three functional room programs; asymmetric taper, 10–17 m envelope length, independent side depths 2.5–4.5 m, 1/1.5/2 m straight corridor, variable fixed exclusions, one/two access endpoints, permitted shape rotations, varying zoning/adjacency/path limits. Four intended OOD taper roots. All are research assumptions; not vessel measurements or regulations. Witness independently verified but not exported or used as a feature. Keep legacy v1 generator intact.

Before labeling, build connected components from reflected-exact or >=0.98 near-geometry pairs under the existing 16x16 raster/dimension metric. Assign whole components using deterministic geometry/profile-only allocation; components containing an OOD root go to OOD. Actual split sizes may differ from targets. All variants follow their root. No cross-split near pairs, including OOD; similarity is a heuristic, not proof of semantic independence. Require 12/4/3/3 components in train/validation/test/OOD; train all four profiles, validation >=3; at least two programs in each development split. Preserve original label quality thresholds. Classification also requires geometry/coverage checks.

## Label challenge
Same 80-branch teacher budget, same deterministic stratified sampling, original replay/alternate-order audit; sample four groups each train/validation with doubled budget and same traversal. Certified COMPLETE outputs must remain unchanged; found cost cannot worsen; at least 20 comparable strict pairs and >=65% agreement gate ranking. Report improvements and unresolved outcomes, do not overwrite labels. CP-SAT fixed-prefix scalar challenge on up to 12 stratified development actions, two seconds per action, no contradictions allowed. At least two confirmed positives for ranking; also two independently certified negatives for classification. CP timeouts are inconclusive. CP report separate from deterministic manifest and bound to its hash; training must enforce both gates, not merely CI success. No holdout outcome tuning. All labels are bounded search observations, not necessarily global optima.

## Reproduce
```bash
python -m pip install -r requirements-real-data.txt -r requirements-optimization.txt
python -m ship_layout.metric_dataset_v2
```
Development and held-out artifacts separated; public synthetic pilot is not blind final evidence. Inspect actual counts, diversity, gate failures and CP sample before P6.5. No training, no real-geometry admission. Straight corridors, rectangular spaces and synthetic programs still limit realism. Do not scale to tens of thousands of labels until evidence justifies it.
