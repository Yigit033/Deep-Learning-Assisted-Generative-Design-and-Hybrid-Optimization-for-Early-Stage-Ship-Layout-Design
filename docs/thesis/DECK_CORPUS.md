# Real-deck corpus pilot

Status: sources pinned and tooling ready (2026-12-12). Tracing-time measurement is open: it needs a human reader (see [Protocol](#protocol)).

## Why a corpus

Every learned component so far was trained on solver-generated decks and lost to the strongest classical control ([BLOCKS.md](BLOCKS.md)). The labels were the problem, not the models. The planned learned role is a **critic**: it ranks only validator-approved alternatives by how closely they resemble real arrangements. It needs real decks with room-level labels, and no public dataset has them:

- ShipSpace-GA (TU Delft, CC BY 4.0) is procedural and compartment-level, with no rooms or doors.
- Its 23 reconstructed real GAs carry no rights statement.
- Gunnerus is one ship and CC BY-NC.

The corpus is therefore traced in the product's own takeoff, from drawings that may legally be used. The pilot answers one question before any model is trained: **how many human minutes does one deck cost?** That fixes how large the corpus can be.

Decision rule, fixed before tracing:

- At about 300 decks the critic is trained as planned, with leave-one-ship-out retrodiction against a hand-weighted control and a count-model control.
- Below about 100 usable decks, the learned role falls back to preference learning from designer choices.

## Sources

Code: [`ship_layout/deck_corpus.py`](../../ship_layout/deck_corpus.py). Sixteen sheets from five US Coast Guard and Military Sealift Command booklets and two NOAA booklets, scanned to archive.org as "Booklet of General Plans". The code holds only item names, file names and SHA-256 hashes. `fetch` downloads each sheet once and refuses any other bytes. No sheet, figure or traced outline is stored in this repository.

Each tier is read from the sheet's title block:

| Tier | Sheets | Author on the title block | Use |
|---|---|---|---|
| `government` | 10 (WMEC 39, WMEC 618, WLB 388, WAGB 10, T-ATF 169) | USCG Headquarters Office of Naval Engineering (CAGE 81340); Military Sealift Command Pacific | Works of the US Government have no copyright (17 U.S.C. 105) |
| `government_owned` | 6 (NOAA S 222, R 336) | NOAA drawing numbers, CAGE 0YLJ5; at least one other NOAA booklet (Fairweather) names a contractor (Seaworthy Systems, Inc.) | Thesis only, until the author is established |

How the 16 sheets were chosen:

- archive.org lists 705 "Booklet of General Plans" items, 684 of them US vessels. Almost none carries a licence field, so each sheet's title block is the evidence.
- The modern candidates were screened for plan views with corridor-served accommodation.
- Two sources were set aside: a WMEC 618 sheet with profiles only, and a NOAA booklet (Oscar Dyson) whose title block names Halter Marine (CAGE 3B213, a contractor).
- archive.org's MD5 agrees with every pinned file.

The scan review accepts all 16 sheets:

- Scans are 10,200 × 6,600 px to 28,725 × 9,300 px at 300 dpi.
- The working images are reduced 2–4×.
- Review takes 2.5–6.2 s per sheet.
- Ink covers 2–9% of the sheet.

## Tooling

A scanned sheet opens in the existing-GA review (`raster_review`; see [STUDIO.md](../STUDIO.md)):

- **Scale.** The designer picks the printed scale.
- **Rooms.** Each room is drawn with one of three tools: a click proposal, a box snapped to the walls, or a traced outline. Every room is named and accepted by hand.
- **Recording.** **Download takeoff** writes a `takeoff-tracing-v1` block alongside the tracing. It holds the active seconds (pauses over two minutes are not counted), the accepted rooms per tool and the discarded proposals.
- **Summary.** `python -m ship_layout.deck_corpus summarize <takeoffs…>` turns those blocks into four figures: minutes per deck, seconds per room, the share of rooms the click proposal got right, and the hours projected for 100, 200 and 300 decks. It also links each takeoff to its pinned sheet by SHA-256.

The synthetic tests show the full flow on a scan, from proposal to snap, trace, build and validation (`tests/test_raster_review.py`, `frontend/tests/takeoff-scan.spec.ts`).

## Protocol

1. `python -m ship_layout.deck_corpus fetch <dir> --tier government`
2. In Studio, open a sheet and pick its printed scale. Booklets use 1/4" = 1'-0" (1:48) or 1/8" = 1'-0" (1:96).
3. Trace one accommodation deck: the rooms, corridors, stairs as fixed spaces, access points and the outline. Build the project and validate it.
4. Use **Download takeoff** to save the file, and keep it outside the repository.
5. Repeat for two or three decks on different ships, then run `summarize`.

Tracings made while developing the tool would understate the cost, so the pilot's figures come only from readers working this protocol.

## Open

- Tracing minutes per deck: not yet measured.
- A second reader on one deck, to measure how much two readers' tracings of the same deck differ.
- Establishing the NOAA author, before any NOAA deck is used outside the thesis.
