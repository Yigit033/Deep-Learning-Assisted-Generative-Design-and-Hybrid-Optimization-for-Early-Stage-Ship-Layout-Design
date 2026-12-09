# Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design

Civilian early-stage internal arrangement research. Current scope is a reduced single-deck benchmark, not a complete naval-architecture or certification tool.

## Current milestone — v0.29

Reference exhaustive/budgeted search, independent constraint validator, CP-SAT discrete Pareto search, and NSGA-II greedy-decoder comparator. Paired time-budgeted pilot framework with fixed-reference hypervolume and auditable artifacts. Synthetic dataset factory with grouped splits, action labels and graph features. Crowded v2 scenario generator, ranking/classification readiness gates and label replay audit. Constraint-aware expert teacher and CP-SAT label audit. Development ML baselines (ridge, histogram boosting, XGBoost and logistic classification); inspect CI for results.

## Current execution priority — real-data product definition (2026-12-09)

See [Engineering Requirements & Product Definition](ENGINEERING_REQUIREMENTS.md) for the proposed Stage 1 baseline, implementation gaps, real-only policy and pilot acceptance plan. Historical milestones and synthetic research commands below are retained for reproducibility only; do not execute synthetic dataset generation for the current program. Real admission and field validation remain open.

## Research documents

- [Literature review](LITERATURE_REVIEW.md) · [Evidence](RESEARCH_EVIDENCE.md)
- [Existing solutions](EXISTING_SOLUTIONS.md) · [Dataset research](DATASET_RESEARCH.md)
- [Problem formulation](PROBLEM_FORMULATION.md) · [Research gap](RESEARCH_GAP.md)
- [Executable prototype](PROTOTYPE_SPEC.md) · [Reference results](BASELINE_RESULTS.md)
- [Advanced optimization](ADVANCED_OPTIMIZATION.md) · [Scientific benchmark](SCIENTIFIC_BENCHMARK.md) · [Dataset factory](DATASET_FACTORY.md) · [Dataset quality](DATASET_QUALITY.md) · [Expert labeling](EXPERT_LABELING.md) · [ML baseline](ML_BASELINE.md) · [Data realism](DATA_REALISM.md) · [GNN pilot](GNN_PILOT.md) · [Project status](PROJECT_STATUS.md) · [Hybrid foundation](HYBRID_FOUNDATION.md) · [Hybrid benchmark](HYBRID_BENCHMARK.md) · [Search optimization](SEARCH_OPTIMIZATION.md) · [Real data acquisition](REAL_DATA_ACQUISITION.md) · [Metric geometry](METRIC_GEOMETRY.md) · [CAD semantic review](CAD_SEMANTIC_REVIEW.md) · [CAD topology](CAD_TOPOLOGY.md) · [Selected deck review](DECK_REVIEW.md) · [Design demonstrator](DESIGN_DEMONSTRATOR.md) · [Engineering constraints](ENGINEERING_CONSTRAINTS.md) · [Metric dataset](METRIC_DATASET.md) · [Metric quality and diversity](METRIC_DATASET_QUALITY.md) · [Engineering features](ENGINEERING_FEATURES.md) · [External data plan](EXTERNAL_DATA_PLAN.md)

## Quick start

Python 3.10 or 3.12, from repository root:

```bash
python -m unittest discover -s tests -v
python -m ship_layout examples/civilian_deck.json --budget 25000 --output result.json
```

Optional advanced solvers (install in a virtual environment):
```bash
python -m pip install -r requirements-optimization.txt
python -m unittest discover -s tests -v
python -m ship_layout.benchmark examples/civilian_deck.json --output comparison.json
```

On Windows use `py` if needed. Advanced tests skip without optional dependencies; separate CI installs them. Comparison output records method-specific budgets, status, independently validated archives and software versions. It is a smoke comparison, not a fair ranking.

Run the paired pilot (optional solvers installed):
```bash
python -m ship_layout.scientific --seconds 0.5 --seeds 1 2 --output results/pilot
```
Results are pilot-only, with cooperative deadlines and actual overruns logged.

Generate the synthetic learning pilot (no optional dependencies required):
```bash
python -m ship_layout.dataset --families 24 --variants 2 --output data/processed/pilot-v1
```
Inspect manifest and split JSONL; dataset files remain outside source control.

Generate the crowded data quality pilot:
```bash
python -m ship_layout.dataset_quality --output data/processed/pilot-v2
```
Inspect quality.json; a false readiness gate is not an implementation failure.

Run the expert curriculum (optional solvers installed):
```bash
python -m ship_layout.expert_pilot --output data/processed/pilot-v3
```
Inspect manifest quality gates and separate CP audit.

For P4.1, download the frozen expert-labeling pilot artifact and follow [ML_BASELINE.md](ML_BASELINE.md).

P4.2 graph pilot: see [GNN_PILOT.md](GNN_PILOT.md) for CPU dependencies, frozen artifacts and reproduction.

P5.1: see [HYBRID_FOUNDATION.md](HYBRID_FOUNDATION.md) for frozen model artifacts and hybrid pilot.

P5.2: see [HYBRID_BENCHMARK.md](HYBRID_BENCHMARK.md); run `python -m ship_layout.hybrid_benchmark` with frozen model artifacts.

P5.3: opt-in incremental features and shared graph state; run `python -m ship_layout.search_optimization` with frozen artifacts.

## Roadmap

- P0: focused literature and problem definition drafted; full systematic review and supervisor approval outstanding.
- P1/P2.1: finite-grid model, validator and reference search.
- P2.2: CP-SAT and NSGA-II integration; both Python 3.10/3.12 CI jobs passed.
- P2.3: paired pilot framework; 30 pilot runs and 20 tests passed; Python 3.12 advanced CI also passed.
- P3.1: grouped synthetic dataset and action-level graph features; CI passed.
- P3.2: crowded generator and quality audit; ranking gate failed, classification pilot gate passed.
- P3.3: expert pilot passed both development quality gates; 2,589 labeled actions.
- P4.1: tabular baseline passed; ridge/logistic selected on development validation.
- P4.2: graph pilot passed; GNN mean ranking 69.36%, Ridge 72.08% (development validation).
- P5.1: integration verified, 42 tests and 15 runs passed.
- P5.2: matched wall/branch development benchmark; inspect Hybrid performance benchmark CI.
- P5.3: 50 tests and 144 runs passed; fixed-branch median speed ratios 1.90 heuristic, 1.69 ML, 1.54 GNN. Optimized path remains explicit for reproducibility.
- P6.1: actual pinned DXF acquired and parsed, all CI passed.
- P6.2: metric geometry foundation, explicit CAD extraction and real survey; human calibration and semantic review outstanding.
- P6.2.1: semantic survey verified; no accepted physical scale or room polygon.
- P6.2.2: real topology CI passed; 14,451 linework primitives and 7,420 unreviewed faces.
- P6.2.3: selected Gunnerus 1-Deck, documented mm units, local review and trace audit; inspect CI.
- P6.3a: conservative synthetic metric bridge and solver-generated design previews; real geometry remains blocked on qualified review.
- P6.3: engineering hard-domain filters and independent metric audit; inspect Engineering constraint pilot CI.
- P6.3b: common engineering constraints for CP-SAT, NSGA-II and expert action labels; exact controls and development integration pilot in CI.
- P6.3b: verified 148-layout exact control, infeasible control and five-method pilot.
- P6.4: grouped metric synthetic generator, independent labels and readiness gates; inspect Metric engineering dataset pilot CI.
- P6.4.2: v1 verified; ranking blocked by four near-geometry cross-split pairs.
- P6.4.3: diversified v2 and pre-label component splitting, budget/CP challenges; inspect readiness report before training.

No AI performance, engineering compliance or industrial readiness claim. Do not commit proprietary drawings, credentials or unlicensed data. Repository currently public.

- P6.4.4: versioned 44-field metric encoder and 28-node/4-edge graph features; development-only audit, no training.

- [P6.5a metric development training](METRIC_TRAINING.md): fixed protocol, frozen synthetic data, no holdout reads; check CI.

- [P6.5b matched-budget metric benchmark](METRIC_BENCHMARK.md): new rankers, timed Pareto archive, 220 paired runs planned, see CI for actual outcomes.

- [P6.5c grouped neural ranking](METRIC_RANK_LEARNING.md): fixed ranking objective/architecture ablations and 230 online paired runs planned; v0.25 baseline verified.

- [P6.5d real-area challenge and controlled scaling](REAL_CALIBRATION_SCALING.md): Gunnerus reported-area synthetic surrogates and fresh v3 dataset; no real geometry or training admission, CI pending.

- [P6.5d.3 gated learning curve](LEARNING_CURVE.md): nested geometry-component data scaling, 48 training runs planned; real-area short-budget failures documented.

- [P6.6 adaptive engine](ADAPTIVE_ENGINE.md): first-feasible local ordering, bounded AI shortlist, exact geometry cache and 408 matched stress runs planned.

- [V3.1 sampling repair](V31_SAMPLING_REPAIR.md): gated retraining, original V3 retained.
- [Real geometry validation](REAL_GEOMETRY_VALIDATION.md): source-grounded evidence and explicit independent validation blockers.

- [End-to-end concept design engine](CONCEPT_PRODUCT.md): versioned project input, multi-start learned/classic portfolio, audited metric DXF/SVG export. v0.31 implementation, CI pending.

- [Expanded geometry and circulation](EXPANDED_GEOMETRY.md): v0.32 opt-in network project, expanded limits and exact bitboard search; frozen models excluded until validated.

- [Network-aware AI](NETWORK_AI.md): mixed room/segment graph, new development training and opt-in network model integration, CI pending. DXF verified; native DWG future adapter.

- [Advanced engineering optimization](ADVANCED_OPTIMIZATION.md): opt-in incumbent-based Pareto repair, AI/classical ablation and audited CAD comparison, v0.34.

- [Engineering design intelligence](DESIGN_INTELLIGENCE.md): physical assessment, user preferences, diverse shortlist and offline CAD comparison report (v0.35, CI pending).

- [Frozen scientific evaluation](FINAL_SCIENTIFIC_VALIDATION.md): P1 heldout inference and dense network matched evaluation, real validation explicitly blocked (v0.36).

- [Studio application architecture](STUDIO_ARCHITECTURE.md): local API and functional browser integration preview, v0.37; run `python -m ship_layout.studio_service`. Full GUI not yet implemented.

- [Interactive geometry editor](STUDIO_GEOMETRY.md): React/TypeScript/Tailwind local-first workspace, SVG metric editing, validation and actual CAD jobs (v0.38, browser CI pending).

- [Compartment and relationship designer](STUDIO_PROGRAM.md): editable room requirements and symmetric matrix in the shared metric project (v0.39). Windows localhost instructions included.

- [Generation workspace and computed 2D/3D viewer](STUDIO_RESULTS.md): v0.40, real job snapshot, selectable exported alternatives, Three.js illustrative extrusion (CI pending).

- [Engineering intelligence explorer](STUDIO_INTELLIGENCE.md): v0.41, Pareto plot, same-scale comparison, preference re-ranking and evidence tables.

- [CAD integration](STUDIO_CAD.md): v0.42 DXF import and optional local ODA DWG conversion with concept-entity roundtrip gate.

- [Product QA and Windows launcher](STUDIO_PRODUCT_QA.md): v0.43 release candidate; portable packaging and verified optional model installer, test gates pending.
