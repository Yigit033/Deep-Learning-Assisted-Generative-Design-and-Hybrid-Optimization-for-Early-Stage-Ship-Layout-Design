"""Real-deck corpus pilot: pinned public sources and tracing-cost summary.

Research module (thesis), not part of the product boundary.

Question: can a corpus of real accommodation decks be built by tracing
scanned general arrangements in the Studio takeoff, and at what human cost
per deck? The pilot answers this before any learned critic is trained.

Sources are "Booklet of General Plans" sheets scanned to archive.org. Only
item names, file names and SHA-256 hashes are kept here: the sheets are
fetched at run time, verified, and never stored in this repository, and the
traced room outlines are not committed either.

Provenance tiers, read from each sheet's title block:
- ``government``: drawn by a US federal office (USCG Headquarters Naval
  Engineering, CAGE 81340; Military Sealift Command Pacific). A work of the
  US Government has no copyright (17 U.S.C. 105).
- ``government_owned``: a federal drawing number on a sheet that may have been
  prepared by a contractor (NOAA; at least one NOAA booklet names Seaworthy
  Systems, Inc.). Thesis use only until the author is established.

Tracing cost comes from the ``tracing`` block that Studio writes into each
downloaded takeoff (``takeoff-tracing-v1``): active seconds (pauses over two
minutes are not counted), accepted proposals by tool, and discarded ones.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import quote

VERSION = "deck-corpus-pilot-v1"
ARCHIVE = "https://archive.org/download/"
MAX_BYTES = 64 * 1024 * 1024
TIERS = ("government", "government_owned")
USCG = "USCG Headquarters Naval Engineering, CAGE 81340"

# (item, file, sha256, plan views titled on the sheet, tier, title-block evidence).
# Not every titled view holds accommodation; the takeoffs record what was traced.
SOURCES = [
    ("wmec39bogp2014", "03 - 01 - level & above.jpg",
     "3be77900fd28f56a84334b998f7e4a504404f37b1117a6d7f60f71b01e8ef114",
     ("01 level", "02 level", "03 level", "04 level"), "government", USCG + ", dwg 282 WMEC 601-002"),
    ("wmec39bogp2014", "04 - main deck & below.jpg",
     "44ecf826c85bd83e3d65ea655735d0163a050a28b4e8c76bcf40dee3c79b4ad5",
     ("main deck", "second deck", "hold"), "government", USCG + ", dwg 282 WMEC 601-002"),
    ("wmec618bogp2011", "02 - plate 6 - plate 10.jpg",
     "823fbb5c48e5d011049116dfaff8c310d2f225b106c5312bc76ea32467768b64",
     ("bridge deck", "02 level", "01 level", "main deck", "second deck"), "government",
     USCG + ", dwg 618WMEC-085-181"),
    ("wlb388bogp1992", "03 - upper, forecastle & main deck.jpg",
     "dd36eb80768d784efb8fcd4c063c7f599f5a1f8207c441e28233158019295935",
     ("upper deck", "forecastle deck", "main deck"), "government", USCG + ", dwg 149 TE-0103-14"),
    ("wlb388bogp1992", "04 - second deck & hold.jpg",
     "f06942469b28d9e9f93b8b61310d707788a78d13400e86454c683354c2773aff",
     ("second deck",), "government", USCG + ", dwg 149 TE-0103-14"),
    ("wagb10bogp2021", "04 - 03 level & above.jpg",
     "087b4be8189e755b1bbcd06dfb1a6eb7743cf5fc626e60e8a666f2a7b5d38277",
     ("03 level and above",), "government", USCG + ", dwg 400-WAGB-0103-3"),
    ("wagb10bogp2021", "05 - 01 & 02 level.jpg",
     "ec54952d2e28516995b262a650e3ab8a15aae5e0689fbe78f5cf1f41d75b7a14",
     ("01 level", "02 level"), "government", USCG + ", dwg 400-WAGB-0103-3"),
    ("wagb10bogp2021", "06 - main & second deck.jpg",
     "1911a427cc96a30834386bfeba674ff8d31a40b1f081f3371197c7200836755c",
     ("main deck", "second deck"), "government", USCG + ", dwg 400-WAGB-0103-3"),
    ("tatf169bogp1985", "04 - forecastle deck & above.jpg",
     "88c4f401ba9e8f6dd306b5ef268685bff1f93b671667631ffa04355c6d7fddbb",
     ("housetop and bridge deck", "upper deck", "forecastle deck"), "government",
     "Military Sealift Command Pacific, Oakland, dwg T-ATF 169-085-48"),
    ("tatf169bogp1985", "05 - upper level & main deck.jpg",
     "1dc237814d15e167be2bf849b2404d1c49370713974cfd2c9f0b6cc55ab1c8a1",
     ("main deck", "hold upper level"), "government",
     "Military Sealift Command Pacific, Oakland, dwg T-ATF 169-085-48"),
    ("s222bogp2024", "07 - upper & forecastle deck.jpg",
     "3c66bb73a7ffb4d1b5e7705364c1bf4c5d85676ab3e602dca539b45cebaebffe",
     ("upper deck", "forecastle deck"), "government_owned", "NOAA dwg TJ-085-002, CAGE 0YLJ5"),
    ("s222bogp2024", "08 - main deck.jpg",
     "cf2fd534ed9475cc7ddc8b2a928858c5de0742cb480209f80a1b0a4febb28a3a",
     ("main deck",), "government_owned", "NOAA dwg TJ-085-002, CAGE 0YLJ5"),
    ("s222bogp2024", "09 - lower deck.jpg",
     "038ff7c9a989588c1738674a40bd22f0227e73a7fc79250c51dc048daf604656",
     ("lower deck",), "government_owned", "NOAA dwg TJ-085-002, CAGE 0YLJ5"),
    ("r336bogp2006", "07 - upper deck.jpg",
     "bec143b9bc9b85b78eee322d3fce46f0a41916dc9d4089ba6b324884733e3453",
     ("upper deck",), "government_owned", "NOAA dwg GU-830-002, CAGE 0YLJ5"),
    ("r336bogp2006", "08 - forecastle deck.jpg",
     "abc63ff5e0842cbd953f1481fceef30721d95ecfa6e859daba3f67be556a19fb",
     ("forecastle deck",), "government_owned", "NOAA dwg GU-830-002, CAGE 0YLJ5"),
    ("r336bogp2006", "09 - main deck, mission platform.jpg",
     "abddc1c6ecdd6f137e98e5d40b74341df3d9fdbcac6a60f863ebb4a022a661a7",
     ("main deck",), "government_owned", "NOAA dwg GU-830-002, CAGE 0YLJ5"),
]


def sources(tier=None):
    rows = [{"item": i, "file": f, "sha256": h, "decks": list(d), "tier": t, "evidence": e,
             "url": ARCHIVE + i + "/" + quote(f)} for i, f, h, d, t, e in SOURCES]
    return [r for r in rows if tier is None or r["tier"] == tier]


def fetch(dest, *, tier=None, opener=None):
    """Download each pinned sheet once into ``dest``; refuses any other bytes."""
    if opener is None:
        from urllib.request import urlopen as opener
    dest = Path(dest)
    manifest = []
    for s in sources(tier):
        path = dest / s["item"] / s["file"]
        if not path.is_file():
            with opener(s["url"], timeout=300) as r:
                data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != s["sha256"]:
                raise RuntimeError(f"{s['item']}/{s['file']} does not match the pinned SHA-256")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != s["sha256"]:
            raise RuntimeError(f"cached {s['item']}/{s['file']} does not match the pinned SHA-256")
        manifest.append({**s, "path": str(path)})
    return manifest


def _load(path):
    saved = json.loads(Path(path).read_text(encoding="utf-8"))
    tracing = saved.get("tracing")
    if not isinstance(tracing, dict) or tracing.get("schema") != "takeoff-tracing-v1":
        raise ValueError(f"{path}: no takeoff-tracing-v1 block (save the takeoff from Studio)")
    by_hash = {h: (i, f) for i, f, h, *_ in SOURCES}
    sha = (saved.get("takeoff") or {}).get("sha256")
    return {"file": Path(path).name, "source": "/".join(by_hash[sha]) if sha in by_hash else None,
            "rooms": int(tracing["rooms"]), "active_seconds": float(tracing["active_seconds"]),
            "accepted": {k: int(v) for k, v in tracing["accepted"].items()},
            "discarded": int(tracing["discarded"])}


def summarize(paths):
    """Cost per traced deck and its projection to a corpus of 100-300 decks."""
    decks = [_load(p) for p in paths]
    if not decks:
        raise ValueError("no takeoffs")
    rooms = sum(d["rooms"] for d in decks)
    seconds = sum(d["active_seconds"] for d in decks)
    accepted = {}
    for d in decks:
        for k, v in d["accepted"].items():
            accepted[k] = accepted.get(k, 0) + v
    proposals = sum(accepted.values())
    per_deck = seconds / len(decks)
    return {"version": VERSION, "decks": decks, "deck_count": len(decks), "rooms": rooms,
            "minutes_per_deck": round(per_deck / 60, 2),
            "seconds_per_room": round(seconds / rooms, 1) if rooms else None,
            "accepted": accepted,
            "click_share": round(accepted.get("click", 0) / proposals, 3) if proposals else None,
            "discard_rate": round(sum(d["discarded"] for d in decks) /
                                  (proposals + sum(d["discarded"] for d in decks)), 3)
            if proposals else None,
            "unpinned": [d["file"] for d in decks if d["source"] is None],
            "projected_hours": {str(n): round(n * per_deck / 3600, 1) for n in (100, 200, 300)}}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sources", help="list the pinned sheets")
    s.add_argument("--tier", choices=TIERS)
    f = sub.add_parser("fetch", help="download and verify the pinned sheets")
    f.add_argument("dest", type=Path)
    f.add_argument("--tier", choices=TIERS)
    m = sub.add_parser("summarize", help="tracing cost from saved Studio takeoffs")
    m.add_argument("takeoffs", nargs="+", type=Path)
    a = p.parse_args(argv)
    if a.cmd == "sources":
        out = sources(a.tier)
    elif a.cmd == "fetch":
        out = [{k: r[k] for k in ("item", "file", "sha256", "tier", "path")} for r in fetch(a.dest, tier=a.tier)]
    else:
        out = summarize(a.takeoffs)
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
