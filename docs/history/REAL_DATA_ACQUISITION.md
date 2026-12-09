# P6.1 — Real civilian reference acquisition
> v0.13 · 2026-12-07 · research-only source intake

## Accepted for reference inspection, not training
- R/V Gunnerus, NTNU; [upstream pinned revision](https://github.com/shiplab/gunnerus/tree/16dec166a19ec117e75a6ac2a108a2309b4c294c).
- Attribution: Gunnerus open data, courtesy of polarkonsult, published by NTNU. [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Source terms permit non-commercial research/teaching; commercial use requires separate approval. Do not equate open access with unrestricted use. Verify institutional IP and publication/model redistribution rights before training or distribution.
- Actual JSON inspected at pinned revision: five deck-level records, 38 space entries, 17 explicitly reported floor areas and 21 missing (55.3%). These are source rows, not a census of unique physical spaces. GA reference 165821B7 Rev.1. As-reported LOA 36.25 m, moulded breadth 9.6 m. GA area observations are not minimum design requirements.
- [Metadata documentation](https://github.com/shiplab/gunnerus/blob/16dec166a19ec117e75a6ac2a108a2309b4c294c/metadata/README.md) states values derive from one drawing; cross-drawing conflicts are documented. No automatically inferred floor area, polygon, regulatory rule or scale. GA DXF (55,598,021 bytes), PDF and DWG identities are pinned. Only metadata, license and optional DXF are acquired by this intake. PDF/DWG not parsed. Raw files and local derived inventory stay ignored by Git; CI publishes aggregate audit only.

## Source candidates not admitted
| Source | Status |
|---|---|
| [CSIRO Investigator](https://www.csiro.au/en/about/facilities-collections/MNF/Research-vessel-Equipment-Data/RV-Investigator/Deck-plans) | Planning diagrams explicitly unsuitable for accurate dimension measurements; rights and geometry not cleared. |
| Aarhus Aurora GA | Candidate only; no verified license or metrical extraction in this stage. |
| [Odendaal/de Winter preprint](https://arxiv.org/abs/2610.09585) | Relevant procedural synthetic comparator and novelty risk; dataset/code license and full method review outstanding. Not a real-vessel dataset. |
| Industry-provided GA | Requires written permission, scope, lineage and private handling; no company data acquired. |

## Execution
```bash
python -m pip install -r requirements-real-data.txt
python -m ship_layout.real_data_audit --academic-noncommercial --with-dxf
python -m unittest discover -s tests -v
```
Pinned bytes verified by Git blob ID and byte count plus local SHA-256. Cached bytes rechecked; mismatches fail. No arbitrary URL input. DXF header/layer/entity counts are inventory, not geometric extraction. No raw file or local derivative uploaded as CI artifacts. Model training remains blocked. CI verifies actual acquisition; inspect run status before claiming successful CAD parsing.

## P6.2 acceptance
Choose one civilian accommodation/service deck with advisor and engineering reviewer. Establish CAD units and coordinate frame using at least two independent known dimensions on the actual drawing; record calibration error and source references. Identify usable deck boundary and reviewed room polygons, exclusions and circulation; no automatic use of vessel LOA as deck length. Check validity, containment, overlap, measured areas versus source labels, and missing/ambiguous annotations. Human review required. Only accepted geometry may be used for calibration. Gunnerus is one vessel lineage: cannot independently validate a model calibrated on it. Acquire further independent vessels before claiming real-data generalization.
