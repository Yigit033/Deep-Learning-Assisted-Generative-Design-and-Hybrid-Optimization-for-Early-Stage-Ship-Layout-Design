# Ship Layout Studio

**Deep learning–assisted generative design and hybrid optimization for early-stage ship layout design.**

Ship Layout Studio generates internal arrangement alternatives for a single civilian deck. You declare the deck geometry, fixed spaces, circulation and room program, and it returns several audited layouts within seconds. Every layout is checked independently and exported as an editable metric DXF and SVG drawing. It also opens existing general-arrangement (GA) drawings for structured review and bounded partition-revision drafts.

The project is both a master's thesis and the foundation of a product. This repository is the working software. The research question and the evidence behind it are in [docs/THESIS.md](docs/THESIS.md).

> **Status: v0.46 research prototype.** Local, single-user, Windows-first. It is not a class, SOLAS or flag-state compliance tool, and its output is a concept drawing, not a production drawing. One real vessel deck has been re-planned from its published drawing as a research retrodiction ([results](docs/thesis/RETRODICTION.md)); no deck has been validated for engineering use. See [Limitations](#limitations).

## What it does

| | |
|---|---|
| **Concept generation** | A versioned JSON project (deck polygon with holes, fixed exclusions, corridor network, zones, room program, weighted relations, hard adjacency rules) goes in. A Pareto set of feasible layouts comes out, with phase timings, physical metrics and a SHA-256 manifest. |
| **Hybrid search** | The default `robust` strategy runs fast constructive search, falls back to an exact CP-SAT packing solver when the programme is tightly packed, then improves with NSGA-II and Pareto destroy-and-repair. All phases share one strictly timed archive. Optional learned rankers (pairwise linear and GINE graph network) reorder candidates but never prune them. |
| **Design intelligence** | Post-search assessment: residual usable area, relationship path costs, zone use and room margins. Includes preference-weighted re-ranking and a geometrically diverse shortlist. |
| **Rooms that follow the deck** | Rooms can be grid rectangles clipped by a curved hull and fixed spaces, with a maximum area and a minimum fill per room. The search decides on exact cell shares, and an independent audit re-checks every clipped room on its polygon. |
| **Deck takeoff** | Opens an existing GA, detects each room's outline from the walls with one click, and turns a traced deck (rooms, corridors, fixed spaces, access) into a concept project whose rooms follow the deck. An approximation report states traced against printed areas, area lost to the grid and how full the program is. |
| **CAD in and out** | DXF import with explicit role mapping. Optional DWG import and export through a locally installed ODA File Converter. Every exported DXF is re-opened and compared with its source coordinates before it is published. |
| **Studio** | A local browser application with a geometry editor, room program and relationship matrix, job control, 2D and schematic 3D result viewers, Pareto comparison, and existing-GA review. |

A 24-room deck with a crossing corridor network (2,688 grid cells) yields its first feasible layout in about 0.5 s. Programmes that fill every bay completely (24 heterogeneous rooms, any room in any bay) are solved in about 4 s; randomised search alone finds nothing on those within its budget.

## Quick start (Windows)

**Release package:** unzip `Ship-Layout-Studio-<version>-Windows.zip` and double-click `Start-Studio.cmd`. It carries its own Python runtime and every dependency, so it needs no Python, Node, pip or internet access. Studio opens at http://127.0.0.1:8765/studio/.

**From a checkout:** you need Python 3.12. Node 22 is only required to rebuild the frontend.

```bat
Start-Studio.cmd -Setup        :: first run: creates .venv and installs locked dependencies
Start-Studio.cmd               :: later runs
```

Options, AI model installation, DWG conversion, workspace and log locations, and troubleshooting are covered in the [Studio guide](docs/STUDIO.md).

## Engine without the UI

```bash
python -m pip install -r requirements-optimization.txt -r requirements-real-data.txt -c constraints.txt
python -m ship_layout.concept_project examples/concept_project_24_network.json \
    --output results/c24 --seconds 10
```

The output directory holds `report.json`, `alternatives.csv`, one DXF and one SVG per design, `project.json` and `manifest.json`. Add `--preferences examples/design_preferences.json` for the design-intelligence report. Add `--models <dir> --trusted-models` to use the frozen learned rankers. Omitting them runs the classical search only.

## Development

```bash
python -m venv .venv && .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-gnn.txt -r requirements-real-data.txt -c constraints.txt
python -m unittest discover -s tests              # full suite; CI fails on any skip
cd frontend && npm ci && npm run build && npx playwright test
```

Build the release package with `python scripts/package_studio.py --output dist/studio.zip --runtime` (add `--with-ai` for the AI edition) and check it with `python scripts/smoke_studio.py --root <unpacked dir>`. Python 3.10 and 3.12 are tested. `constraints.txt` and `frontend/package-lock.json` lock every transitive dependency, so CI and the launcher install the same versions. Architecture and module boundaries are described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Repository layout

```
ship_layout/     engine, learned-ranking inference, CAD adapters, Studio service
frontend/        React 19 + TypeScript + Tailwind Studio UI, Playwright browser tests
tests/           unittest suite, including the product/research architecture boundary
examples/        declared synthetic concept projects and preference presets
scripts/         Windows launcher and portable packager
docs/            architecture, Studio guide, thesis, reproducibility, project history
```

## Documentation

- [Studio guide](docs/STUDIO.md): install, run, workspaces, logs, AI models, DWG, troubleshooting
- [Architecture](docs/ARCHITECTURE.md): layers, search portfolio, enforced product boundary, service security model
- [Thesis](docs/THESIS.md): research question, verified results including negative ones, planned experiments
- [Reproducibility](docs/REPRODUCIBILITY.md): locked dependencies, CI gates, archived evidence, re-running past experiments
- [Changelog](CHANGELOG.md) and the [project history](docs/history/README.md) (milestone notes v0.1–v0.43)

## Limitations

- Single deck on a finite grid. Rooms are grid rectangles, optionally clipped by the hull and fixed spaces; free-form room shapes are not generated. There is no multi-deck synthesis, hull form, stability, structure, fire zoning, weight or HVAC analysis.
- Up to 64 rooms and 28,000 grid cells per deck. With each room's zone declared, 60 rooms solve within 20 s. Without zones, tight programmes above about 48 rooms may find nothing within the budget ([capacity study](docs/thesis/CAPACITY.md)).
- Only two optimization objectives are used: weighted access distance and bounding-box gap. Design-intelligence criteria are applied after the search.
- No feasible result within the budget does **not** prove the problem infeasible.
- Learned guidance is experimental. It helps randomised construction only on hard, densely packed programmes and hurts on easy ones (see [Thesis](docs/THESIS.md)), so classical search is the default.
- Deck takeoff traces rooms of any shape. The solver places rectangles clipped by the deck, so a traced room keeps its area only if a clipped rectangle can reproduce it. Doors need a full grid edge on the corridor. The arrangement is re-planned inside the traced envelope only.
- Learned rankers are trained on whole rectangles and are not used when rooms follow the deck.
- CAD import accepts closed planar `LWPOLYLINE` and `POINT` entities for concept mapping. Existing-GA review covers bounded planar linework. Real DWG conversion depends on the user's licensed converter.
- Local use only: never expose the service to a network.

## Data and licensing

No proprietary, third-party or unlicensed drawings are committed to this repository. Restricted source-derived reports stay outside it. All rights reserved: no open-source license has been granted at this stage. Contact the author about evaluation, research or commercial use.
