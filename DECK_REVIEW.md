# P6.2.3 — Single real deck evidence and qualified review
> v0.17 · non-commercial civilian academic research

## Selection and source
Choose Gunnerus **1-Deck** for its mixture of civilian accommodation, laboratory and service spaces. Source: [pinned GA metadata](https://github.com/shiplab/gunnerus/blob/16dec166a19ec117e75a6ac2a108a2309b4c294c/metadata/gunnerus_metadata.json), [source README](https://github.com/shiplab/gunnerus/blob/16dec166a19ec117e75a6ac2a108a2309b4c294c/README.md). The source states drawing units are millimetres; this resolves the documented-unit ambiguity, not the actual same-view scale. DXF INSUNITS remains 0. Frame spacing is nominally 500 mm; lettered frames mean frame number times spacing is not a valid global x-coordinate. Do not treat vessel LOA/breadth as deck dimensions. The selected inventory has 12 records, seven reported areas and five missing. Observations are not minimum design requirements. Some records are external work/equipment areas, not rooms. No actual drawing crop or geometry has yet been approved.

P6.2.2 verified 14,451 accepted linework primitives including 9,440 from blocks, 7,420 faces, 7,255 faces with source references, 25 root block rollbacks. Three area labels supported the 0.001 scale hypothesis; zero explicit unit-bearing spans. See [CI](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47782996605). No CAD geometry was certified.

## Workflow
```bash
python -m pip install -r requirements-real-data.txt
python -m ship_layout.deck_review --academic-noncommercial
```
This acquires pinned bytes, runs topology, maps selected metadata rows to exact name candidates and area hypotheses, and produces a local full-sheet browser overlay and JSON evidence. Unitless printed numeric dimension overrides are diagnostic only. No automatic view assignment. Inspect the original GA in CAD; the overlay omits unsupported/rolled-back entities. No raw or derived drawings uploaded to CI. Only aggregate output is public.

Review locally at data/processed/gunnerus-1deck/deck-review.local.html. Select the actual 1-Deck view and decide an accommodation/service subregion versus whole deck. A qualified naval architect must verify two nonparallel dimension spans in that same view, outline the usable boundary and spaces, and classify circulation/fixed exclusions. Use explicit native-coordinate tracing where linework is incomplete. No AI is needed for deterministic CAD geometry. Automatic ML classification is not the thesis focus.

## Trace contract
Optional --trace local JSON: revision, git_blob, deck ("1-Deck"), view_bounds [xmin,ymin,xmax,ymax], origin, axis_point, anchors (start/end native XY, length_m, source_ref printed reference), boundary, spaces, circulation, exclusions, unmapped_inventory. Each polygon feature has id, source_ref (list of IDs from packet.linework), polygon {shell,holes} in native drawing coordinates; spaces additionally specify metadata_row. Every source inventory row must be mapped once or explicitly deferred via {metadata_row,reason}. Deferred records are not optimized automatically. The verifier checks source refs and crop, anchor endpoints within 2 native units of linework, two nonparallel spans and agreement with documented units within 0.5%, metric polygon consistency. It does not prove trace-to-line coverage, semantic correctness or accuracy of the analyst's stated dimensions. Review remains required even on numerical pass. Never infer a regulatory minimum from a measured room area.

Run python -m ship_layout.deck_review --academic-noncommercial --trace data/raw/my-1deck-trace.json to audit an analyst trace. This stage creates no fabricated trace or sign-off. No external AI training admitted. If the actual CAD cannot be reviewed, seek a simpler rights-cleared structured GA or ask the advisor for a verified annotated deck rather than adding indefinite automatic extraction stages.

## Exit criteria
Qualified reviewer confirms physical dimensions and coordinate frame, source-aligned boundary, spaces, circulation and exclusions, unresolved items and intended scope; then integrate P6.3 engineering constraints with the metric model. Current code supports review, not an approved deck or validated optimizer. Source is CC BY-NC 4.0; commercial permission and independent vessel lineages remain outstanding.
