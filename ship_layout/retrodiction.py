"""Retrodiction on a real vessel: re-plan a traced as-built deck and compare.

Research module (thesis), not part of the product boundary.

Question: given the as-built room program, envelope and circulation of a real
deck, does the concept engine find layouts that fit, how fast, and how do
they relate to the arrangement the designers actually built?

Source: R/V Gunnerus general arrangement (NTNU, shiplab/gunnerus, pinned
revision), CC BY-NC 4.0. The drawing is fetched at run time and verified by
SHA-256; it is never stored in this repository. Rooms are not copied from
the drawing by hand: each is the outline ``propose_room`` detects from the
room's own label in the drawing (label handles below). The circulation and
fixed spaces are traced rectangles in drawing millimetres, read off the
reviewed linework (see docs/thesis/RETRODICTION.md for the reading).

Study v2 asks whether rooms that follow the deck (concept-project-v3: grid
rectangles clipped by the deck outline and fixed spaces, with a minimum
fill) close the gap v1 found, where whole rectangles could not keep the
traced room areas. min_fill 1.0 is the whole-rectangle arm. Study v1 (whole
rectangles, concept-project-v2) reproduces at commit 8fa93cd.

Gunnerus is a compact coastal research vessel: most of its decks are reached
through stairs and multi-use lobbies rather than corridors. The forward block
of 1-DECK is the part whose arrangement the engine's model (rooms opening onto
a circulation network) can represent; stair feet and landings that rooms open
onto are traced as circulation, stair flights and equipment as fixed spaces.
"""
import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path
from time import perf_counter

VERSION = "retrodiction-v2"
SOURCE = {
    "vessel": "R/V Gunnerus", "owner": "NTNU", "license": "CC BY-NC 4.0",
    "url": ("https://raw.githubusercontent.com/shiplab/gunnerus/16dec166a19ec117e75a6ac2a108a2309b4c294c/"
            "polarkonsult/GA%20Gunnerus%20Rev1.dxf"),
    "sha256": "c443cb5f4ba8cbc4aeacd9b0bd53aa6ce3e36ee9c0b79f025512fd33ebac1bd5",
}
WALLS = ["S0CO1", "S0CO2", "S0CO3"]
DOOR_M = 0.9

# 1-DECK, forward block. Rooms: (id, name, label handle of the room's name or
# area text, part_of). Rectangles: [x0, y0, x1, y1] in drawing millimetres.
DECK = {
    "deck": "1-DECK forward block",
    "zone": [24000, 22500, 34500, 33000],
    "rooms": [
        ("DryLab", "Dry lab", "E496460BAFD67D6D", None),
        ("DataRoom", "Data room", "E496460BAFD67F4A", None),
        ("Master", "Master cabin", "E496460BAFD67ED9", None),
        ("MasterWC", "Master WC", "E496460BAFD67E8D", "Master"),
        ("Cabin1", "1-person cabin", "E496460BAFD67E37", None),
    ],
    "corridors": [
        ("Corridor", [26948, 27269, 31423, 28169]),   # main corridor, 0.90 m clear
        ("StairFoot", [26948, 28169, 28473, 29119]),  # foot of the stair up; Dry lab door
        ("Alcove", [30698, 28169, 31423, 29169]),     # between the Down box and the lift; Data room door
        ("Landing", [30250, 26330, 31000, 27269]),    # landing of the stair down; cabin door
    ],
    "fixed": [
        ("StairUp", "Stair up (flight)", [25750, 28219, 26948, 29119]),
        ("Locker", "Rescue-suit locker", [28473, 28219, 29973, 29119]),
        ("Down", "Hatch down", [30048, 28230, 30698, 29080]),
        ("StairDown", "Stair down (flight)", [31000, 26330, 32600, 27269]),
        ("Lift", "Lift and ladder", [31423, 27269, 33800, 29119]),
    ],
    "access": [
        ("ExitAft", "Door to the aft lobby", [27050, 27720]),
        ("ExitUp", "Stair up", [27700, 28650]),
        ("ExitDown", "Stair down", [30620, 26800]),
    ],
    "settings": {"delta_m": 0.25, "wall_gap_m": 0.3, "min_side_m": 1.5, "min_door_m": 0.6,
                 "corridor_min_width_m": 0.7, "area_tolerance": 0.0, "area_slack": 0.3,
                 "max_aspect": 3.0, "max_corridor_path_m": 100.0, "min_fill": 1.0},
}
BUDGETS = (10.0, 30.0)
SEEDS = (11, 29, 47)
# Share of each traced room area the program may give up.
TOLERANCES = (0.0, 0.05, 0.10, 0.20, 0.25)
# Least share of a room's rectangle on the free deck. 1.0: whole rectangles.
# The product default is 0.7; the as-built 1-person cabin fills 0.65.
FILLS = (1.0, 0.85, 0.7, 0.55)


def fetch(cache):
    """Pinned drawing from the cache, downloading once; refuses any other bytes."""
    from urllib.request import urlopen
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / f"gunnerus-ga-{SOURCE['sha256'][:12]}.dxf"
    if not path.is_file():
        with urlopen(SOURCE["url"], timeout=120) as r:
            data = r.read(64 * 1024 * 1024 + 1)
        if hashlib.sha256(data).hexdigest() != SOURCE["sha256"]:
            raise RuntimeError("downloaded drawing does not match the pinned SHA-256")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE["sha256"]:
        raise RuntimeError("cached drawing does not match the pinned SHA-256")
    return path


def rect_ring(r):
    x0, y0, x1, y1 = r
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]


def takeoff(review, deck=DECK):
    """Build the takeoff from the drawing: rooms by detection at their labels."""
    from .takeoff import SCHEMA, propose_room
    labels = {t["handle"]: t for t in review["labels"]}
    rooms, detections = [], []
    for rid, name, handle, part_of in deck["rooms"]:
        label = labels[handle]
        p = propose_room(review, label["xy"], meters_per_unit=0.001, layers=WALLS, door_m=DOOR_M)
        if p is None:
            raise RuntimeError(f"no room detected at label {handle} ({name})")
        printed = [x["area_m2"] for x in p["printed_area_labels"]]
        # A detection holds the room's own printed area (a merged cabin may also hold its WC's).
        own = next((a for a in printed if label.get("area_m2") == a), None)
        if own is None and len(printed) == 1:
            own = printed[0]
        if own is None and printed and part_of is None:
            others = [x["area_m2"] for x in p["printed_area_labels"]
                      if any(labels[h].get("area_m2") == x["area_m2"] for _, _, h, po in deck["rooms"] if po == rid)]
            rest = [a for a in printed if a not in others]
            own = rest[0] if len(rest) == 1 else None
        rooms.append({"id": rid, "name": name, "polygon": p["polygon"], "printed_area_m2": own, "part_of": part_of})
        detections.append({"id": rid, "label": handle, "method": p["method"], "area_m2": round(p["area_m2"], 3),
                           "printed_area_m2": own, "min_support": round(p["min_support"], 3),
                           "source_lines": len(p["line_ids"])})
    x0, y0, x1, y1 = deck["zone"]
    t = {
        "schema": SCHEMA, "source_sha256": review["sha256"], "deck": deck["deck"],
        "meters_per_unit": 0.001,
        "scale_basis": "Drawing in millimetres (INSUNITS unset); detected room areas checked against the printed areas",
        "outline": rect_ring(deck["zone"]),
        "corridors": [{"id": i, "rect": r} for i, r in deck["corridors"]],
        "fixed": [{"id": i, "name": n, "polygon": rect_ring(r)} for i, n, r in deck["fixed"]],
        "rooms": rooms,
        "access": [{"id": i, "name": n, "xy": xy} for i, n, xy in deck["access"]],
        "settings": dict(deck["settings"]),
    }
    return t, detections


def outline(row):
    """A generated room in metres: its clipped outline, or its rectangle."""
    from shapely.geometry import Polygon, box
    if "polygon_m" in row:
        return Polygon(row["polygon_m"])
    return box(row["x_m"], row["y_m"], row["x_m"] + row["w_m"], row["y_m"] + row["h_m"])


def compare(report, design, delta):
    """Generated rooms against the as-built outlines."""
    from .metric_geometry import polygon
    built = {r["id"]: polygon(r["as_built_m"]) for r in report["rooms"]}
    placed = {r["room_id"]: outline(r) for r in design["rooms"]}
    iou = {k: placed[k].intersection(g).area / placed[k].union(g).area for k, g in built.items()}
    shift = {k: placed[k].centroid.distance(g.centroid) for k, g in built.items()}

    def adjacent(a, b, tol):
        return a.distance(b) <= tol and a.buffer(tol, join_style="mitre").intersection(b.boundary).length >= 0.5
    ids = sorted(built)
    pairs = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]
             if adjacent(built[a], built[b], report["settings"]["wall_gap_m"] + 1e-6)]
    kept = [p for p in pairs if adjacent(placed[p[0]], placed[p[1]], 1e-6)]
    return {"mean_iou": sum(iou.values()) / len(iou), "iou": iou,
            "mean_centroid_shift_m": sum(shift.values()) / len(shift),
            "as_built_adjacencies": len(pairs), "adjacencies_kept": len(kept),
            "room_area_m2": sum(g.area for g in placed.values()),
            "area_ratio": {k: placed[k].area / g.area for k, g in built.items()}}


def run(cache, out, *, budgets=BUDGETS, seeds=SEEDS, tolerances=TOLERANCES, fills=FILLS, figure=None):
    from .concept_project import generate
    from .gap_review import review as run_review
    from .suite import canonical_hash
    from .takeoff import build_project
    src = fetch(cache)
    t0 = perf_counter()
    rv = run_review(src)
    review_s = perf_counter() - t0
    t, detections = takeoff(rv)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows, builds, projects = [], [], {}
    # Per arm (min_fill): (mean IoU, tolerance, budget, seed, design id, audit) of the closest design.
    top = {}
    for fill, tol in ((f, x) for f in fills for x in tolerances):
        t["settings"]["area_tolerance"] = tol
        t["settings"]["min_fill"] = fill
        try:
            built = build_project(t, review=rv)
        except ValueError as e:
            builds.append({"min_fill": fill, "area_tolerance": tol, "status": "NOT_REPRESENTABLE", "reason": str(e)})
            continue
        project, report = built["project"], built["report"]
        projects[fill, tol] = (project, report)
        builds.append({"min_fill": fill, "area_tolerance": tol, "status": "BUILT", "project_sha256": canonical_hash(project),
                       "program_fill_ratio": report["program_fill_ratio"], "areas_m2": report["areas_m2"],
                       "warnings": report["warnings"]})
        for budget, seed in ((b, s) for b in budgets for s in seeds):
            t0 = perf_counter()
            _, archive, result = generate(project, budget, seed, strategy="robust")
            wall = perf_counter() - t0
            designs = []
            for d in result["designs"]:
                m = compare(report, d["audit"], project["design"]["delta_m"])
                if fill not in top or m["mean_iou"] > top[fill][0]:
                    top[fill] = (m["mean_iou"], tol, budget, seed, d["id"], d["audit"])
                designs.append({"id": d["id"], "objectives": d.get("objectives"), "mean_iou": round(m["mean_iou"], 4),
                                "mean_centroid_shift_m": round(m["mean_centroid_shift_m"], 3),
                                "iou_by_room": {k: round(v, 4) for k, v in sorted(m["iou"].items())},
                                "area_to_as_built": {k: round(v, 4) for k, v in sorted(m["area_ratio"].items())},
                                "fill_by_room": {r["room_id"]: round(r.get("fill", 1.0), 4) for r in d["audit"]["rooms"]},
                                "adjacencies_kept": m["adjacencies_kept"], "as_built_adjacencies": m["as_built_adjacencies"],
                                "room_area_m2": round(m["room_area_m2"], 3)})
            best = max(designs, key=lambda d: d["mean_iou"], default=None)
            rows.append({"min_fill": fill, "area_tolerance": tol, "budget_s": budget, "seed": seed,
                         "status": result["status"], "designs": len(designs),
                         "first_feasible_s": result["first_feasible_s"], "hypervolume": result["metrics"]["normalized_hypervolume"],
                         "wall_s": round(wall, 2),
                         # Per phase. "INFEASIBLE" from pack is CP-SAT's proof that the admissible
                         # rectangles (each with at least one admissible door) cannot be placed
                         # without overlap: a relaxation, so the project itself has no layout.
                         "phases": [{"method": ph["method"], "status": ph["status"], "elapsed_s": round(ph["elapsed_s"], 3),
                                     "designs": ph["strict_archive_size"]} for ph in result["phases"]],
                         "best_mean_iou": best and best["mean_iou"],
                         "best_adjacencies_kept": best and best["adjacencies_kept"], "design_rows": designs})
    first = projects[min(projects, key=lambda k: (k[1], -k[0]))][1] if projects else None
    if first is not None:
        # Traced outlines derive from the CC BY-NC drawing: not written.
        first = {**first, "rooms": [{**r, "as_built_m": None} for r in first["rooms"]]}
    summary = {
        "redaction": "Room outlines (as_built_m) are not written; the study recomputes them from the pinned drawing.",
        "version": VERSION, "source": SOURCE, "deck": DECK["deck"], "review_s": round(review_s, 2),
        "detections": detections, "builds": builds,
        "takeoff_report": first,  # at the smallest representable tolerance, whole-rectangle arm first
        "closest": {str(f): {"mean_iou": round(v[0], 4), "area_tolerance": v[1], "budget_s": v[2], "seed": v[3], "design": v[4]}
                    for f, v in sorted(top.items(), reverse=True)},
        "runs": [{k: v for k, v in r.items() if k != "design_rows"} for r in rows],
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")
    with (out / "runs.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, allow_nan=False) + "\n")
    if figure and top:
        draw(projects, top, Path(figure))
    return summary


def draw(projects, top, path):
    """As-built outlines next to the closest generated layout of each arm (local
    file; the drawing is CC BY-NC, so derived figures are not stored in the
    repository)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from .metric_geometry import polygon
    arms = sorted(top, reverse=True)
    fig, axes = plt.subplots(1, len(arms) + 1, figsize=(6 * (len(arms) + 1), 6))
    report = projects[arms[0], top[arms[0]][1]][1]
    panels = [("As built (traced)", None, report)] + [
        (f"min_fill {f:g}: {top[f][4]}, tolerance {top[f][1]:.2f}, mean IoU {top[f][0]:.3f}", top[f][5],
         projects[f, top[f][1]][0]) for f in arms]
    for ax, (title, design, src) in zip(axes, panels):
        d = (projects[arms[0], top[arms[0]][1]][0] if design is None else src)["design"]
        for g in [polygon(d["boundary"])] + [polygon(e) for e in d["exclusions"]]:
            ax.fill(*g.exterior.xy, color="#eee", lw=0.3, ec="#999")
        ax.fill(*polygon(d["circulation"]).exterior.xy, color="#cde", ec="#69c")
        ax.set_title(title, fontsize=9)
        ax.set_aspect("equal")
        if design is None:
            for r in report["rooms"]:
                g = polygon(r["as_built_m"])
                ax.fill(*g.exterior.xy, alpha=.5)
                ax.text(g.centroid.x, g.centroid.y, r["name"], ha="center", fontsize=8)
        else:
            for r in design["rooms"]:
                g = outline(r)
                ax.fill(*g.exterior.xy, alpha=.5)
                ax.text(g.centroid.x, g.centroid.y, r["room_id"], ha="center", fontsize=8)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cache", required=True, help="directory for the pinned drawing (outside the repository)")
    p.add_argument("--out", default="docs/thesis/results/retrodiction-v2")
    p.add_argument("--figure", help="optional PNG path for the as-built vs generated figure")
    p.add_argument("--quick", action="store_true", help="one 10 s run, for a smoke test")
    a = p.parse_args()
    s = run(a.cache, a.out, budgets=(10.0,) if a.quick else BUDGETS, seeds=(11,) if a.quick else SEEDS,
            tolerances=(0.0,) if a.quick else TOLERANCES, fills=(1.0, 0.7) if a.quick else FILLS, figure=a.figure)
    print(json.dumps({"builds": s["builds"], "runs": s["runs"]}, indent=1))


if __name__ == "__main__":
    main()
