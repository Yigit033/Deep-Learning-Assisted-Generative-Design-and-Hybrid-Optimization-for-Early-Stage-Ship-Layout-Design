# P6.2.1 — CAD semantic candidate review
> v0.15 · civilian non-commercial research; no automatic engineering admission

The real GA is a drawing sheet, not a room database. The source's derived 2020 vessel.js examples are approximate and not dimension references. This stage uses only the pinned GA DXF and its metadata. It does not extract a verified deck plan.

## Implemented
- Read top-level TEXT/MTEXT, exact normalized metadata names, explicit area labels and deck-title aliases. Insertion points are approximate; duplicate labels preserve all possible metadata rows.
- Read 16 dimension entities; only explicit unit-bearing text with a matching planar measured span is an anchor *candidate*. Unitless numeric overrides and generated measurements cannot certify a physical unit. No automatic assumption of millimetres.
- Validate and flatten closed planar 2D polyline candidates in native units at relative tolerance 0.0002 of entity span. No silent repair. Use a spatial index to find polygons covering label insertion points, excluding mismatched elevations. For explicit area labels, report scale hypotheses 0.001, 0.01 and 1 m/native unit with at most 10% area error; this is an exploratory diagnostic, not calibration. No automatic room selection or deck segmentation.
- Generate a local JSON review packet with source handles and evidence and a local SVG candidate overlay (not a full drawing rendering). Green polygons have at least one area-consistent scale hypothesis; other candidates are gray. Orange dots represent candidate labels. Raw geometry and review files remain outside Git and are not uploaded to CI. Only aggregate report is published.
- Tests cover strict unit parsing, explicit versus unitless dimensions, degenerate polygons, source labels and no automatic approval.

## Run on your machine
```bash
python -m pip install -r requirements-real-data.txt
python -m ship_layout.cad_semantics --academic-noncommercial
```
Open data/processed/gunnerus-semantics/review.local.svg in a browser and review.local.json in a text editor. In the original DXF, inspect two independent nonparallel physical dimensions on the same view; identify the deck boundary, room outlines, circulation and exclusions. Use the source handles and actual dimension references to construct the selection manifest described in METRIC_GEOMETRY.md. Then execute cad_geometry with --selection. Open linework and nested blocks need further tooling or analyst reconstruction. Do not mark a candidate as a real room based on point containment or area agreement alone.

## Remaining gate
A numerical candidate report is not a verified engineering layout. Require a qualified reviewer to confirm scale, view segmentation, boundary, room semantics and circulation before integrating real geometry with the optimizer. No training data admitted, no commercial rights granted. Independent vessel lineages still required. If the drawing lacks closed room boundaries, next implement local linework reconstruction and review rather than fabricate polygons.
