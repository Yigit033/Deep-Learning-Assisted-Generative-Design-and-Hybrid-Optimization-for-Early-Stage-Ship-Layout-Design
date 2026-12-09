# Existing Solutions & Technology Assessment
> Phase 0 · v0.1 · 2026-12-07 · Desk research; no software benchmark yet

[Literature](LITERATURE_REVIEW.md) · [Data](DATASET_RESEARCH.md) · [Problem](PROBLEM_FORMULATION.md) · [Gap](RESEARCH_GAP.md)

## 1. Build versus reuse

Use existing geometry, constraint-solving, graph-learning and optimization libraries. The scientific work is the representation, learning-assisted search, independently verified feasibility and controlled comparison—not building a CAD kernel or a solver from scratch.

## 2. Existing domain solutions

| Solution | Publicly documented capability | Implication / unknown |
|---|---|---|
| [Siemens FORAN / Ship General Arrangement](https://www.siemens.com/et-ee/products/designcenter/cad-software/workflows/marine-design/) | Model-based GA workflow for concept design | Commercial CAD benchmark; API, license, autonomous search and learning capabilities not established |
| [CADMATIC intelligent GA](https://cadmatic.com/en/whitepaper/standalone-intelligent-general-arrangement-tool-for-holistic-basic-design/) | Adaptive general arrangement integrated with other design tasks | Strong product precedent; no hands-on evaluation |
| [WARGEAR](https://www.sciencedirect.com/science/article/pii/S0029801822002608) | Automated ship arrangement research tool | Historical related method; no claim of public source access or direct compatibility |
| [Service-vessel packing research](https://research.tudelft.nl/en/publications/a-packing-approach-for-the-early-stage-design-of-service-vessels/) | Exploration of early 3D design configurations | Useful algorithmic precedent |
| [ShipSpace-GA](https://doi.org/10.5281/zenodo.23196765) | Procedural generator reported by 2026 preprint | Acquisition, code and license unverified |
| [Graph2Plan](https://arxiv.org/abs/2004.13204) / [House-GAN](https://ennauata.github.io/housegan/page.html) | Learning-based building floorplan generation | Transferable concepts only; not direct engineering substitutes |

Vendor descriptions are not independent evidence of performance. No claim is made that commercial products lack AI or optimization; this would require inspection and vendor confirmation.

## 3. Technology selection

| Component | Proposed technology | Priority / reason |
|---|---|---|
| Language and environment | Python, virtual environment, pinned lockfile | P0; ecosystem and reproducibility |
| Input/output contracts | Pydantic, JSON Schema | P0; explicit units and immutable scenario IDs |
| Geometry | [Shapely](https://github.com/shapely/shapely), NumPy | P0; planar predicates and independent validation |
| Discrete solving | [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver) | P0; integer placement and hard constraints |
| Connectivity | [NetworkX](https://github.com/networkx/networkx) | P0; actual circulation graphs and shortest paths |
| Visualization | Matplotlib | P0; inspect 2D plans without frontend overhead |
| Multi-objective search | [pymoo NSGA-II](https://pymoo.org/algorithms/moo/nsga2.html) | P1; reproducible evolutionary baseline |
| Non-neural learning baseline | scikit-learn / gradient boosted trees | P1; check if simpler predictors suffice |
| Deep learning | [PyTorch](https://pytorch.org/), [PyTorch Geometric](https://github.com/pyg-team/pytorch_geometric) | P2; relational candidate ranking |
| Experiment logging | Structured JSON/Parquet; optional MLflow | P0 logging, P2 dashboard |
| CAD adapter | [rhino3dm](https://github.com/mcneel/rhino3dm) / RhinoCommon | P3; optional import/export after core validation |
| 3D inspection | PyVista | P3; optional extension |

Licenses, platform compatibility and exact package versions must be checked before locking dependencies. OR-Tools upstream is Apache-2.0; third-party models and datasets have separate terms. No dependency has been installed or tested here.

## 4. Proposed architecture

```mermaid
flowchart TD
    A[Scenario and room requirements] --> B[Canonical scenario schema]
    B --> C[Candidate generator]
    C --> D[Independent geometry and access validator]
    D --> E[Objective evaluator]
    E --> F[Pareto archive and experiment log]
    B --> G[Optional learned candidate ranker]
    G --> C
    E --> H[Training records]
    H --> G
    F --> I[2D viewer and optional CAD adapter]
```

The validator is independent from the candidate generator and learning model. The same evaluator is used for every baseline. No UI, CAD plugin, cloud inference or training infrastructure is needed for the first benchmark.

## 5. Baseline implementation strategy

| ID | Method | Role |
|---|---|---|
| B0 | Randomized constructive placement with validation | Sanity floor; no learning |
| B1 | CP-SAT with pre-enumerated valid room placements | Strong constrained reference; exact status only within discrete model |
| B2 | NSGA-II with a common decoder/repair | Strong multi-objective stochastic reference |
| B3 | Handcrafted ranking / small tabular predictor + same search | Tests whether deep learning is justified |
| H1 | GNN ranking + same search/repair and validation | Proposed learning-assisted method |

For small cases enumerate feasible candidates or use solver bounds to verify correctness. Compare equal wall-clock and evaluation budgets; report model inference and repair overhead.

## 6. Engineering decisions and checkpoints

- P0: synthetic single-deck cases, rectangular rooms and fixed circulation; no GPU requirement.
- P1: deterministic baseline, multi-objective archive and reproducibility checks.
- P2: add learned guidance only after a stable baseline and useful labeled data exist.
- P3: multi-deck, richer geometry and Rhino export only if preceding gates pass.

No product license has been purchased, no commercial software has been installed, and no external repository has been copied. All tool choices are provisional pending supervisor feedback and pilot results.

## 7. Acceptance checklist

- [ ] Validate dependency licenses and lock versions.
- [ ] Benchmark CPU-only CP-SAT and geometric predicates on tiny instances.
- [ ] Confirm reproducible seed handling and solver status reporting.
- [ ] Demonstrate shared validator catches deliberately invalid candidates.
- [ ] Compare search methods before implementing CAD integration.

## 2026-12-07 implementation decision
Added R0, a dependency-free finite-grid exhaustive/budgeted classical reference, before CP-SAT and NSGA-II. It provides a tiny-instance correctness oracle rather than a scalable industrial optimizer. See [PROTOTYPE_SPEC.md](../history/PROTOTYPE_SPEC.md).
