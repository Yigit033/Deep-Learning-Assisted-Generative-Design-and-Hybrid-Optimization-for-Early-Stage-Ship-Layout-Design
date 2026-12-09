# Executable Prototype Specification — v0.2
> 2026-12-07 · Engineering scope freeze for first reference engine only

This specification supersedes broader implementation suggestions in [PROBLEM_FORMULATION.md](../thesis/PROBLEM_FORMULATION.md) for the first runnable prototype; the larger thesis formulation remains a proposal.

## Scope and representation

A synthetic civilian single-deck rectangular space with a connected reserved corridor, optional blocked cells, rectangular rooms and predefined functional preferences. Integer cells represent square areas of side delta_m. Each room has unique ID, minimum area in cells and explicitly allowed (width,height) pairs. Enumerated orientations are input, not inferred. A room access point is an adjacent walkable corridor cell; there is no physical door width model. All corridor cells must be 4-neighbor connected to one exit. The prototype intentionally does not model arbitrary polygons, local room zones, nonzero clearance, fixed room placements, deck heights, mass distribution, or statutory requirements. Unsupported input fields are rejected.

Decision variables for room i: origin (x_i,y_i), shape (w_i,h_i) and corridor access cell d_i. Require one placement per room, area >= minimum, inside the envelope, no blocked/corridor cells occupied, disjoint room interiors, and an accessible corridor cell adjacent to an occupied room boundary. Required adjacency means sharing a cell edge; forbidden adjacency means no shared cell edge. Corner contact does not count.

## Objectives

Let W be the total nonnegative integer relation weight, and L_ij the shortest 4-neighbor corridor path in steps between the selected access cells. Primary raw objective S = sum(w_ij L_ij); report access_m = delta_m S/W, or zero if W=0. Secondary raw objective G = bounding rectangle area in cells minus total occupied room cells; report compactness_gap = G/(deck width × deck height). This gap is a coarse proxy and can include reserved corridor/exclusions; it is not construction cost. Fixed denominators mean integer objective pairs (S,G) can be compared exactly.

## Search and correctness

- Candidate generation: enumerate every allowed position/shape/access combination; prefilter local geometry.
- Reference search R0: deterministic minimum-domain-first depth-first enumeration with bitmask overlap checks; optional seeded randomized candidate order.
- Independently validate complete candidates using explicit cell sets and corridor BFS before scoring.
- Maintain a nondominated archive over exact integer objectives. Store one representative for each objective vector; this prototype does not measure layout diversity.
- A positive node budget limits candidate attempts, not wall time; precomputation is outside the budget and included in reported elapsed time.
- COMPLETE means all enumerated assignments were explored or excluded by sound checks. With no valid candidates, only COMPLETE establishes discrete infeasibility. BUDGET_EXHAUSTED never proves infeasibility or global optimality.
- All outputs are mathematical concept candidates, never approved arrangements.

## Acceptance criteria

Unit tests: input validation, overlap, blocked cells, disconnected corridor, invalid access, required/forbidden adjacency, objective calculation, Pareto dominance, reproducibility, budget status, exact tiny-case comparison to Cartesian enumeration. Smoke test: 8-room synthetic civilian fixture, bounded search and independently valid archive.

## Next scientific milestones

1. Confirm R0 correctness and profile scaling.
2. Implement CP-SAT and NSGA-II under the same evaluator, with comparable runtime/evaluation budgets.
3. Create grouped synthetic data and freeze test split; do not train on test solutions.
4. Test learned ranking under the same search, then compare to handcrafted and tabular models.

No target improvement is asserted until controlled experiments are complete.
