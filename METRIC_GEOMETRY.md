# P6.2 — Metric geometry foundation and CAD survey
> v0.14 · civilian academic research; partial geometry gate

P6.1 verified the actual 55,598,021-byte DXF at pinned revision, 5,695 top-level entities, 34 layers, 196 blocks, 2 layouts, INSUNITS=0. Metadata is an index of one GA drawing, not a verified room inventory.

## Implemented
- Metric frame from at least two distinct, nonparallel known source spans. Median metres/native unit; maximum relative disagreement 0.5% by default (engineering pilot choice, not class requirement). Local origin and x-axis selected explicitly. References require source labels, not assumed overall length.
- Explicit closed top-level 2D polyline selection by handle; flatten curves at 2 mm nominal chord tolerance, validate planarity, transform to metres. Reject open, unsupported or nested entities. No automatic identification of rooms. Open linework, nested blocks and drawing view segmentation remain future work.
- Canonical single-deck polygon schema with holes, spaces, circulation and exclusions, source references. Shapely validity, containment, overlap and observed-area deviation diagnostics. No silent polygon repair. Observed area mismatch above 5% flags review, not a regulatory threshold. No access width/topology, mass, stability or statutory compliance inferred.
- Real CAD survey counts eligible primitives and dimension types without exporting raw geometry or handles. Counts are not rooms. Local extraction writes unreviewed geometry outside Git; CI only publishes aggregate survey.

## Run
```bash
python -m pip install -r requirements-real-data.txt
python -m unittest discover -s tests -v
python -m ship_layout.cad_geometry --academic-noncommercial
```
To extract locally, supply --selection path/to/local-selection.json. Selection keys: revision, git_blob (from real_sources.py), deck_id, anchors (start/end native XY, length_m, source_ref), origin, axis_point, boundary (id, shell_handle, optional hole_handles), spaces/circulation/exclusions (lists of same feature records, optional observed_area_m2). Identify handles and actual dimension references in a CAD viewer first. No real selection manifest is claimed or committed. The extraction result is always unreviewed and training_eligible=false, even when numerical tests pass. License remains CC BY-NC 4.0; no commercial authorization. Keep source and derived geometry local.

## Gate
P6.2 software foundation and real CAD survey can pass CI independently of semantic extraction. Complete P6.2 only after selecting one civilian accommodation/service deck, verifying two actual dimension references, recording coordinate frame, selecting/reconstructing boundary and area polygons, checking area conventions and obtaining qualified human review. A reviewer must resolve missing geometry and fixed/circulation zones. No solver integration yet; the existing grid remains unchanged. P6.3 engineering constraint and solver mapping follow only after the geometry gate. Additional independent vessel lineages and licensing remain outstanding.
