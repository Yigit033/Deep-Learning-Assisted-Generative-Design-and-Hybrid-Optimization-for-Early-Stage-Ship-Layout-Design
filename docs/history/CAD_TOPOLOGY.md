# P6.2.2 — Topology and boundary reconstruction
> v0.16 · non-commercial civilian research; candidate-only

P6.2.1 real audit: 308 text entities, 16 dimensions, zero explicit unit-bearing span candidates, 322 valid closed polyline candidates, five deck-title hypotheses, nine relevant labels within polygons and no area-consistent scale hypothesis. Closed polylines alone are insufficient.

## Implementation
- Read planar line, arc, circle, ellipse, spline and 2D polyline primitives. Recursively expand ordinary INSERT blocks with transformed coordinates, inherited layer 0, root-handle/instance-path provenance and depth/entity/vertex caps. Array, nonplanar, extension-dictionary inserts and unsupported transforms are counted and skipped. No full DWG/DXF fidelity or XCLIP reconstruction.
- Shapely exact noding/union and polygonize_full reconstruct closed faces from open linework, preserving holes, source segment references, cut edges, dangles and invalid ring diagnostics. No gap filling, grid snap, boundary invention, or silent repair. Native coordinate curve flattening uses relative tolerance; results are not metric.
- Default isolation by layer and rounded native elevation. This is not a semantic view split. An explicit analyst crop with selected layers can merge layers within that view, discarding lines crossing the crop rather than manufacturing a boundary. The crop must reference the pinned revision/blob.
- Match area/name labels to reconstructed faces, report possible scale factors and dimension candidates separately. A face may be furniture, a wall thickness void, symbol or unrelated view. No automated room or deck classification, physical scale or admission. Provenance may be incomplete for floating curve intersections.
- Local JSON includes native-coordinate candidate geometry, sources and diagnostics; public CI uploads aggregate report only.

## Run
```bash
python -m pip install -r requirements-real-data.txt
python -m ship_layout.cad_topology --academic-noncommercial
python -m unittest discover -s tests -v
```
Optional --view local JSON keys: revision, git_blob, bounds [xmin,ymin,xmax,ymax] in native units, layers [explicit layer names]. Inspect the original drawing and previous SVG before defining a view. No real view bounds have been approved. Review topology.local.json locally; keep noncommercial raw and derivative files out of Git.

## Real-input regression
The first actual CAD run exceeded the global 40,000-entity expansion limit despite passing synthetic unit tests. Direct modelspace linework is now processed first; individual INSERT roots are limited to 512 visits and 8,192 vertices, with the original global limits retained. Budget-truncated roots are rolled back entirely, and roots omitted after global exhaustion are counted. This is deliberately incomplete block reconstruction, not complete CAD coverage. A valid candidate report may contain omitted blocks; review coverage before interpreting topology.

## Exit criteria
Software and real candidate survey may pass independently of the geometry gate. To close P6.2, choose a civilian accommodation/service deck, verify physical scale with two nonparallel spans, reconstruct and manually review the usable boundary, space functions, circulation and exclusions. A real geometry reviewer must approve the resulting metric model; no fabricated approval or automatic conversion of candidates. P6.3 solver mapping and new training remain blocked until review. If automatic extraction is insufficient, manual CAD tracing of a single selected view is preferred over indefinite heuristic expansion. Additional vessel lineages and rights remain open.
