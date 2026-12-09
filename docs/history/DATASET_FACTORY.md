# P3 — Synthetic Dataset Factory
> v0.5 · Civilian single-deck research pilot

## Design

The generator constructs feasible room witnesses on connected straight/bent corridors, then derives compatible adjacency restrictions and functional preferences. Witnesses are checked independently and not exported. Geometry and requirement variants are grouped. Straight geometry families are split by seed into train/validation/test; bent corridor families are held out as OOD (out-of-distribution). Exact geometry hashes and content hashes ignoring scenario identifiers are audited. Near-duplicate similarity across groups is not yet measured; OOD is a single controlled topology shift. Constructive feasibility and synthetic-only data limit conclusions.

For each scenario the reference optimizer generates a bounded archive. The learning-data factory separately samples partial placements and locally legal candidate actions. Each competing action receives the same deterministic downstream ordering and attempt budget, with complete layouts checked using the independent evaluator. Labels contain observed best objective vector, exact normalized scalar preference numerator, completion count and search status. A feasible completion is evidence only for the modeled constraints; a budget failure is UNKNOWN_BUDGET, never proof of infeasibility. NO_COMPLETION means exhaustive failure within the fixed prefix and discrete model. Quality ranking is among FOUND actions only; unknown labels have no rank. This is a bounded reference teacher, not a globally optimal expert.

## Graph contract

Room nodes carry normalized minimum area, shape extents, partial placement/access, placement flag and current target flag. Edges carry normalized functional weights and required/forbidden flags. Bidirectional edge lists, allowed shapes, geometry cells (corridor/blocked/exits/occupied) and candidate coordinates are available for future GNN batching. The solved layout, objective, outcome and rank are exclusively label fields. IDs are metadata, not predictive features. The state generator does not use the exported baseline solution. Static input-derived normalization is allowed; train-fitted normalization must later exclude validation/test/OOD.

## Execution

```bash
python -m unittest discover -s tests -v
python -m ship_layout.dataset --families 24 --variants 2 --groups 3 --actions 6 --budget 300 --baseline-nodes 2000 --output data/processed/pilot-v1
```

No third-party dependencies for generation. Outputs per split: cases, action groups and baseline archives in JSONL, plus manifest containing parameters, label coverage, source commit, file SHA-256 and deterministic content SHA-256. Files are ignored by Git and uploaded as CI artifacts. Repeat generation is checked byte-for-byte by content hash. Counts are measured, not assumed; some states have fewer actions or groups. The pilot contains 24 families × 2 variants; exact label counts are in generated manifest.

## Acceptance and next steps

Verify family/geometry isolation, deterministic generation, label recomputation and file hashes. Audit outcome distribution, usable ranking pairs, coverage and near duplicates before training. This phase does not establish a sufficiently large or representative dataset. Negative examples are failed completion searches among locally legal actions, not arbitrary corrupted layouts. Full mathematical geometry and real reference arrangements remain future work. External data licenses and supervisor scope approval remain outstanding.

P4: first build a tabular/ranking comparator and graph batching contract, then train on train only, tune on validation, and leave test/OOD frozen until experiment protocol is agreed.
