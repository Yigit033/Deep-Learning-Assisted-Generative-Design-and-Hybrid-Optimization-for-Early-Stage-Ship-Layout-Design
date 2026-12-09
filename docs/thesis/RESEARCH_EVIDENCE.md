# Research Evidence & Implementation Decisions
> Phase 0 / Phase 1 transition · 2026-12-07 · Focused full-text review, not systematic review

This document supplements [LITERATURE_REVIEW.md](LITERATURE_REVIEW.md). It records evidence actually accessible during this iteration, separates peer-reviewed research from preprints, and maps findings to a civilian single-deck concept benchmark. No paper's reported results have been independently reproduced.

## Evidence log

| Source | Access on 2026-12-07 | Extracted findings | Decision |
|---|---|---|---|
| Kim & Roh, 2025, *Review of ship arrangement design using optimization methods*, [DOI](https://doi.org/10.1093/jcde/qwae112), JCDE 12(1), 100–121 | Publisher indexed excerpts and institutional metadata; direct HTML inaccessible | Reviews variables, objectives and constraints; multiobjective formulations and heuristic search are established | Keep explicit requirements, independent checks, multiple objectives and strong baselines; full-text review pending |
| Louvros et al., 2022 (online 2021), *Multi-objective optimisation as an early design tool for smart ship internal arrangement*, [DOI](https://doi.org/10.1080/17445302.2021.1926142), [open PDF](https://strathprints.strath.ac.uk/76250/7/Louvros_etal_SOS_2021_Multi_objective_optimization_as_an_early_design_tool.pdf) | Full paper accessible; sections 2.3, 3, 4, 5.2 and 6 examined | Uses spatial matrix and room encoding; weighted functional distance, noise and exit-related proxies; acknowledges omitted corridors in real case and proposes actual walkable distances | Represent usable space explicitly, reserve circulation, compute graph path distance; verify tiny cases first; do not imply statutory egress compliance |
| Wang & Chen, 2021, *An Approach to Ship Deck Arrangement Optimization Problem Using an Improved Multiobjective Hybrid Genetic Algorithm*, [DOI](https://doi.org/10.1155/2021/8784923) | Full HTML accessible, sections 1–2, 3 overview and conclusions examined | Formulates arrangement as constrained placement; multiobjective and hybrid search have established precedent; resulting concepts need designer review | Treat hybrid optimization as baseline precedent, not novelty; use independently validated feasible archive |
| Odendaal & de Winter, 2026, *Procedural Generation of Conceptual 3D Ship Internal Arrangements for Design-Space Exploration*, [arXiv](https://arxiv.org/abs/2610.09585), [indexed full-text mirror](https://hub.valency.io/works/W_wza4b9dr) | Preprint abstract and mirrored full text; official HTML unavailable; dataset DOI files not verified | Authors report paired spatial and graph data for synthetic arrangements; acknowledge generator bias and omitted detailed constraints | Synthetic diversity, group-held-out evaluation and clear representation limits; no ingestion until license and civilian subset verified |
| le Poole et al., 2022, WARGEAR, [publisher](https://www.sciencedirect.com/science/article/pii/S0029801822002608) | Abstract and institutional record only | Historical evidence that automatic early-stage arrangement generation predates this project | Bibliographic context only; no reproduction or military-specific application in the civilian benchmark |
| Multi-deck cabin layout, 2024, [publisher](https://www.sciencedirect.com/science/article/abs/pii/S0029801824002105) | Abstract only | Related staged allocation and heuristic optimization | Full text pending; no claims of replicated method |

## Synthesis and decision record

- D01: Start with a small civilian service/accommodation deck, fixed corridor and explicit rectangular room candidates. No detailed whole-ship design claim.
- D02: Use traversable corridor cells for functional access rather than straight-line centre distance. Grid paths are a simplified proxy, not evacuation simulation.
- D03: Preserve two separate objectives and report nondominated alternatives. Weighted preferences are input data, not regulatory rules.
- D04: Before using CP-SAT/NSGA-II or machine learning, implement a dependency-free finite-grid enumerator as a correctness reference. Bounded search may terminate without proof; exact enumeration is practical only for tiny instances.
- D05: Keep training, evaluation and geometric feasibility separate. No learned component in this iteration.
- D06: Freeze the executable specification at version 0.2 for this prototype only. Supervisor approval, data rights, systematic screening and industrial validation remain open.

## Remaining academic work

Acquire full text of Kim & Roh and the multi-deck study through institutional access; perform forward/backward citation search and extract reproducible comparative metrics. Confirm the ShipSpace records independently. Look specifically for graph-conditioned candidate ranking in civilian facility and ship layout optimization before claiming a research gap. Document unavailable papers rather than extrapolating from abstracts.

The implemented experiment is an original, deliberately reduced mathematical benchmark, not a reproduction of any cited article. See [PROTOTYPE_SPEC.md](../history/PROTOTYPE_SPEC.md).
