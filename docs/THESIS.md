# Thesis

**Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design** (MSc)

## Research question

> **At what problem difficulty does learned guidance start to help constraint-based layout search?**

Early-stage internal arrangement is a constrained combinatorial problem. A layout must satisfy hard geometric and functional rules, and among the feasible layouts some are better than others. Two families of methods compete:

- **Classical search:** exact constraint checks with randomized local search, CP-SAT, NSGA-II and Pareto destroy-and-repair.
- **Learned guidance:** models trained on solver behaviour that reorder candidate moves inside the same search. They never prune.

The thesis does not assume learning helps. It measures *where* it helps, as a function of problem difficulty, against the strongest classical control under equal search budgets.

## Method principles

- **Hybrid, not replacement.** The mathematical engine (validator, search, Pareto archive, hypervolume) is the backbone. Learned models are an optional ordering policy inside it.
- **Independent validation.** Every reported layout is re-checked by a validator that shares no code path with the generator.
- **Strongest control.** AI variants are compared with the best classical method at equal search budget, never with a weak baseline.
- **Frozen protocols.** Protocols, checkpoints and thresholds are committed before results. Negative results are kept and reported.
- **No overclaiming.** "No feasible layout found" is not a proof of infeasibility, and synthetic evidence is not real-vessel validation.

## Verified evidence (synthetic, development scale)

| Study | Setup | Result |
|---|---|---|
| Learned ranking quality ([NETWORK_AI](history/NETWORK_AI.md)) | 648 audited actions; validation family-macro strict-pair accuracy | handcrafted .771, pairwise linear .768, GINE GNN .680, GNN without edges .680, MLP .599. Graph edges add nothing measurable. |
| Matched optimization, development ([ADVANCED_OPTIMIZATION](history/ADVANCED_OPTIMIZATION.md)) | 40 runs, 4 cases × 2 seeds × 5 methods | Mean HV: classical repair **.835**, AI repair .795, NSGA-II .766. AI repair vs classical repair: 2 wins, 6 losses. |
| Held-out inference ([FINAL_SCIENTIFIC_VALIDATION](thesis/FINAL_SCIENTIFIC_VALIDATION.md), P1.1) | 1,361 sequestered test and OOD actions, no fitting | Ranking test/OOD: pairwise .730/.780, graph .701/.723, heuristic .694/.751. |
| Frozen dense evaluation (P1.2) | 8 dense roots × 2 seeds × 5 methods, 80/80 feasible | Mean HV: classical repair **.714**, AI repair .711, NSGA-II .701. AI vs classical repair Δ −.003, 2 wins, 2 ties, 4 losses, 95% CI [−.011, .004]. |

**Reading.** Neighbourhood repair is the most effective classical component: +.088 HV over the legacy portfolio in development and +.021 in the dense evaluation. Learned guidance is competitive with the strongest classical control but has not beaten it. The likely reason is that **the benchmark problems are too easy**. The 24-room network case finds its first feasible layout in about 0.6 s, the reference deck in milliseconds, and all 80 dense runs were feasible. When classical search already saturates, ordering advice has no room to pay off. That observation is what the research question targets.

## Difficulty-threshold study (done, 2026-12-10)

Full report: [DIFFICULTY_THRESHOLD.md](thesis/DIFFICULTY_THRESHOLD.md). 520 runs on witness-feasible instances whose difficulty was swept from 0.60 to 0.89 occupancy, in zoned and free (bin-packing) modes. Frozen checkpoints, no fitting.

- **Threshold found.** Inside randomised construction, learned ordering *hurts* below about 0.8 occupancy (−0.10 to −0.15 HV, 0/4 roots). It *helps* above it: up to +0.29 HV, and feasibility rises from 25% to 75%.
- **Exact packing dominates that regime.** A CP-SAT packing phase over room rectangles solves every zoned instance in about 0.5 s with the best HV. It also solves free instances up to full packing that every randomised method fails on. It is now the product default (`robust`).
- **No added value on top.** The frozen learned guidance adds nothing measurable on top of exact packing (−0.106 to +0.000).

**Next research step.** Move the learned component to roles exact search does not cover cheaply, each tested against `robust` as the control under a frozen protocol:

- Pareto quality in repair on large decks.
- Difficulty prediction for strategy and budget selection.
- Learned solution hints that warm-start CP-SAT.

If licensing allows, also run the external ShipSpace-GA benchmark (Odendaal & de Winter, arXiv:2610.09585).

## Engine capacity on large decks (done, 2026-12-11)

Full report: [CAPACITY.md](thesis/CAPACITY.md). 64 runs of the default search from 14 to 61 rooms, on 0.5 m and 0.25 m grids (up to 27,648 cells), on witness-feasible instances.

- **With bays assigned, every run succeeds.** 60 rooms on 27,648 cells give a first design within 20 s.
- **Free assignment is the bottleneck.** Where both modes succeed, the free one takes 4–11 times longer. It fails above about 48 rooms on tight programmes, and in every 48+ room run on the 0.25 m grid.
- **Limits are now measured.** The engine takes 64 rooms and 28,000 cells, up from 32 and 6,000. Preprocessing was made 2–4 times faster with results proven identical.

The bottleneck motivates the next study: exact block decomposition of the deck, with the room-to-block assignment as the role tested for learned guidance.

## Block decomposition and a learned assignment prior (done, 2026-12-12)

Full report: [BLOCKS.md](thesis/BLOCKS.md). The protocol, decision rules and the learned checkpoint were frozen before the run: 128 runs on witness-feasible decks of 20–59 rooms, with fresh programmes.

- **Exact decomposition does not beat the default.** Corridors split a deck into blocks, and the problem then separates exactly per block (logic-based Benders). It found designs in 15 of 32 runs against 21 for `robust`. It was 2–5 times faster only where rooms fill their bay depth with slack. The master's relaxations are weak when rooms rotate or leave depth unused.
- **The learned prior does not help.** A bipartite graph neural network over rooms and blocks, trained on 575 synthetic decks, found designs in 10 of 32 runs. It lost to both the unguided decomposition and a classical prior. Its training signal was weak, 4% below uniform in validation cross-entropy, because witness labels of interchangeable rooms are ambiguous.
- **Consequence for the research question.** Learned ranking of moves, learned construction order and now learned assignment all fail to beat the strongest classical control. Where the decision has an exact, cheap formulation, the solver wins. Where it does not, the labels are too weak. The next learned role should have unambiguous, information-rich labels. Two candidates are a solver-labelled packability classifier for block contents, and designer preferences from real arrangements.

## Retrodiction on a real vessel (done, 2026-12-10 and 2026-12-11)

Full report: [RETRODICTION.md](thesis/RETRODICTION.md). The forward block of R/V Gunnerus 1-DECK was traced from NTNU's published GA (CC BY-NC 4.0, fetched by hash and never stored here). Its rooms were detected at their own labels by the product's takeoff, and the engine re-planned them in 36 runs.

- **Takeoff on a real drawing.** Three of five detected rooms agree with their printed areas within 2.2%. The other two expose stale area texts in the drawing; their sum agrees within 1.9%.
- **Room shape is the binding limit.** Hull curvature costs 9.2% of the envelope in whole grid cells. Rectangles that keep 80% or more of each traced area are proven infeasible by CP-SAT. Hull-clipped rooms are the engine's next requirement.
- **When representable, fast and close.** All 24 runs at tolerance 0.25 or more found designs within 2.4–3.1 s. At the tightest feasible program, the closest design re-finds the built arrangement: mean IoU 0.745, both as-built adjacencies kept. With looser programs, the designs drift from it.
- **Rooms that follow the hull close the gap (retrodiction-v2).** The engine now clips grid rectangles by the hull and fixed spaces. Whole rectangles (minimum fill 1.0) again need tolerance 0.25, and the closest design again reaches IoU 0.748. With minimum fill 0.55, which admits the 1-person cabin's built shape (65% fill), rooms keeping 95% of their traced area are feasible. In all six runs the engine re-finds the built arrangement at mean IoU 0.939, with every room at 0.91 or more and both adjacencies kept. The first design arrives in about 0.1 s. Exact programs (tolerance 0) remain proven infeasible.
- **A real deck found a real bug.** The exact packing phase mishandled doors facing corridor runs of different length. It is fixed and pinned by a test, and the difficulty-threshold results are unaffected.

## Real-deck corpus pilot (started, 2026-12-12)

Full report: [DECK_CORPUS.md](thesis/DECK_CORPUS.md). The next learned role is a critic that ranks validator-approved alternatives by their resemblance to real arrangements, trained on real decks rather than solver output. No public dataset has room-level ship decks. The corpus is therefore traced in the product's takeoff from US Government general-arrangement booklets.

- **Sources.** 16 sheets are pinned by SHA-256 and fetched at run time. Ten are by federal authors (USCG Naval Engineering, Military Sealift Command; no copyright under 17 U.S.C. 105). Six are NOAA sheets, kept to the thesis until their author is established.
- **Tooling.** The takeoff now reads scanned sheets. It offers click proposals, wall-snapped boxes and traced outlines, and it records the tracing time. All 16 sheets review in 2.5–6.2 s.
- **Open.** Human minutes per deck decide the corpus size. At about 300 decks the critic is trained; below about 100 the learned role falls back to preference learning.

## Open items

- **Real vessels.** One real deck block (Gunnerus, above) has been re-planned as a retrodiction. It is a single case of four rooms, traced by one reader. Broader real-vessel evidence needs more decks, ideally ones with corridor-served cabins, a second reader for the takeoff, and the ShipSpace-GA benchmark if licensing allows.
- **Literature.** The [literature review](thesis/LITERATURE_REVIEW.md) is a focused working draft and still needs to be extended into a systematic review.
- **Domain scope.** The model covers a single deck, grid rectangles (optionally clipped by the hull and fixed spaces) and two objectives. Frame spacing, fire zones, bulkheads and multi-deck interaction are out of scope and listed as limitations.

## Thesis foundation documents

[Problem formulation](thesis/PROBLEM_FORMULATION.md) · [Research gap](thesis/RESEARCH_GAP.md) · [Literature review](thesis/LITERATURE_REVIEW.md) · [Research evidence](thesis/RESEARCH_EVIDENCE.md) · [Existing solutions](thesis/EXISTING_SOLUTIONS.md) · [Dataset research](thesis/DATASET_RESEARCH.md) · [Final scientific validation](thesis/FINAL_SCIENTIFIC_VALIDATION.md) · [Scientific evidence record](thesis/SCIENTIFIC_EVIDENCE.md)

How the numbers above can be checked is described in [Reproducibility](REPRODUCIBILITY.md).
