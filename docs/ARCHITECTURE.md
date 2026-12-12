# Architecture

```
            ┌──────────── frontend/ (React 19, TypeScript, Tailwind, Three.js) ────────────┐
            │ geometry editor · program matrix · jobs · 2D/3D results · GA review · takeoff │
            └───────────────────────────────┬──────────────────────────────────────────────┘
                                            │ same-origin HTTP, loopback only
┌───────────────────────────────────────────┴───────────────────────────────────────────┐
│ studio_service   API, job supervisor, workspace lock, service log                       │
│   ├─ subprocess: concept_project     (one job at a time, watchdog, verified bundle)     │
│   ├─ subprocess: cad_import / gap_review   (bounded CAD parsing, 40/60 s)               │
│   └─ subprocess: ODA File Converter  (optional, user-installed)                         │
└───────────────────────────────────────────┬───────────────────────────────────────────┘
                                            │
   concept_project ─ compile project ─▶ portfolio search ─▶ independent audit ─▶ concept_export
                                         │                                       (DXF/SVG + roundtrip)
         classical: search · advanced (CP-SAT, NSGA-II) · neighborhood (Pareto repair) · hybrid
         learned (optional, inference only): metric_rankers · network_rankers ─ frozen_models
         contract: model · validator · metrics · engineering · circulation_network · metric_geometry
```

## Layers

| Layer | Modules | Responsibility |
|---|---|---|
| **Contract** | `model`, `validator`, `metrics`, `engineering`, `metric_geometry`, `metric_bridge`, `circulation_network` | Strict integer-grid scenario contract and exact objective evaluation. The validator is independent of every generator. Metric geometry is conservatively discretized, and the corridor network is checked for exact union and full-width joins. |
| **Classical search** | `search`, `advanced`, `packing`, `neighborhood`, `hybrid`, `adaptive_policy` | Reference enumeration for tiny cases, CP-SAT and NSGA-II comparators, exact CP-SAT feasibility packing over room rectangles, bounded Pareto destroy-and-repair, and a shared exact-search controller with interchangeable soft-ordering policies. |
| **Learned guidance** | `tabular_features`, `engineering_features`, `network_features`, `metric_rankers`, `metric_graph_model`, `network_rankers`, `network_model`, `frozen_models`, `learning_data`, `expert` | Outcome-free features, hash-pinned frozen checkpoints and `weights_only` loading. Models only reorder candidates under a per-call time limit; when a call expires, ordering falls back to classical. They never prune or validate. |
| **Concept pipeline** | `concept_project`, `concept_export`, `design_intelligence` | Versioned project input, time-sliced multi-start portfolio over one strictly timed Pareto archive, audit, assessment, diverse shortlist, and staged atomic publication with a SHA-256 manifest. |
| **CAD** | `cad_import`, `cad_convert`, `cad_linework`, `cad_text`, `gap_*`, `takeoff`, `raster_review` | Conservative DXF extraction, optional ODA conversion with roundtrip parity, linework face reconstruction, text evidence, existing-GA review with conditional partition drafts, and deck takeoff from a reviewed drawing to a concept project. |
| **Application** | `studio_service`, `studio_models`, `workspace_lock` | Local HTTP service, job supervision, verified model installer, crash-safe workspace ownership. |
| **Research** | `dataset*`, `metric_dataset*`, `metric_training`, `metric_rank_learning`, `network_data`, `network_training`, `ml_baseline`, `graph_learning`, `final_validation`, `engineering_comparison`, `engineering_feature_audit`, `rankers` | Data generation, training and frozen evaluation for the thesis. Never imported by the product. |

## The product boundary is enforced

[`tests/test_architecture_boundary.py`](../tests/test_architecture_boundary.py) walks every import reachable from the product entry points: `studio_service`, `concept_project`, the CAD workers launched by name, and the model installer. It covers module-level imports, function-level imports, and modules started as subprocesses. The test fails if anything outside an explicit allowlist is reachable. A second test fails on stale allowlist entries. Adding a product dependency on a dataset generator, trainer or experiment therefore fails CI before it can reach a customer package. Grow the allowlist deliberately, never to silence a failure.

## Concept job lifecycle

1. `POST /api/v1/jobs`. The request is strictly validated (exact keys, budget 1–120 s, the engine's own compile step) and written as an immutable snapshot (`request.json`, `project.json`, `status.json`).
2. A supervisor thread runs `python -m ship_layout.concept_project` in a subprocess with single-threaded BLAS. A watchdog kills it at budget + 180 s, and cancellation terminates it with kill escalation.
3. The worker publishes its bundle atomically. The service then re-verifies every manifest digest, provenance (project hash, strategy, AI admission), the engineering audit and the DXF roundtrip of every design before it marks the job `SUCCEEDED`.
4. Downloads serve only manifest-listed files of succeeded jobs and re-hash them on every request.

States are `QUEUED`, `RUNNING`, `CANCELLING`, `SUCCEEDED`, `FAILED`, `CANCELLED` and `INTERRUPTED`. Jobs that were still active when a previous process died are marked `INTERRUPTED` at start-up.

## Search portfolio

| Strategy | Phases (share of the search budget) |
|---|---|
| `robust` (default) | exact packing up to 50% (stops after three feasible designs, typically well under a second) → constructive 10% (local search, or pairwise ranking with models) → NSGA-II 10% → Pareto repair 30%. Without a corridor network: packing 50%, constructive 20%, NSGA-II 30% |
| `legacy`, classical | local 25%, NSGA-II 75% |
| `legacy`, with models | local 20%, pairwise 25%, GNN 25%, NSGA-II 30% |
| `repair` (network projects) | local 20%, NSGA-II 40%, Pareto destroy-and-repair 40%; with models, repair alternates pairwise and GNN ordering |
| `blocks` (experimental, CLI and API only) | block decomposition 30% → exact packing 20% (only if the decomposition found nothing and proved nothing) → then as `robust` |

Each phase starts from a fresh state and seed and writes to one shared archive with a strict deadline; time a phase leaves unused flows to the next. Compile, imports (including the first CP-SAT import), model load, audit and export are timed separately and are not part of the budget.

**Exact packing** (`packing.py`). The full CP model in `advanced` branches on every (rectangle, door) pair. Doors only affect the objective and the maximum-path filter, so the packing phase collapses each room to its admissible rectangles, solves pure feasibility (no-overlap plus required and forbidden adjacency) with CP-SAT, assigns doors by coordinate descent on the weighted path objective, and repeats with a no-good cut for up to three structurally different seeds. Every layout passes the independent validator and the full engineering audit before it is reported. `legacy`, `repair` and `nsga2` are kept byte-for-byte so frozen thesis evaluations stay reproducible.

**Block decomposition** (`decompose.py`, strategy `blocks`). Corridors and fixed spaces split the deck into blocks (4-connected components of the cells rooms may use). Rooms in different blocks can neither overlap nor touch, so given a room-to-block assignment the problem separates exactly. A CP-SAT master assigns rooms to blocks under cell and corridor-frontage relaxations. Each block is packed separately, and proven-infeasible block contents are shrunk and cut from the master; with only proven cuts, an infeasible master proves the programme infeasible. In the frozen [blocks study](thesis/BLOCKS.md) it beat `robust` only on decks whose rooms fill their bay depth with some slack, and lost overall (15 against 21 feasible runs of 32). It therefore stays experimental and is not offered in Studio.

## Rooms that follow the deck

`concept-project-v3` (rule contract `metric-engineering-v2`) keeps the search on the grid but lets a room keep only the free part of its rectangle. Free deck is the outline minus fixed spaces and holes.

- **Compile** (`metric_bridge.compile_design(..., hull=True)`). Each cell gets its exact free share. Each cell side gets the length that the free pieces of its two cells share, as a fraction of the side. Fixed spaces and holes become islands, and a rectangle may not surround one. Cells that the corridor cuts only partly stay blocked. So do cut cells whose free part is not one piece. The result is a `Hull` on the scenario (`model.py`).
- **Search and validator.** `search.hull_domain` admits a rectangle if four conditions hold. Its area (an `fsum` of cell shares) lies within the room's minimum and maximum. It has no void cells that disconnect it. It surrounds no island. Its fill, the share of the rectangle that is free deck, meets the room's minimum. Two rooms touch only through a side with a positive shared length. A door needs a full side on the corridor. The validator applies the same rules independently, and uncut rectangles take the old fast path.
- **Audit** (`validate_metric`, `engineering.validate`). Each placed room is clipped again with shapely and must be one polygon without holes. Its area, door length, fill and zone are checked on that polygon, and the wall it shares with each neighbour is reported. `areal()` keeps only the 2D part of every overlay, so a zero-width sliver along a shared edge never changes a result.
- **Scope.** Exact packing, constructive search, NSGA-II and repair all work on v3. The learned rankers were trained on whole rectangles and are refused for v3. DXF and SVG exports draw the clipped outlines.

`tests/test_hull.py` checks the grid decisions against a brute-force continuous computation on a curved deck with holes and fixed spaces.

## Deck takeoff

[`takeoff.py`](../ship_layout/takeoff.py) is the bridge from an existing drawing to the solver. Its input is a `deck-takeoff-v1` document in native drawing units: outline, corridor rectangles, fixed spaces, room outlines with optional printed areas and `part_of`, access points, scale and settings. Its output is a `concept-project-v3`, in which rooms follow the deck, plus an approximation report.

- **Room proposal** (`propose_room`). Parallel rays from the click in four directions give a wall rectangle; each side is the median first hit, so one door opening does not move it, and the share of agreeing rays is its support. The outline then follows the walls. Each wall segment is buffered by half a door width (vectorised, then unioned), the free component containing the click is taken, grown back and closed to fill door notches, and it is clipped to the rectangle on well-supported sides. A leak guard falls back to the rectangle when the region escapes through a gap. Arcs, circles, ellipses and block inserts no larger than 1.5 door widths are door and fitting symbols and are ignored.
- **Project build** (`build_project`). It validates the schema strictly and checks the drawing hash against the server's own review. The working region is the traced bounds plus one cell, clipped to the outline. Traced spaces may share walls but never overlap. Corridors are snapped outward to the grid, so the corridor absorbs its walls, and thin overlaps created by snapping are trimmed so the rectangles abut. The envelope is the closing of rooms and corridors by the wall gap, minus circulation and fixed spaces; everything else becomes an exclusion. Each top-level room gets `traced area × (1 − tolerance)` as its minimum and `max(minimum × (1 + slack), smallest shape)` as its maximum. It gets the admissible rectangles near its traced proportions, plus larger rectangles that only fit when the hull clips them, if the envelope has slanted edges. Every room takes the takeoff's `min_fill` (default 0.7). The report warns for each room whose traced shape fills less of its bounding rectangle than that. Relations are the as-built neighbours. The engine's own `compile_project` is the final check.
- **Exact grids only.** The grid must be 1, 0.5, 0.25, 0.125 or 0.0625 m, both here and in `/api/v1/validate`. Cell edges are then exact in binary floating point, so the solver's cells and the independent validator's continuous geometry agree to the bit. With 0.15 m they differ by about 1e-16 m, and the audit correctly stops the run.
- **Scans** ([`raster_review.py`](../ship_layout/raster_review.py)). A PNG, JPEG or TIFF sheet is reviewed in the same isolated worker as a DXF. Its magic bytes must match the declared format. The working image is the source reduced by block minimum to at most 8,192 px, so thin lines survive, and Otsu's threshold separates ink. The browser receives only a preview, and the server keeps the ink mask in its review snapshot. Native units are working pixels with y up. Click proposals cast band rays against structural ink (networks of at least 6 m), `snap_rect` moves each side of a dragged box to the inner face of a supported wall, and traced polygons are taken as drawn. The scan has no source vertices, so the vertex check is skipped. The proposal schema is the DXF one, so `build_project` is unchanged.
- **Service.** `POST /api/v1/cad/takeoff/propose`, `/api/v1/cad/takeoff/snap` (scans only, `409 SNAP_UNSUPPORTED` on a DXF) and `/api/v1/cad/takeoff/project` work only against the server's current review snapshot (`409 REVIEW_EXPIRED` otherwise). They share the CAD slot with inspection, and they return `422 TAKEOFF_INVALID` with a designer-facing reason.

## Service security model

- Binds `127.0.0.1` only. The `Host` header must equal the exact loopback authority, and foreign `Origin` headers are rejected. No CORS headers are sent.
- A per-process random session token is required on every state-changing request, compared in constant time.
- JSON bodies are capped at 512 KiB, duplicate keys and non-finite numbers are rejected, and uploads are size-capped and parsed only in subprocesses with timeouts.
- Executable paths (models, ODA) come only from the command line, never from the browser. Model checkpoints are digest-pinned and loaded with `weights_only`.
- On rejected uploads, unread request bodies are drained before responding, so clients receive a JSON error instead of a connection reset.

## Operations

- **Workspace ownership.** An OS file lock (`msvcrt.locking` / `fcntl.flock`) on `.studio.lock` is held for the process lifetime and released by the kernel on any exit. See [`workspace_lock.py`](../ship_layout/workspace_lock.py).
- **Logging.** `logs/studio.log` (rotating, 2 MiB × 5) records lifecycle events, request lines, worker and converter failures with stderr tails, and unhandled tracebacks. It never records bodies, drawings or tokens.
- **Distribution.** `scripts/package_studio.py --runtime` bundles the official embeddable CPython 3.12.10 (SHA-256 pinned) with every dependency preinstalled from the lock; its `._pth` file isolates it from any other Python on the machine. `scripts/smoke_studio.py` is the release acceptance test: it starts the packaged service and runs a real job through the HTTP API down to a DXF download.
- **Dependencies.** Direct pins live in `requirements-*.txt`. The full transitive lock for Python 3.10–3.12 on all platforms is `constraints.txt`, and the frontend lock is `frontend/package-lock.json`.
