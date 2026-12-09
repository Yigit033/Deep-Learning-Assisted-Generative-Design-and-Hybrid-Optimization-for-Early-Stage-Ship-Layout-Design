# Project status and completion gates
> v0.19 · 2026-12-07 · Research prototype; status based on verified preceding CI and implementation in this commit

## Completed / verified before this commit
- P0: initial literature and focused evidence documents; systematic full-text review, novelty verification, supervisor sign-off outstanding.
- P1–P2: reduced single-deck grid, independent validator, exhaustive oracle, CP-SAT and NSGA-II, five-case paired pilot (30 runs). Mathematical constraints only, no regulatory certification.
- P3: versioned synthetic generators, grouped splits, action labels, MRV and forward checking, sampled CP audit. v3 pilot: 48 geometry families, 96 scenarios, 480 groups, 2,589 decisions, 28 unknown; ranking and classification pilot gates passed. Difficult cases underrepresented in informative ranking.
- P4.1: actual ML models trained and validated, ridge/logistic selected; see GNN_PILOT.md for measured metrics. No holdout or real-ship performance evidence.

## Current
- P4.2: verified 36 tests and nine runs; GNN mean 69.36% vs Ridge 72.08% on synthetic development validation. No graph superiority claim.
- P5.1: 42 tests and 15 integration runs verified; all exact controls passed.
- P5.2: 228-run matched development protocol implemented; inspect Hybrid performance benchmark CI. Scientific advantage remains unproven; P5.3 depends on measured bottlenecks.

## Required work before thesis-grade evidence
| Gate | Work | Acceptance evidence |
|---|---|---|
| R1 (parallel, highest risk) | Acquire rights-cleared civilian GA plans, room schedules, real units and vessel-specific requirements; expert review | Provenance/licensing, verified real examples, frozen lineage holdout, distribution comparison |
| R2 | Upgrade toy geometry to realistic deck envelope, room dimensions/functions, actual access widths, fixed elements and engineering constraints | Expert-reviewed scenarios, independently validated geometry; no implied SOLAS/class certification |
| P5 | Shared search controller using heuristic, ridge/logistic and GNN ordering; safe fallback; no hard pruning by model | Same constraints, decoder, budgets; feasibility maintained; actual feature/inference cost and training amortization recorded |
| P6 | Fresh blinded benchmark, multiple sizes/families/seeds, statistical design and uncertainty | Paired wall-time, censored time-to-feasible, hypervolume, diversity, ablations, OOD and real-reference validation; negative results retained |
| Academic | Full-text review and closest prior-art comparison, scope and IP agreement | Supervisor-approved research question, frozen hypotheses and methods, reproducible results |

## Required work before an engineering product
- Geometry: arbitrary deck polygons and exclusions, scale/units, multi-deck allocation, vertical connectivity, realistic functional space schedules. Expand scope only with requirements and validation fixtures.
- Engineering: vessel-specific rules, weight/CG and stability interfaces where relevant, escape and fire constraints validated with qualified engineers and applicable standards. No automated class approval claim.
- Platform: canonical schema, solver adapters, job cancellation/progress, durable results, Pareto inspection, interactive scenario editing, 2D/3D visualization and Rhino import/export. Keep frontend separate from solver and validator.
- Quality: dependency lock, pinned environment, provenance, model/version registry, security review, dataset and model license controls, resource limits, reproducible tests, profiling and real-user acceptance.
- Deployment: choose local desktop/plugin or web+worker based on actual workflow and IP restrictions. Public repository must not contain confidential vessel plans; review visibility and institutional IP terms.

Product readiness and thesis readiness are separate gates. A credible master's thesis can stop at a rigorously validated single-deck learned-search contribution. A production whole-ship design platform is a substantially larger engineering undertaking. No percent-completion or delivery date is asserted.

## P5.3 update
Opt-in exact feature reuse and graph batching verified: 50 tests, 144 paired runs, fixed-branch endpoint parity. Original path remains default for protocol continuity. Adaptive model selection and retraining deferred. Real-data gate remains critical.

## P6.1 update
Pinned Gunnerus metadata inspected (5 levels, 38 entries, 17 reported areas). Non-commercial research intake added; inspect Real civilian reference audit CI for actual DXF acquisition. No verified room polygons or new training labels. See REAL_DATA_ACQUISITION.md.

## P6.2 update
P6.1 real DXF acquisition verified. Metric polygon validator and explicit CAD selection extraction implemented, plus actual drawing survey CI. No verified real deck geometry, no training admission. See METRIC_GEOMETRY.md for review gates.

## P6.2.1 update
Actual GA semantic candidate survey and local review packet implemented. No verified scale, room or deck polygons; human review and extraction remain gates. See CAD_SEMANTIC_REVIEW.md.

## P6.2.2 update
Topology reconstruction and controlled nested block expansion implemented; inspect CAD topology CI. No real view or calibration approved. P6.2 remains open pending reviewed metric deck. See CAD_TOPOLOGY.md.

## P6.2.3 update
P6.2.2 real topology CI passed. Selected Gunnerus 1-Deck (12 inventory rows, seven measured areas); source README explicitly documents mm. Local review packet and trace validator implemented. No approved crop, verified physical scale, room polygons or training admission. See DECK_REVIEW.md.

## P6.3a update
All prior CI passed. Synthetic metric-to-grid bridge and actual design preview workflow implemented; check Metric design demonstrator CI. No real-vessel geometry or certification. P6.2.3 qualified review remains open; no new AI training. See DESIGN_DEMONSTRATOR.md.

## Optimization-first decision — 2026-12-07
v0.18 design CI passed: 74 executed tests, 3 optional skips, 4 feasible demonstrations. User's DWG measurements support documented mm scale (5000 longitudinal and 9600 transverse native units); formal DXF coordinates and reviewed polygons remain outstanding. No further general CAD automation planned. P6.3 engineering constraints on synthetic metric scenarios proceed independently: explicit room program, protected zones, access width/graph and path limits as declared research assumptions, required/forbidden relations, independent validation, and feasible/infeasible controls. Real reference admission remains gated; no regulatory certification or real-vessel training claim. See DECK_REVIEW.md and DESIGN_DEMONSTRATOR.md.

## P6.3 update
Implemented declared synthetic engineering rules integrated into hybrid candidate domains and independent leaf validation; inspect engineering pilot CI. Corridor straight and grid-aligned only, contact/path proxies not real door/egress. Existing teacher and comparator extensions outstanding. Real geometry gate unchanged. See ENGINEERING_CONSTRAINTS.md.

## P6.3b update
Common engineering domains integrated in classical comparators and expert sampling. Fixed P6.3 test fixture; exact controls, five-method pilot and label certificate checks in CI. No new training or real geometry admission.

## P6.4 update
P6.3b CI passed (84 executed tests, 3 graph skips). Metric synthetic dataset generator and separate split artifacts implemented; inspect CI for measured counts and readiness. No real calibration or new training. See METRIC_DATASET.md.

## P6.4.2–P6.4.3 update
v1 verified 1140 actions and 97.7% replay agreement, ranking blocked by four near-geometry pairs. v2 36-root generator and geometry-only component splitting, four profiles, budget and CP challenges implemented; inspect Advanced metric dataset and quality gates CI. No training or real-data claim. See METRIC_DATASET_QUALITY.md.

## P6.4.4 update
Engineering-aware feature contract implemented; 44 tabular, 28 per-node and 4 per-edge fields, shared offline/online encoder, development-only hash-bound audit. New model training remains gated. External source plan updated; no new real vessel admission. See ENGINEERING_FEATURES.md and EXTERNAL_DATA_PLAN.md.

V2 dataset CI succeeded: 72 scenarios, 1645 labels, 34 geometry components, zero near cross-split pairs, both training readiness gates pass. Full engineering feature audit now pinned to its exact dataset hash; pending CI. No new training or real geometry admission.

## Full feature QA and independent reference sourcing
Previous PyG test passed, 1329 feature rows generated; final CI failed on malformed shell quote. Fixed report check, required full pinned dependencies/no skips, added batched message passing and full vector/graph parity + tensor checks. New CI pending. Eight real-vessel references catalogued; Polarstern licensed raster and Aurora technical PDF inspected via web. No new training admission. See EXTERNAL_DATA_PLAN.md and data/reference_registry.json.

## P6.5a
Full feature CI 47812204963 passed 98/98 zero skips and 1329 parity/tensor checks. New frozen-data ML and GNN development training workflow added, check actual CI before claiming completion. No real-vessel training or online performance evidence yet.

P6.5a CI succeeded: 99 tests no skips, nine neural runs, paired ranking 0.766222 vs heuristic 0.691111 family macro on development validation; GNN mean 0.669494. Artifacts verified. Online inference and matched-budget comparison pending; real reference count five acquired, ten catalogued, zero reviewed metric decks, zero real training labels. No real-world or end-to-end superiority claim.

## P6.5b
Frozen metric model adapters and shared GINE architecture implemented. Timed Pareto observer, 220 paired development runs, independent audits, 40 SVG previews, JSON/CSV. Full CI pending; no claimed improvement, no held-out or real-vessel geometry. See METRIC_BENCHMARK.md.

## P6.5b verified / P6.5c implementation
220/220 benchmark runs, 102/102 tests, 283 retained layouts, 40 previews. Pairwise highest HV at 0.5s, NSGA-II highest at 2s; GNN not competitive. P6.5c grouped ordinal training, matched pointwise and graph/MLP controls plus 230 online paired runs implemented; CI pending. No new real data or held-out access. See METRIC_BENCHMARK.md and METRIC_RANK_LEARNING.md.

## P6.5d initial implementation
Pinned Gunnerus 1-Deck reported area challenge (12 synthetic cases, 120 planned frozen-policy runs) and separate fresh v3 synthetic scaling (72 roots, 144 scenarios, up to 6912 labels, stricter gates) implemented. P6.5c full tests passed; experiments still running at time of change. No real deck polygons admitted, no new training. See REAL_CALIBRATION_SCALING.md.

## P6.5d.3
P6.5c verified 105 tests, 12 training and 230 online runs. Real-area challenge passed 108 tests and 120 runs; local and NSGA feasible 24/24, learned and handcrafted 0/24 at 0.5s. V3 learning curve gated on exact producer artifact and both readiness flags; full feature re-audit and 48 training runs implemented, pending results. No real geometry admission. See LEARNING_CURVE.md.

## P6.6 adaptive engine
Opt-in local-first, bounded AI scoring with no candidate pruning, per-state exact geometry cache, checked domain evidence and cooperative subdeadline. 408 matched development stress runs planned on generic and Gunnerus reported-area surrogates. No new training or real geometry. Full tests and benchmark pending. See ADAPTIVE_ENGINE.md.

V3 scaling verified 144 scenarios, 4839 actions and 70 components. Ranking gate failed validation informative fraction (56.79% vs 60%); classification passed. V3 joint retraining blocked. P6.6 comparison uses frozen V2 to isolate search behavior. Adaptive CI 47823195332 pending. No new performance claim.

V3.1 pre-label sampling repair and gated learning curves implemented. Old V3 failure retained, unchanged thresholds. CI pending. No new training results yet.

Real geometry source evidence gate implemented: per-feature cited line coverage, label containment and explicit independent-lineage blockers; actual pinned DXF audit CI pending. No approved real decks or actual independent real geometry benchmark. See REAL_GEOMETRY_VALIDATION.md.

## Verified evidence closure (development)
Adaptive CI 47823195332 success: 115 tests, 408 experiments, 537 audited retained layouts; both adaptive methods 24/24 feasible at .5 and 2s on area-conditioned cases, but no HV superiority over local at 2s and below NSGA-II. Real source gate CI 47824748405 success: 3 tests, 2 candidates, 0 line-supported, 0 approved decks. V3.1 generation still running; no new checkpoint. See SCIENTIFIC_EVIDENCE.md. No scientific final validation claim.

## v0.31 product-first vertical slice
Declared concept project input and shared constraint compile, early bounded diverse learned exploration + local/NSGA multi-start portfolio, strict observed Pareto archive, independently audited physical outputs and metric DXF roundtrip. 10/14 room CI examples pending. V3.1 run 47824380307 failed after 144 scenarios on missing rollout_seed for forward_diverse; metadata persistence fixed with exact replay regression and re-triggered workflow. No new model or real deck admission. See CONCEPT_PRODUCT.md.

## P0.6 — expanded concept geometry
v0.31 CI 47829523830 passed 126/126 tests, 5 audited DXF alternatives, 113 successful AI calls. v0.32 expanded network contract, 32 rooms / 6000 cells, fast exact domain enumeration and bounded lazy paths, 24/32-room synthetic CAD validation pending. Frozen V2 learned models explicitly rejected for network contract. V3.1 retry 47829523769 pending. See EXPANDED_GEOMETRY.md.

## P0.7 — Network-aware AI
P0.6 verified 132 tests and 5 actual 24/32-room CAD alternatives, classic only. New room/segment graph, network teacher, independent training and explicit model provider integrated; 135-test full gate, 9 neural fits + pairwise control and matched AI/classic CAD examples pending. No real geometry or independent superiority claim. See NETWORK_AI.md. DWG adapter deferred, DXF verified.

## P0.8 advanced optimization
V3.1 verified 5987 actions, 144 witnesses, 105/159 informative validation groups (66.04%), both quality gates PASS; learning curve running. Network P0.7 training step and full QA passed, CAD comparison pending at inspection. New opt-in Pareto neighborhood repair integrated, 40 matched CAD runs and 140-test full gate pending. No superiority/default promotion or real-vessel claim. See ADVANCED_OPTIMIZATION.md.

P0.7 and V3.1 upstream evidence closed: 135 full tests, 648 network rows and four CAD bundles; V3.1 126 full tests, 48 fits, 4 checkpoints, 4626 development feature audits. Network handcrafted accuracy .770696 > pairwise .768432 > GINE mean .679572; no-edge .679931. V3.1 MLP .735905 > pairwise .729036 > graph .639467, no-edge .726925, heuristic .638740. Neither establishes edge benefit or general superiority. P0.8 CI 47834664371 in progress, basic Python 3.10/3.12 CI passed. No independent real deck admitted.

## P0.9 design intelligence
P0.8 full 140-test gate succeeded in CI step; matched 40-run benchmark pending at inspection. Opt-in physical area accounting, relationship/path and room/zone margin reports, fixed-scale preference ranking, bounded observed candidate pool and geometry-IoU diverse shortlist implemented. Audited supplemental DXF/SVG, HTML/JSON/CSV. Original optimizer objectives, archive and model defaults unchanged. 146-test full gate and actual 24/32 room intelligent CAD reports pending. See DESIGN_INTELLIGENCE.md. No real deck admission.

P0.8 verified CI 47834664371: 140/140 zero skips, 40 runs, 100 audited CAD representatives. Classical repair HV .835015 vs AI repair .794669, NSGA .765510, legacy AI .753866, legacy classical .746734. AI repair beats NSGA 7/8 but loses to same classical repair 6/8. No learned superiority. P0.9 fixes JSON-native access coordinate serialization for intelligence roundtrip; complete gate pending.

## P1 frozen scientific validation
P0.9 complete in declared pilot scope: 146/146 tests, 50 assessed layouts, 8 shortlisted, 671 AI calls. New immutable V3.1 test/OOD inference and eight dense-root 80-run matched protocol implemented; 149-test full gate and results pending. No retraining or promotion. Real geometry remains blocked (0 reviewed decks); P1 not fully closed. See FINAL_SCIENTIFIC_VALIDATION.md.

Real source reconciliation diagnostic added, source CI pending. Frozen synthetic validation CI 47986617961 at commit d075bcb: 149-test gate (prior to separate real diagnostic test), heldout inference and 80 dense runs. No real benchmark approval. Current total defined tests 150.

## P2.1 application boundary
P1.1 heldout 1361 rows verified, pairwise highest conditional ranking on test/OOD; graph strong observed FOUND decision selection, no online superiority. Real reconciliation 2/2 geometric line coverage, zero admitted decks. P1.2 dense evaluation open at inspection. v0.37 local Studio API and functional integration client implemented, one isolated worker and audited file publication. 153 full test target, new CI pending. No public hosting or finished geometry UI. See STUDIO_ARCHITECTURE.md.

## P2.2 geometry workspace
React/TS/Tailwind + SVG editor implemented with exact metric polygon representation, coordinate/rect editing, Shapely corridor union endpoint, snap, pan/zoom/fit, undo/redo, project JSON and existing job APIs. Browser build and live CAD integration CI pending. P2.1 full integration and P1 dense runs pending at inspection. No CAD import, 3D or DWG yet. See STUDIO_GEOMETRY.md.

Verified upstream closure: P2.1 153/153 zero skips incl actual HTTP CAD job, cancellation and file integrity. P1 dense 149/149, 80/80 feasible runs, 139 audited layouts. Mean HV .714255 classical repair vs .711271 AI repair (2/2/4 root wins/ties/losses; descriptive interval includes zero). P1.1/P1.2 verified, P1.3 real vessel validation open. P2.2 same-origin watch-build only, pending frontend/browser gate. No public deployment.

P2.2 initial build verified (47988926579): five Studio API/geometry tests and TS/Vite build passed. Browser install blocked by Ubuntu 26.04 runner support; frontend workflow pinned to ubuntu-24.04, rerun pending.

## P2.3 program designer
P2.2 browser CI 47989279339 PASS, real edit/validate/CAD download; full regression 47988926640 155/155 no skips. v0.39 shared draft room and relationship editor, strict room fields, atomic rename/delete, symmetric soft/hard matrix, undo/redo and snapshot browser tests implemented. New frontend CI pending. No scientific engine changes. See STUDIO_PROGRAM.md.

P2.3 and viewport correction verified: CI 47993772839 3 browser tests passed. v0.40 P2.4/P2.5 implemented: generation preferences, actual execution details, immutable job results, metric SVG and schematic Three.js result viewer; new browser verification pending. No solver or model changes. Real vessel validation open.

v0.41 P2.6 comparison explorer implemented. v0.40 classical CI 47995014748 4/4 pass; AI CI 47995014936 locator failure before submission, explicit strategy aria label added. New comparison math/browser and AI rerun pending. No engine or checkpoint changes.

v0.42 P2.7 CAD import and optional external DWG conversion adapter implemented; actual DXF browser test and mocked DWG rejection pending. No native DWG or real ODA verification, no real-deck admission. P2.6/AI CI pending at inspection.

AI browser verified run 47998541912: 527 learned calls, 24 rooms, 1 design, HV .809731. P2.6 comparison math and results explorer passed; 47998541744 two upstream form failures (3 passed/2 failed), layout-effect reset and assertions corrected. CAD stale apply guard added. Full v0.42 reruns pending.

v0.43 P2.8 release candidate: v0.42 157/157 full Python and AI browser verified 340 calls/2 designs; classical 5/6 fixture indentation failure repaired. Health/recovery, bounded CAD inspection, model integrity install/recheck, navigation, idle polling, error boundary, portable Windows package and real CAD source probe added. New CI gates pending; no native installer or real-vessel validation.

Real source product probe 48000802702 success: 55.6 MB, 5695 entities, 217 supported candidates, INSUNITS=0; zero real admitted decks. Windows checkout long-path failure corrected, new QA pending. Actual model installer wired into AI CI; corrupt history restart handling improved.
