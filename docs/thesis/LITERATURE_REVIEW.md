# Literature Review
> Phase 0 · Research foundation · v0.1 · 2026-12-07 · Working draft, not a systematic review

**Project:** Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design

**Research focus:** Constraint-aware generation of early-stage civilian ship internal arrangements and empirical evaluation of learned search guidance.

**Companion documents:** [Existing solutions](EXISTING_SOLUTIONS.md) · [Data](DATASET_RESEARCH.md) · [Problem formulation](PROBLEM_FORMULATION.md) · [Research gap](RESEARCH_GAP.md)

## 1. Executive synthesis

Ship arrangement is a coupled spatial allocation and geometric layout problem. Room requirements, available deck area, functional relationships, circulation and mass distribution interact. Automated generation, multi-objective optimization and hybrid heuristics have substantial precedent. Neither automatic generation nor combining algorithms is, by itself, a defensible novelty claim.

The proposed research isolates a narrower question: can learned guidance reduce the cost of finding feasible, diverse, competitive layouts relative to strong non-learning methods, without relaxing engineering constraints?

## 2. Evidence and search method

This initial scoping review used targeted public web searches on 7 December 2026. The evidence below is based on publisher/repository records, abstracts, and accessible HTML; full-text extraction and citation chaining are still pending. No database-wide screening counts or experimental results are asserted.

| Query family | Purpose |
|---|---|
| ship general arrangement AND optimization | Direct maritime literature |
| ship compartment OR multi-deck cabin AND layout generation | Spatial allocation and geometric realization |
| WARGEAR AND early-stage ship design | Historical design-generation reference |
| ship internal arrangement AND dataset OR procedural generation | Training data and representations |
| graph-conditioned floorplan AND generative design | Transferable learning methods |
| ship layout AND deep learning OR reinforcement learning | Competing learning-based approaches |

Next search: Scopus, Web of Science, Google Scholar, IEEE Xplore and TRID where accessible; backward/forward citation chasing. Cover English-language publications from 2000 through the search date, plus earlier foundational work discovered by chaining. Record query, date, database, hit count, DOI, inclusion/exclusion reason, and full-text availability. Include research on spatial arrangement generation/optimization, constraint-aware graph-to-layout methods and benchmark data. Exclude pure hull-form, CFD or structural sizing studies unless they offer a directly transferable method. Two-stage screening (title/abstract, then full text); deduplicate by DOI/title. A single-reviewer process and access limitations must be reported.

## 3. Core evidence matrix

| ID | Publication / source | Relevance and implications | Evidence status |
|---|---|---|---|
| L01 | Kim & Roh (2025), [Review of ship arrangement design using optimization methods](https://academic.oup.com/jcde/article/12/1/100/7922870), JCDE 12(1), 100–121 | Establishes the domain taxonomy and motivates fair comparison across objectives and algorithms. | Indexed abstract/excerpts; full text pending |
| L02 | van Oers (2011), [A packing approach for the early stage design of service vessels](https://research.tudelft.nl/en/publications/a-packing-approach-for-the-early-stage-design-of-service-vessels/) | Early exploration of 3D configurations; generation and packing predate modern DL. | Institutional record |
| L03 | le Poole et al. (2022), [WARGEAR](https://www.sciencedirect.com/science/article/pii/S0029801822002608), Ocean Engineering 250, 110815 | Historical reference for automated detailed layout generation. Do not assume its implementation or data are reusable. Our experimental scope is civilian. | Abstract / publisher record |
| L04 | le Poole (2024), [Automated Layout Generation and Design Rationale Capture to Support Early-Stage Complex Ship Design](https://doi.org/10.4233/uuid:9ba03a3a-2bf1-44eb-a994-d497b30788f0) | Motivates traceability and designer-in-the-loop workflows. | Institutional record |
| L05 | Louvros et al. (2022), [Multi-objective optimisation as an early design tool for smart ship internal arrangement](https://doi.org/10.1080/17445302.2021.1926142) | Direct precedent for multi-objective internal arrangement optimization; candidate baseline reconstruction. | Publisher / institutional record |
| L06 | (2021), [An Approach to Ship Deck Arrangement Optimization Problem Using an Improved Multiobjective Hybrid Genetic Algorithm](https://doi.org/10.1155/2021/8784923) | Hybrid optimization already exists; algorithm combination alone is not novelty. | Indexed abstract |
| L07 | (2024), [Research on the intelligent layout method of ship multi-deck cabins based on improved SLP and GMBOA](https://www.sciencedirect.com/science/article/pii/S0029801824002105) | Separates deck assignment and within-deck arrangement; useful precedent for staged scope. | Publisher abstract |
| L08 | Lü et al. (2026), [Review of research on ship compartment spatial layout optimization](https://doi.org/10.19693/j.issn.1673-3185.04752) | Recent review identifies dataset quality and intelligent optimization as directions; does not prove absence of related research. | Publisher abstract |
| L09 | Odendaal (2026), [Procedural Generation of Conceptual 3D Ship Internal Arrangements for Design-Space Exploration](https://arxiv.org/abs/2610.09585) | Preprint reporting graph/voxel synthetic arrangements. Potential external benchmark, and direct prior art for procedural dataset generation. | Preprint HTML; data files not inspected |
| L10 | Hu et al. (2020), [Graph2Plan: Learning Floorplan Generation from Layout Graphs](https://arxiv.org/abs/2004.13204) | Demonstrates transferable graph-and-boundary conditioning for building plans, not naval validation. | Preprint abstract |
| L11 | [House-GAN](https://ennauata.github.io/housegan/page.html) (ECCV 2020) | Graph-constrained generative design precedent in buildings. Potential methodological comparison, not a maritime baseline. | Author project page |
| L12 | Deb et al. (2002), [A fast and elitist multiobjective genetic algorithm: NSGA-II](https://doi.org/10.1109/4235.996017) | Foundational multi-objective search baseline. | Publisher metadata/abstract |
| L13 | (2024), [Collaborative layout optimization of ship equipment and pipe based on improved multi-agent reinforcement learning and artificial fish swarm algorithm](https://www.mdpi.com/2077-1312/12/7/1187) | Learning plus optimization already exists in related maritime subproblems; distinguish compartment arrangement from equipment routing. | Publisher record |
| L14 | [Representation-Aware Generative Modeling for Early-Stage Ship Design](https://www.mdpi.com/2077-1312/14/7/642) (2026) | Recent generative modeling for hull representation; not equivalent to internal arrangement. | Publisher record |

## 4. Method families and research implications

| Family | Strength | Limitation to test |
|---|---|---|
| Rule-based packing / constructive heuristics | Explicit decisions, rapid candidate generation | Search bias; brittle under changed requirements |
| Constraint programming / mathematical programming | Explicit feasibility; bounds or proof when solver status permits | Discretization and combinatorial complexity |
| Evolutionary multi-objective search | Diverse trade-offs, flexible objectives | Many evaluations; stochastic variance |
| Graph-conditioned neural generation | Learns relationships and candidate priors | Data dependence, geometric violations, distribution shift |
| Learned guidance + exact checks | Potential search acceleration with explicit verification | Training cost, weak baselines, repair overhead can erase gains |

Learning does not replace containment, clearance or accessibility checks. An image resembling a floorplan is not an engineering-valid arrangement. Full stability, fire safety and statutory certification require separate domain models.

## 5. Full-text extraction protocol

For every included paper record: citation, vessel/application scope, design stage, inputs, geometric representation, decision variables, hard constraints, objectives, solver, training data, split, baseline, compute budget, metrics, uncertainty, reproducibility artifacts, limitations and transferable insight. Mark unreported fields as unknown. Preserve quotations only when necessary and cite original pages; do not infer performance from abstracts.

Priority order: L01 → L05/L06/L07 → L02/L03/L04 → L08/L09 → L10/L11/L13 → L12/L14. Run a forward-citation search for recent learning-assisted maritime arrangement papers before freezing the novelty statement.

## 6. Phase 0 exit criteria

- [ ] Obtain and extract full text for core direct-domain papers.
- [ ] Record reproducible search strings and screening decisions.
- [ ] Identify at least two implementable non-learning baselines.
- [ ] Map published constraints/objectives to the proposed civilian benchmark.
- [ ] Review closest competing learning methods with supervisor.
- [ ] Update the [research gap](RESEARCH_GAP.md) if prior art overlaps.

**Conclusion:** The literature supports feasibility of the research direction, not superiority of the proposed model. No novel algorithm or measured improvement has yet been demonstrated.

## 2026-12-07 follow-up
See [RESEARCH_EVIDENCE.md](RESEARCH_EVIDENCE.md) for focused full-text findings, source-access limitations and implementation decisions. The initial evidence table above remains a scoping record; systematic review is outstanding.
