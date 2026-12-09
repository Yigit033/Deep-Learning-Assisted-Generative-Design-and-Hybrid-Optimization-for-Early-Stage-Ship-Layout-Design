# Problem Formulation
> Phase 0 · v0.1 · 2026-12-07 · Proposed research specification, pending supervisor approval

[Literature](LITERATURE_REVIEW.md) · [Solutions](EXISTING_SOLUTIONS.md) · [Data](DATASET_RESEARCH.md) · [Gap](RESEARCH_GAP.md)

## 1. Problem statement

Given a fixed civilian vessel deck envelope, functional room requirements, a predefined circulation region and design constraints, generate multiple feasible early-stage room arrangements that trade off functional distance and layout compactness. Investigate whether a learned candidate prior accelerates search without sacrificing feasibility or diversity.

**V0 scope:** one civilian accommodation/service deck; 8–12 rectangular spaces; fixed corridor and exit locations; rectilinear deck boundary initially; integer placement grid. A concept-level decision-support tool, not an approved general arrangement.

**Out of scope:** military-specific arrangement, whole-ship design, structural scantlings, hydrostatics/stability certification, pipe routing, detailed fire/evacuation simulation, CAD UI and class approval. Multi-deck allocation and irregular polygons are future extensions.

## 2. Inputs and coordinate conventions

| Symbol | Definition |
|---|---|
| D | Available deck polygon (m² geometry in x/y metres) |
| O | Union of excluded/fixed regions |
| C | Reserved circulation polygon |
| E | Fixed exit/access target points or regions |
| R | Room set i = 1…n |
| Aᵢ | Minimum required room area |
| Sᵢ | Allowed rectangular shapes/orientations |
| W | Weighted functional relation matrix; nonnegative weights |
| G_req | Required/forbidden proximity or adjacency relationships |
| δ | Grid resolution in metres, recorded per scenario |
| qᵢ | Optional clearance and allowed-zone requirements |

Example pilot parameters (synthetic, not regulatory): δ = 0.25 m, n = 8–12, room sizes chosen from an explicit scenario catalog. Verify sensitivity at a finer grid; do not assume the discretized optimum is the continuous optimum.

## 3. Decision variables

For each room i choose integer grid origin (uᵢ,vᵢ), permitted shape sᵢ and orientation rᵢ in {0°, 90°}. The placement yields polygon Pᵢ in physical coordinates x = δuᵢ, y = δvᵢ. Choose an access point dᵢ from allowed boundary locations adjoining C. For CP-SAT v0, enumerate valid candidate placements and use Boolean zᵢₚ selecting exactly one placement p per room. Pre-filter candidates violating containment or access and add pairwise conflicts for incompatible placements. This avoids treating arbitrary polygon constraints as native CP-SAT primitives.

## 4. Hard feasibility constraints

| ID | Requirement |
|---|---|
| C01 | Each required room appears exactly once. |
| C02 | Each room lies inside usable deck D minus O and C (up to a documented numerical tolerance). |
| C03 | Room interiors do not overlap; boundary contact is permitted where specified. |
| C04 | Each room satisfies minimum area, allowed dimensions/orientation and assigned zone. |
| C05 | Specified clearances, required adjacency and forbidden relationships are satisfied. Adjacency requires meaningful shared boundary, not corner contact alone. |
| C06 | Every room has a valid door/access interface to the circulation region and a traversable path to a designated exit. |
| C07 | Fixed elements remain fixed; all required metadata and units are valid. |

Hard constraints are non-negotiable. Reject a candidate if any mandatory check fails; an AI confidence score is never evidence of feasibility. Use an independent Shapely-based evaluator and circulation graph/raster cross-check. Record the geometric tolerance in metres and area tolerance in square metres; select them against grid and numeric precision in pilot. Fixed corridor width and exits are synthetic scenario inputs, not asserted regulatory minima.

## 5. Multi-objective optimization

Minimize the vector F(X) = (f_access, f_compact) over the feasible set.

- f_access = Σ_(i,j) wᵢⱼ · d_C(dᵢ,dⱼ) / Σ_(i,j) wᵢⱼ. Here d_C is shortest traversable path through circulation, in metres. Define f_access = 0 when no positive-weight relation exists; disconnected required paths are infeasible.
- f_compact = area(BBox(∪Pᵢ) minus ∪Pᵢ) / area(D). This dimensionless bounding-box gap is a deliberately simple spatial compactness proxy, not construction cost. Fixed corridor/exclusions can distort it; test sensitivity and report limitations.

No generic utilization objective when total room area and deck are fixed (it would be constant). Report area use separately. Optional later objective: mass-balance proxy only when reliable component masses are provided; neither centroid nor mass moment certifies ship stability.

A feasible design dominates another if it is no worse in all objectives and strictly better in at least one. Return a deduplicated non-dominated archive with raw units and objective trade-offs. Freeze normalization and reference points from training/pilot, not test outcomes.

## 6. Learning-assisted hybrid search

Scenario graph nodes: rooms and optional spatial zones; edges: required/weighted functional relationships. Features: room area, allowed shape, partial occupancy, geometric position, remaining candidate count and relation weights. Graph plus spatial grid features may be needed; a room graph alone cannot encode arbitrary containment.

Proposed H1: a message-passing GNN scores feasible candidate placements conditioned on the current partial layout. Train using rankings derived from downstream search/evaluation outcomes on training scenarios. A shared search controller uses scores as a soft ordering or initialization prior; retain random exploration and fallback. Candidate selection never changes hard constraints. Validate completed candidates independently and maintain Pareto archive.

Initial comparator: same search controller with handcrafted ranking or random ordering, plus CP-SAT and NSGA-II. Avoid changing solver, repair, budget and learned component simultaneously. A simpler tabular model must be included before claiming a deep-learning benefit.

## 7. Verification and benchmark protocol

| Metric | Definition |
|---|---|
| Feasible return rate | fraction of instances with ≥1 independently valid candidate before budget |
| Published candidate validity | valid returned layouts / all returned layouts; required 100% against modeled checks |
| Time to first feasible | wall time including preprocessing, inference, repair and validation; report censored timeouts |
| Hypervolume | feasible non-dominated set; fixed reference point and objective scaling |
| Search efficiency | objective/validator evaluations and wall time to target quality |
| Diversity | unique valid layouts and geometric/assignment distance across archive |
| Transfer | performance on held-out scenario families and OOD geometries |

Use same instance sets, hardware, thread settings and time/evaluation budgets. Separate equal-time and equal-evaluation experiments. For stochastic methods use a planned minimum of 10 seeds per instance where affordable; report paired effect estimates and bootstrap confidence intervals grouped by scenario, not treating sibling variants as independent. Include training cost separately and estimate break-even number of queries. For small instances compare with exhaustive enumeration or certified solver bounds; solver status UNKNOWN is not infeasibility.

Illustrative target: ≥20% median reduction in time to first feasible on held-out cases, with no meaningful deterioration in feasible return rate and Pareto quality. This is a provisional research threshold, not a result or a promised outcome; freeze non-inferiority margins after pilot and before testing.

## 8. Engineering validation boundary

[IMO SOLAS II-2 summary](https://www.imo.org/en/ourwork/safety/pages/summaryofsolaschapterii-2-default.aspx) establishes the relevance of safe escape. Our simplified access proxy is not a SOLAS check. Vessel-specific regulations, flag/class interpretation, fire zones, door operation and evacuation require expert review and separate validation. No compliance or seaworthiness claims.

## 9. Implementation sequence and gates

- [ ] Approve civilian vessel/deck scope and design criteria.
- [ ] Implement schema and independent validator; hand-built pass/fail fixtures.
- [ ] Solve tiny instances by enumeration/CP-SAT; cross-check.
- [ ] Produce deterministic pilot benchmark and baseline archive.
- [ ] Evaluate learning data quality before training H1.
- [ ] Freeze protocol; compare; document negative results as valid findings.

All parameters and choices here are provisional proposals. No implementation, simulation or result is asserted.

## 2026-12-07 executable specification
[PROTOTYPE_SPEC.md](../history/PROTOTYPE_SPEC.md) freezes v0.2 for the first dependency-free finite-grid reference engine. It narrows the implementation to supported discrete constraints, fixed connected circulation, integer objectives and bounded/exhaustive status semantics. The broader formulation remains future research scope, not implemented functionality.
