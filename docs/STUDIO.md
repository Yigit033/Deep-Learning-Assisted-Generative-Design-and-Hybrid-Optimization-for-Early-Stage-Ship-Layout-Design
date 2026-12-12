# Studio guide

Studio is a local, single-user browser application. A Python service bound to `127.0.0.1` runs the concept engine and CAD workers in isolated subprocesses. The browser UI is served from the same address. Nothing is uploaded anywhere.

## Requirements

- Windows 10 or 11. The release package includes its own Python runtime. A source checkout needs **Python 3.12** (the `py` launcher creates the environment).
- Node 22, only if you rebuild the frontend (`-Build`) or work from a checkout without `frontend/dist`. Release packages include the prebuilt frontend.
- Optional: CPU PyTorch 2.6.0 and the frozen model bundle, for experimental AI guidance.
- Optional: a licensed, locally installed [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter), for DWG files.

## Install and start

**Release package:** unzip it anywhere and double-click `Start-Studio.cmd`. The bundled runtime (`runtime\`) already contains every dependency, so `-Setup` is not needed. The AI edition additionally contains CPU PyTorch; the classical edition refuses `-Models` with a clear message.

**Source checkout:**

```bat
Start-Studio.cmd -Setup                 :: create .venv, install locked classical dependencies
Start-Studio.cmd                        :: start; the browser opens once the service reports healthy
```

| Option | Effect |
|---|---|
| `-Setup` | Creates `.venv` with Python 3.12 if missing and installs the dependencies pinned by `constraints.txt`. With `-Models`, it also installs CPU torch and the GNN dependencies. |
| `-Models <dir>` | Enables experimental AI guidance from a verified model directory, normally `results/network-learning`. |
| `-OdaExe <path>` | Enables DWG import through the given ODA File Converter executable. |
| `-Workspace <dir>` | Sets where jobs and logs are stored. The default is `results/studio`. |
| `-Port <n>` | Sets the loopback port. The default is 8765. |
| `-Build` | Rebuilds the frontend with `npm ci && npm run build`. |
| `-NoBrowser` | Starts the service without opening a browser. |
| `-Python <exe>` | Uses an existing interpreter instead of the bundled runtime or `.venv`. |

Stop Studio with Ctrl+C or by closing its window. Closing the window kills the process without cleanup; the next start recovers by itself (see [Workspace](#workspace-and-logs)).

Without the launcher, use `python -m ship_layout.studio_service --workspace results/studio --port 8765 [--network-models DIR] [--oda-exe PATH]`.

## Working in Studio

**Concept design**

1. **Geometry.** Edit the deck outline, corridor segments, fixed exclusions, zones and access points on a metric SVG canvas. Undo and redo are available. Projects can be imported and exported as JSON, and the templates in `examples/` are a starting point.
2. **Program.** Define rooms with minimum area, allowed rectangular shapes, zone, minimum side, wall contact and maximum corridor path. For network projects, **Room shape** in the sidebar chooses between whole **Rectangles** and rooms that **Follow the deck**. With the second, each rectangle is clipped by the hull and fixed spaces, and two further fields appear for every room:
   - **Maximum area.** Defaults to 30% above the minimum, and never below the largest rectangle.
   - **Minimum fill.** The least share of the rectangle that must remain after clipping, from 0.3 to 1. Defaults to 0.7.

   The experimental AI ranker stays off for these projects. Relations go in a symmetric matrix: distance weight plus required or forbidden adjacency.
3. **Generate.** Choose the search budget (1–120 s), seed, strategy and preference weights. **Robust** (default) adds an exact packing solver for tightly packed programmes; `legacy`, `repair` and `nsga2` remain available and unchanged. One job runs at a time and can be cancelled.
4. **Results.** Every published alternative is shown from the job's verified bundle, never from the current draft. The 2D view shows exact metric geometry. A room the deck cuts is drawn as its audited clipped outline, and when it is selected, its grid rectangle is dashed. Rooms the deck does not cut stay whole rectangles. The inspector gives its real area and fill. The 3D view is a schematic extrusion. A Pareto explorer, same-scale comparison and preference re-ranking are available, and DXF and SVG downloads are hash-checked.

Validation in the browser is advisory. The Python engine re-validates every submission, and every returned layout passes an independent audit before it is published.

**Existing GA review.** Open a DXF (or a DWG, with `-OdaExe`) of up to 64 MiB, or a scanned sheet (PNG, JPEG or TIFF). Studio parses it in an isolated subprocess and shows the linework with layer and elevation filters, candidate faces, text evidence and measurement. You can annotate rooms, protect source lines, record conditional numeric rules and draft bounded two- or three-room partition shifts, each with an export overlay. Everything here is a review aid. None of it is an engineering approval, and none of it feeds the concept solver.

**Deck takeoff: existing GA → new concept project.** The takeoff strip under the drawing turns one traced deck into a concept project the solver can re-plan.

1. Declare the working scale (metres per drawing unit) in the review inspector, and hide furniture, text and dimension layers: room detection reads the visible layers only.
2. **Room:** click inside a room. Studio detects its outline from the surrounding walls. Door openings and door symbols (arcs, small blocks) are bridged, and curved walls are followed. The proposal shows the area, the weakest wall support and the printed area inside it, if the drawing states one. Name it and accept it, or discard it. **Add selected face as room** takes a reviewed face instead.
3. **Corridor** and **Fixed space:** drag rectangles: corridors wall face to wall face, fixed spaces over stairs, lifts, shafts and machinery. **Access:** click where circulation enters the deck. **Outline:** drag the deck outline, or use the review region or a selected face.
4. En-suite parts (a WC inside a cabin) can be marked *Part of* their room; they are merged into one program entry.
5. Set the grid (1, 0.5, 0.25, 0.125 or 0.0625 m), the area tolerance and, under *Room shape limits*, the minimum fill. Then **Build concept project**. The server re-reads its own copy of the reviewed drawing, checks the takeoff's drawing hash, snaps corridors outward to the grid, absorbs wall strips between traced spaces, makes everything else on the deck an exclusion and takes room relations from the as-built neighbours.
6. Read the approximation report: traced against printed areas, traced vertices that lie on source vertices, area lost to grid cells cut by curved or skewed lines, and how much of the usable grid the program fills. Then **Open in concept editor**. The project opens with a provenance banner, and you validate and generate as usual.

Rooms follow the deck: each is a grid rectangle clipped by the hull and fixed spaces, and its area is what remains. Corridor snapping and grid-aligned partitions still cost some area, so start with a tolerance of about 0.05. The report shows each room's as-built fill, the share of its bounding rectangle that it fills. A room whose as-built fill is below the minimum fill must become more rectangular, and it may then need a larger tolerance. On the Gunnerus retrodiction, lowering the minimum fill from 0.7 to 0.55 cut the tolerance needed from 0.20 to 0.05. If the rooms do not fit, the error names the smallest tolerance that would. **Download takeoff** saves the tracing and its report for review, and **Restore takeoff** reloads it on the same drawing (the SHA-256 must match). The result is a concept study of the traced deck. It is not an approved arrangement: walls, doors, fire, escape, stability and class rules are not evaluated.

Scanned sheets work the same way. Studio shows the scan under the tracing, in working pixels, and nothing on it is recognised automatically. Pick the printed **Drawing scale** (1:48 is 1/4" = 1'-0"); it needs the scan's dpi, otherwise type metres per pixel. Furniture drawn against a wall can stop a click proposal short, so the takeoff adds two tools:

- **Room box:** drag roughly over a room; each side snaps to the inner face of the nearest well-supported wall within 0.3 m and the card gives the wall support of the weakest side.
- **Room trace** and **Outline trace:** click the corners; close on the first corner, double-click or press Enter. Backspace removes the last corner, Escape clears.

Every room, however drawn, is named and accepted in its card (Enter accepts). **Download takeoff** also records how long the tracing took (active time, pauses over two minutes left out) and how many rooms came from each tool, for the corpus pilot ([DECK_CORPUS.md](thesis/DECK_CORPUS.md)).

## AI models (optional, experimental)

AI guidance uses frozen, hash-pinned checkpoints that this project produced. Classical search is the default and remains the strongest measured control, so treat AI mode as experimental.

```bat
Start-Studio.cmd -Setup -Models results\network-learning
.venv\Scripts\python -m ship_layout.studio_models network-learning-development.zip --destination results\network-learning
Start-Studio.cmd -Models results\network-learning
```

The installer refuses an existing destination. It extracts only allowlisted files and verifies all four checkpoint digests and the training schema. Studio verifies the digests again at start-up and before every AI job.

## DWG

Studio never bundles or emulates a DWG library. With `-OdaExe`, an uploaded DWG is converted to DXF in a temporary directory with a timeout, and the converted copy is discarded after inspection. Command-line conversion of generated designs:

```bash
python -m ship_layout.cad_convert export design-001.dxf design-001.dwg --oda-exe "C:/path/ODAFileConverter.exe"
```

An export is accepted only if converting it back to DXF reproduces the generated rings, text and access marks.

## Workspace and logs

```
results/studio/
  .studio.lock          ownership lock (held by the running process)
  logs/studio.log       service log, rotated at 2 MiB, 5 files kept
  <job-id>/             request.json, project.json, status.json, worker.log, bundle/
```

- **One Studio per workspace.** A second instance on the same workspace stops with *"Workspace … is in use by Studio process N"*. Close that window or pass a different `-Workspace`.
- **Crash-safe.** The operating system holds the lock and releases it when the process dies, even if the window was closed or the process killed. A leftover `.studio.lock` file never blocks start-up, so never delete it by hand while Studio runs. Jobs that were running are marked `INTERRUPTED` on the next start.
- **What is logged.** `studio.log` records start and stop, request lines with status and size, job result-validation failures, CAD and DWG worker failures with their stderr tail, and full tracebacks for unexpected server errors. Request bodies, uploaded drawings and the session token are never logged. Each job's own solver output is in `<job-id>/worker.log`.

## Limits

| Item | Limit |
|---|---|
| Concept project | 20 rooms and 2,500 cells (v1); 64 rooms and 28,000 cells for corridor-network projects. Measured in the [capacity study](thesis/CAPACITY.md): with each room's zone declared, 60 rooms on 27,648 cells give a first design within 20 s; without zones, the search may find nothing within its budget above about 48 rooms |
| Search budget | 1–120 s of search. Compile, model loading and export are not counted. The job watchdog allows budget + 180 s |
| Request body | 512 KiB of strict JSON. Duplicate keys and non-finite numbers are rejected |
| CAD upload | 64 MiB. Inspection 40 s, existing-GA review 60 s. 200k entities and 600 candidates |
| Scanned sheet | PNG, JPEG or TIFF, 64 MiB and 400 M pixels. Reviewed at up to 8,192 px on the longest side; review 120 s |
| Deck takeoff | Up to 192 traced rooms (64 after en-suite merging), 64 corridor rectangles, 400 fixed spaces, 16 access points. Grid 1, 0.5, 0.25, 0.125 or 0.0625 m. Rooms are detected within 30 m of the click |
| Downloads | Only files listed in a succeeded job's manifest, hash-checked on every request, up to 32 MiB |

## Security model

The service binds to loopback only. It rejects requests whose `Host` is not the exact loopback authority and requests from a foreign `Origin`, sends no CORS headers, and requires a per-session token on every state-changing request. It is designed for one trusted local user. **Do not expose it to a network** (no port forwarding, reverse proxy or `0.0.0.0` bind).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Workspace … is in use by Studio process N` | Another Studio is using this workspace. Close it or use `-Workspace`. |
| `Python environment missing` | Run `Start-Studio.cmd -Setup`. |
| Browser shows the legacy page or no assets | The frontend is not built. Run `Start-Studio.cmd -Build`, which needs Node 22. |
| Port already in use | Use `-Port 8770` or stop the other program. |
| AI switch disabled | Start with `-Models <dir>`. If it says the models changed, reinstall the verified bundle. |
| `DWG_CONVERSION` or `CAD_INSPECTION_FAILED` | See `logs/studio.log` for the converter or worker stderr, or export DXF from your CAD tool instead. |
