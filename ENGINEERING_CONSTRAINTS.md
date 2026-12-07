# P6.3 — Engineering constraint pilot
> v0.19 · single-deck synthetic research; not class or SOLAS rules

## Implemented
Metric envelope/exclusions, minimum room area and explicit rectangle shapes via the existing bridge. Functional zones, minimum room side, fixed corridor minimum width, contiguous available wall contact at the selected access cell, and maximum grid corridor-center distance to a declared access endpoint. Required/forbidden shared-edge adjacency and weighted relationships remain the existing grid constraints/objective. A straight rectangular, grid-aligned fixed corridor is required in this version; arbitrary corridor geometry is rejected rather than approximated as a compliant passage.

The common hybrid controller applies hard unary constraints to domains before ordering or forward checking. Both original and incremental feature contexts use the same filtered domain. The independent full-layout validator recomputes continuous polygon containment, area, contact, zone and corridor path for every completed layout. Any disagreement fails the run. No learned pruning or fallback. Previous unconstrained APIs remain unchanged. CP-SAT, NSGA-II and expert dataset teacher do not yet implement these extra constraints; do not compare their unmodified outputs to this constrained hybrid pilot.

## Declared research example
12 x 8 m synthetic tapered envelope, six rooms; corridor width >=1 m, room side >=2 m, available contiguous wall contact >=0.8 m and corridor-center path <=6 m. Cabins in accommodation zone, galley and mess in service zone and required adjacency. These values are chosen for a feasible demonstrator, not legal minimums, not measured Gunnerus requirements. Wall contact is not an installed door width or door swing. Path omits internal room paths, vertical travel and actual evacuation; endpoints are not verified escape exits. Weight/CG, structural and stability checks deferred until reliable data. Compactness is still bounding-box gap, not naval efficiency or usable area. No real-vessel training data admitted.

## Evidence
```bash
python -m pip install -r requirements-learning.txt -r requirements-real-data.txt
python -m unittest discover -s tests -v
python -m ship_layout.engineering_pilot
```
Three policies with fixed 1000 branch cap and 15 s cooperative cap, seed 7; one deliberately impossible contact control. Frozen toy-domain ML is exploratory only. JSON domain rejection counts, actual layouts, individual audit measurements and SVG output. Not a fair statistical comparison. Check CI for actual results.

## Next
P6.3b: adapt common domain/constraint contract to expert labeling and strong classical comparators, add independent tiny exact controls and realistic program scenarios. P6.4 build grouped metric synthetic dataset with explicit provenance, verify label quality and train/validation separation. Real geometry review remains parallel; analyst scale evidence supports mm but no reviewed real polygons. No more general CAD automation prerequisite. Do not claim calibrated-to-real or regulatory suitability until separately validated.

## P6.3b — common comparator and teacher integration (v0.20)
CP-SAT (including fixed prefix/scalar mode), NSGA-II, and expert action sampling now accept the same optional engineering constraint contract. Hard unary domain filtering precedes search; original pair compatibility and independent continuous leaf checks retained. Old unconstrained paths and frozen dataset manifests unchanged. The action sampler only accepts the built-in engineering expert; recorded candidate features use filtered domains. A bounded teacher failure is UNKNOWN_BUDGET, not an infeasibility certificate. No retraining, new split or readiness claim. New pilot checks a two-room exact feasible and infeasible control against independent unfiltered Cartesian enumeration, hybrid, CP-SAT and expert completion counts; NSGA-II is not an exact solver. Five methods on one larger synthetic case with nominal two-second cooperative limits; model loading and common compilation excluded, no significance claims. Full output and action certificates retained. First P6.3 CI failure was a test fixture relying on an unconstrained bounded solver to find a layout; the test now uses the known constrained program as the positive control and changes a rule to make it invalid. Check CI for actual results. P6.4 still needs varied metric cases, grouped split protocol and quality gates; real-vessel calibration remains open.
