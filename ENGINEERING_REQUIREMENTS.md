# Engineering Requirements & Product Definition — proposed baseline v1.0
2026-12-09 | audited commit 12d67e73e6babc4371714d543645786efc704e7c

Stage 1 documentation completed; field confirmation open. NOT an implemented real-vessel revision system or approved engineering specification.

## Product scope
Primary users: civilian GA designers/naval architects in concept/preliminary design. Buyer hypothesis: design office/shipyard engineering management. Secondary reviewers: system engineers and project leads. Actual work practices, priorities and permission must be confirmed.
First end-to-end slice: local single-deck constraint-aware revision of an existing authorized GA, original immutable, limited editable scope, real change request, alternatives with independent checks, editable metric DXF revision/overlay and before/after comparison. No mandatory AI dependency. Preserve thesis title, generative design and real-data AI research. Reuse Studio, classical solvers, validators, exporters; no second product or engine rewrite by default.
Out of first slice: full ship/multideck synthesis, automatic classification/SOLAS approval, unvalidated stability/strength/weight/noise/HVAC analysis, production drawings, native DWG claims, cloud deployment, unapproved structural/watertight/safety alterations. Unknown mandatory conditions cannot be ignored.

## Evidence baseline
Q1–Q10 refer to the hypothetical interview answers in the discussion, not actual field interviews. Static audit of pinned code and existing technical evidence; no new integration test executed. Partial = relevant component exists but real workflow not proven. Missing = integrated capability absent in inspected contracts, not absence of every related component.
121 links, 111 successful acquisitions, 106 distinct contents, 57 area observations (55 nonconflicting), 29 typed relationship observations including earlier Gould facts, zero admitted complete real decks and real training admissions (research/real_operator_observation_evidence.json; research/real_engineering_observation_evidence.json). Counts not independent vessels. Gunnerus candidate polygons remain review-only.
Studio supports explicit room programs, zones, hard adjacency, result comparison, concept DXF and schematic 3D. CAD importer accepts straight closed planar LWPOLYLINE and POINT, not arbitrary GA. concept_project.py requires declared_concept_design; polygon_engine/access_engine/continuous/integration/fixed_portal require declared_synthetic_research. Never relabel real CAD to bypass gates. Rigid polygon poses do not implement resizing or shared-partition movement. Fixed exclusions do not automatically preserve room identity/relationships. Grid access/contact proxies are not physical doors or certified escape. Existing real_geometry_gate is a readiness report, not approval.
Code evidence paths below are relative to ship_layout/ for .py files unless explicitly research/; markdown paths are repository-root files.

## Requirements and planned acceptance
| ID | Questions | Priority | Current | Requirement | Evidence | Acceptance test (not run) |
|---|---|---|---|---|---|---|
| R01 | 1,2,10 | P0 | Partial | Source-bound GA intake; immutable original | cad_import.py; STUDIO_CAD.md | A01: Authorized original digest, revision, units and unsupported entities recorded; unknown scale blocks metric export; original untouched. |
| R02 | 1,3,4,10 | P0 | Partial | Metric geometry, stable room IDs and provenance | real_geometry_gate.py; concept_project.py | A02: All in-scope polygons mapped to source; two nonparallel scale anchors or justified equivalent; valid usable boundary; unknown regions excluded. |
| R03 | 3,5,10 | P0 | Partial | Room area, shape, zone and rule provenance | engineering.py; STUDIO_PROGRAM.md | A03: Every mandatory limit has source, units and owner; historic area never silently treated as minimum; missing mandatory rule blocks affected operation. |
| R04 | 4,7,9,10 | P0 | Missing | Lock existing room geometry and all out-of-scope objects | concept_project.py; polygon_research/polygon_engine.py | A04: Zero unauthorized changes; compare locked geometry, IDs and source refs; unknown mobility defaults to locked. |
| R05 | 4,5,8 | P0 | Partial | Typed functional and access relationships | STUDIO_PROGRAM.md; polygon_research/access_engine.py; research/real_operator_observations.json | A05: Required/forbidden adjacency independently checked; access, service and direction separate; unknown edge stays null. |
| R06 | 4,5,7,8 | P0 | Partial | Protection and physical circulation in scope | engineering.py; polygon_research/fixed_portal.py | A06: Preserve protected geometry and approved portals; actual clear width and route checked against project rules; unknown portals not counted. |
| R07 | 6,7,9,10 | P0 | Missing | Constrained local resize/move of existing rooms | concept_project.py; polygon_research/continuous.py | A07: Actual authorized revision request; preserve original; independently valid candidate or explicit unsupported/no candidate/timeout. No false infeasibility proof. |
| R08 | 5,8,10 | P0 | Partial | Independent validation with pass/fail/not evaluated | engineering.py; polygon_research/integration.py; real_geometry_gate.py | A08: Zero violations of encoded hard constraints in published candidates; unknown mandatory checks block acceptance; untested structural/stability/fire/statutory checks declared. |
| R09 | 2,8,9 | P0 | Partial | Before/after comparison and edit cost | STUDIO_RESULTS.md; concept_project.py | A09: Same metrics and comparable constraints for original/revision; report geometry changes, actual runtime, supported travel and tradeoffs. |
| R10 | 6,7,10 | P0 | Partial | Editable metric DXF revision, original preserved | concept_export.py; STUDIO_CAD.md | A10: Independent re-open and geometry/ID parity within predeclared project tolerance; no missing/extra scoped entities; separate revision/overlay; actual CAD open in pilot. |
| R11 | 7,9,10 | P0 | Partial | Engineer review and restore original | STUDIO_GEOMETRY.md; STUDIO_RESULTS.md; studio_service.py | A11: Explicit accept/reject, original digest restored unchanged; immutable snapshots; no automatic overwrite. |
| R12 | 1,5,7,8 | P0 | Missing | Real revision evidence and decision rationale | research/real_operator_observation_evidence.json; concept_project.py | A12: At least one authorized before/after revision, actual request and rules, decision and rationale; otherwise scenario study only, not historical preference. |
| R13 | 2,3,4,8 | P0 parallel | Partial | Real-only acquisition, task-specific admission and lineage split | research/real_vessel_source_evidence.json; real_geometry_gate.py | A13: Source/rights/revision verified; duplicates/sister families grouped; uncertainty preserved; no generated training examples or legacy synthetic generation runs. |
| R14 | 2,8,9 | P1 academic | Partial | Real ML/GNN and fair classical vs hybrid comparison | metric_rank_learning.py; polygon_research/integration.py | A14: Freeze eligible task-specific lineage-held-out cases and compare strongest classical/hybrid same rules, budgets, seeds, overhead; report failures and uncertainty; no guaranteed gain. |
| R15 | 1,2,9,10 | P1 product | Partial | New single-deck layout generation | concept_project.py; STUDIO_RESULTS.md | A15: Actual authorized program and source-backed envelope; independent checks; generated alternatives are design outputs, not training examples. |
| R16 | 6,8,10 | P1 product | Partial | Actual DWG converter interoperability | STUDIO_CAD.md; cad_convert.py | A16: Licensed converter execution and supported CAD parity verified; unsupported/fidelity loss reported; DXF first; no native DWG claim. |

| Question | Topic | Requirements |
|---|---|---|
| Q1 | Existing GA workflow and design sequence | R01, R02, R12, R15 |
| Q2 | Initial effort, alternatives and prior designs | R01, R09, R13, R14, R15 |
| Q3 | Room area and size criteria | R02, R03, R13 |
| Q4 | Fixed spaces, relationships and circulation | R02, R04, R05, R06, R13 |
| Q5 | Class, stability and system limits | R03, R05, R06, R08, R12 |
| Q6 | Manual effort and CAD tools | R07, R10, R16 |
| Q7 | Revision causes and propagated changes | R04, R06, R07, R10, R11, R12 |
| Q8 | Design quality and checks | R05, R06, R08, R09, R12, R13, R14, R16 |
| Q9 | Revision versus new generation | R04, R07, R09, R11, R14, R15 |
| Q10 | Inputs, controls and outputs | R01, R02, R03, R04, R07, R08, R10, R11, R15, R16 |

## Minimal logical revision contract (not a new runtime schema)
- Source: vessel/design lineage, revision/date, original digest, usage permission, metric transform and evidence, reviewer status.
- Baseline: usable scope, stable room IDs, actual polygon refs, protected objects, access geometry and unresolved regions. Original immutable.
- Request: actual author/date/change, affected rooms, permitted move/resize/shared-partition operations only when mobility documented, allowed region, locked/unknown objects, old and requested dimensions.
- Rules: ID, source, owner, units, hard or target, observed/assumed/unknown; observed area not automatic minimum; unknown mandatory check blocks affected operation.
- Result: baseline digest, changed IDs and operations, revised geometry, comparable objective vectors, independent audit, not-evaluated checks, budget/status, review decision, DXF manifest.
Reuse current contracts where possible. Choose only necessary extension after real pilot input. Locking a room must preserve identity and all scoped relationships, not merely add an exclusion. Shared partition movement requires actual movable boundary evidence and feasible domain.

## Pilot and metrics
Select one genuine authorized GA and recorded actual revision request; preferably company data with explicit permission, otherwise public rights-cleared source with documented change scope. Gunnerus has review-only polygons and unresolved scale/access/mobility; Atlantis has documented partitionability but not verified metric partition geometry. Neither is approved. If unavailable, report prerequisites and keep gate closed; no fabricated case or repeated manual CAD measurement requests.
Measure active engineer time and elapsed time separately, including import/setup, search, review and CAD cleanup; manual versus classical on same request and rules. Later freeze case/lineage, constraints, objectives, hardware, budgets, seeds for AI comparison; record time to first valid design, valid rate, final quality, overhead and manual interventions. Hypervolume only for common objective/reference. Report uncertainty and no unmeasured saving. Pilot success: original unchanged, zero encoded hard violations and at least one independently accepted candidate with editable output; otherwise explicitly failed or blocked. No numerical engineering tolerance or speed target frozen without project justification. Initial external multi-vessel pilot needs two independent admitted lineages; that is not sufficient to claim ML generalization.

## Execution order and data policy
1. Requirements baseline (this document), field validation still pending.
2. Continue broad real-vessel acquisition and authorized actual revision packages. Prioritize usable original CAD and source-linked program/rules. No arbitrary source-count cap.
3. Extract and validate real geometry and features. Separate eligibility for area learning, typed relations, geometry/revision and external benchmark. Mask missing targets. Preserve full-deck admission gate.
4. First real constraint-aware revision with existing classical motor, smallest necessary scope support.
5. Real-data ML/GNN only when appropriate eligible evidence exists.
6. Hybrid AI and generative design; compare against strongest classical control.
7. CAD integration and UX hardening.
8. Industrial and scientific validation; measurement design starts in Stage 1.
Parallel acquisition remains P0; do not delay first viable revision until arbitrary 100–200 vessels or AI training. Do not add architectures without demonstrated need.
**No new synthetic datasets, generated training variants, or legacy synthetic generation runs.** Historical code and artifacts preserved read-only. Generated alternatives from an actual authorized design task are deliverables, not training samples. No unauthorized third-party or company drawings committed publicly.

## Open decisions and exit
Actual engineer must confirm real prior revision, cause, time, tools, fixed/movable scope, rule sources, required CAD format and reviewer. Confirm permissions for academic use and publication separately. If automated checking is more valuable than revision, update baseline with evidence before engine changes. All priorities, pilot scope, checks and exclusions are proposed product/research decisions, not interview findings.
Stage 1 exit: ten topics, sixteen requirements and sixteen planned acceptance tests traced; scope, existing gap audit, logical contract and pilot gates documented. No implementation, solver/ML run, new data or admission in this stage. Next: Stage 2 real source and revision acquisition; do not skip to implementation.

### Conditional partition draft increment
R07/R08/R09/R10 have a narrowly scoped conditional two-rectangle draft path, not engineering acceptance. Independently verified scale, physical wall mobility, all locked entities, portals, class applicability and complete CAD revision remain unresolved. No new training data.

Partial straight partition support extends the conditional R07 draft only: a unique facing overlap is required, with exact polygon geometry and explicit gap. No physical portal validation, full locked-object inventory, or multi-room acceptance implied.

Multi-room conditional search is restricted to independent, noninteracting straight interfaces, up to three donors. It does not establish full ship GA optimization or R07/R12 acceptance. No new synthetic training data.

Source-line locks strengthen explicit R04/R06 geometry protection; they do not certify physical portals, clear widths or escape connectivity. Multi-room overlays are separate local metric polylines, not R10 complete GA revision acceptance.
