# Dataset Research & Data Governance
> Phase 0 · v0.1 · 2026-12-07 · Acquisition and generation plan

[Literature](LITERATURE_REVIEW.md) · [Solutions](EXISTING_SOLUTIONS.md) · [Problem](PROBLEM_FORMULATION.md) · [Gap](RESEARCH_GAP.md)

## 1. Data strategy

Prioritize a reproducible, independently validated synthetic benchmark; use rights-cleared civilian real-world cases for external evaluation. Public availability does not imply permission to train, redistribute or publish. Do not put proprietary yard drawings, personal data, military layouts, licensed CAD files or credentials into this public repository.

Training targets will be candidate placement preferences or quality rankings under explicit requirements, not merely images of successful layouts. Multiple feasible solutions may exist; one reference design is not unique ground truth.

## 2. Candidate sources and verification status

| Source | Potential use | Status / blocker |
|---|---|---|
| [ShipSpace-Dataset](https://doi.org/10.5281/zenodo.23197299) | External graph/voxel benchmark | [2026 preprint](https://arxiv.org/abs/2610.09585) reports 50,000 synthetic arrangements across six vessel families. DOI destination could not be accessed in this review; download, schema, files, counts and license unverified. Restrict any future use to approved civilian subset. |
| [ShipSpace-GA](https://doi.org/10.5281/zenodo.23196765) | Procedural generation reference | Cited in preprint; code and license not verified. |
| [TU Delft arrangement research data record](https://research.tudelft.nl/en/datasets/updated-and-extended-data-underlying-the-paper-wargear-real-time-/) | Literature provenance only | Institutional record exists; no acquisition or use planned for military layouts. |
| [RPLAN / Graph2Plan](https://arxiv.org/abs/2004.13204) | Optional representation pretraining | Building domain; approximately 80k annotated plans reported in paper. Licensing/access not verified; substantial domain mismatch. |
| Rights-cleared civilian general arrangement plans | External expert review | No drawings acquired, no agreement in place. Obtain written permission and usage terms. |
| Project synthetic generator (planned) | Primary controlled experiments | Not implemented; all proposed counts are planning targets. |

If an external dataset is inaccessible, incompatible or not legally usable, proceed with the synthetic benchmark and disclose absence of independent real-world validation. Do not represent a synthetic-only result as industrial readiness.

## 3. Canonical data contract (draft v0.1)

| Entity | Required fields |
|---|---|
| Scenario | scenario_id, family_id, source_id, schema_version, units, coordinate convention, deck polygon, exclusion polygons, circulation polygon, exits, generation seed |
| Space requirement | space_id, category, min_area_m2, allowed dimensions/orientations, clearance, fixed/allowed zone, optional mass_kg |
| Relation | from_id, to_id, relation type, priority, required/forbidden flag |
| Candidate | candidate_id, scenario_id, generator_version, solver, seed, room polygons, door access locations |
| Evaluation | validator_version, feasibility, constraint results with IDs, objective vector, elapsed time, solver status |
| Provenance | origin, license/permission, generator commit, parameter hash, file hash, split assignment |
| Learning example | scenario features, current partial state, candidate action, downstream score/rank, label method, budget, outcome |

Canonical geometry uses SI metres in a local right-handed frame. Set x longitudinal, y transverse; origin recorded per scenario. CP-SAT uses integer grid indices with a recorded resolution. Keep the requirements graph distinct from the realized access graph. Unknown mass or regulatory fields remain unknown rather than fabricated.

Store scenario/candidate JSON and evaluation tables as Parquet or JSONL. Optional graph tensors are derived, versioned artifacts, not the source of truth. Do not commit large binary datasets to Git.

## 4. Synthetic data factory (proposed)

1. Parameterize civilian single-deck polygon templates, room requirements, corridor and exclusion zones.
2. Generate grouped scenario families with different area utilization, geometry, room counts and relation graphs. Use explicit feasibility construction for some instances and intentional difficult/infeasible instances for solver tests.
3. Generate alternatives using B0/B1/B2 from the solutions document. Retain failures, solver timeouts and rejected candidates; a timeout is not proof of infeasibility.
4. Evaluate all candidates with the same independent geometry/access checker and objective definitions.
5. Label partial-placement choices using verified downstream outcomes under fixed search budgets. Save competing acceptable actions; never label a single heuristic output as globally optimal without proof.
6. Review diverse samples visually and with a naval architect; publish a dataset card documenting simplifying assumptions.

Pilot target: 30–50 scenario families, roughly 5–20 alternatives each, subject to runtime and diversity. Scale only after a profiling run; 1,000+ families is a later aspirational target, not an achieved count. Keep training generation cost and label cost in experiment records.

## 5. Split and leakage control

- Group by original deck/template and requirements family; all perturbations, variants and solver outputs from a group remain together.
- Initial split target 70/15/15 by group, with fixed seeds and a frozen manifest; use grouped resampling if pilot is too small.
- Reserve an out-of-distribution set with unseen deck shapes or room counts. Keep real drawings entirely outside training unless a separate permission and protocol explicitly allow them.
- Fit normalization and learned ranking only on train; tune on validation; evaluate test once after method/metric freeze.
- Deduplicate canonical geometry and requirement hashes before splitting; check near-duplicates and family overlap.
- No future information or solved objective values as inference features; candidate actions can use only the currently available scenario and partial layout.

## 6. Quality gates and data card

| Check | Requirement |
|---|---|
| Schema | Required fields, finite values, unique IDs, units and valid references |
| Geometry | Valid nonempty polygons; positive dimensions; independent constraint checks |
| Labels | Recompute on sample; retain provenance and solver status |
| Diversity | Report family, room count, utilization and feasibility distributions |
| Leakage | Zero shared family IDs across split; duplicate audit |
| Legal | Source, license/permission and permitted use recorded before ingestion |
| Reproducibility | Commit, seed, parameters, manifest and SHA-256 recorded |

Report generator bias, class imbalance, failed cases, synthetic-to-real shift, missingness and expected misuse. Publish only rights-cleared artifacts after review.

## 7. Phase 0 decisions

- [ ] Resolve ShipSpace records, download small sample if permitted, inspect schema/license and civilian coverage.
- [ ] Agree on data-sharing protocol with supervisor/industry partner.
- [ ] Freeze synthetic pilot schema and scenario-family definitions.
- [ ] Establish reference validator before large-scale generation.
- [ ] Profile candidate generation and learning-label costs.

**Current status:** zero acquired or generated training samples; no model trained. External dataset claims are author-reported, not independently verified.

## P3 implementation update
See [DATASET_FACTORY.md](../history/DATASET_FACTORY.md) for the executable reduced-grid generator, bounded action teacher and graph representation. The earlier zero-sample status is historical. Actual generated counts and reproducibility hashes are in Dataset pilot CI artifacts; no model has been trained and external data remains unverified.
