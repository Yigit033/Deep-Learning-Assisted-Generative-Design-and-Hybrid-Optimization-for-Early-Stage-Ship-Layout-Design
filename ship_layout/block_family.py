"""Synthetic large-deck family with heterogeneous blocks, for decomposition studies.

A main corridor runs along the deck off its centre line, so the two sides have
different depths; vertical branch corridors cut each side into bays. Rooms
have heterogeneous widths and depths, need not fill their bay's depth, and may
be rotated (door on a long or a short wall), so neither cell area nor corridor
frontage alone decides which rooms fit a bay together.

Every instance carries a constructive witness, independently validated and
never shown to a solver: an instance is feasible by construction, so a solver
failure is a search failure. Room ids are shuffled so they never encode the
witness. Free mode only: the solver decides which bay each room goes to.
"""
from random import Random

from .concept_project import NETWORK_VERSION, compile_project
from .engineering_comparison import rect
from .metric_geometry import polygon
from .model import Placement
from .suite import canonical_hash

VERSION = "block-family-v1"
CORRIDOR_M = 2.0
WIDTHS = tuple(x / 2 for x in range(4, 10))  # 2.0 .. 4.5 m along the corridor


def _half(x):
    return int(x * 2 + 1e-9) / 2


def _partition(total, rng):
    out, rem = [], total
    while rem > 0:
        if rem <= WIDTHS[-1]:
            out.append(rem)
            break
        w = rng.choice([w for w in WIDTHS if rem - w >= WIDTHS[0]])
        out.append(w)
        rem = round(rem - w, 1)
    return out


def instance(root, fill, salt):
    """Return (project, meta, witness).

    ``root`` = (length m, depth of side 0 m, depth of side 1 m, branch x positions).
    ``fill`` is the share of each bay's corridor frontage the witness rooms use.
    """
    from shapely.ops import unary_union
    L, d0, d1, branches = root
    if not 0 < fill <= 1:
        raise ValueError("invalid fill")
    cy = 0.5 + d0          # corridor from cy to cy + 2
    W = cy + CORRIDOR_M + d1 + 0.5
    segments = [rect(0, cy, L, CORRIDOR_M)] + [rect(x, 0, CORRIDOR_M, W) for x in branches]
    hall = {"shell": [list(p) for p in unary_union([polygon(v) for v in segments]).exterior.coords], "holes": []}
    spans = list(zip([0] + [x + CORRIDOR_M for x in branches], list(branches) + [L]))
    rng = Random(canonical_hash([VERSION, list(root), fill, salt]))
    placed = []  # (x, y, w along corridor, depth, side)
    for side, depth in ((0, d0), (1, d1)):
        for a, b in spans:
            x = a
            for w in _partition(_half(fill * (b - a)), rng):
                # Rooms use between 60% and all of the bay depth, on the 0.5 m grid.
                lo = max(2.0, _half(0.6 * depth))
                dr = rng.choice([lo + i / 2 for i in range(int((depth - lo) * 2) + 1)])
                y = cy - dr if side == 0 else cy + CORRIDOR_M
                placed.append((x, y, w, dr, side))
                x += w
    ids = [f"r{k:02d}" for k in range(len(placed))]
    rng.shuffle(ids)
    rooms, rules, witness, relations, required = [], {}, [], [], []
    for rid, (x, y, w, dr, side) in zip(ids, placed):
        shapes = [[w, dr]] + ([[dr, w]] if w != dr else [])
        rooms.append({"id": rid, "min_area_m2": w * dr, "shapes_m": shapes})
        rules[rid] = {"zone": None, "min_side_m": min(w, dr), "min_contact_m": 1.5, "max_corridor_path_m": L + W}
        # Door: the corridor cell next to the room's corridor wall.
        ay = round(cy * 2) if side == 0 else round((cy + CORRIDOR_M) * 2) - 1
        witness.append(Placement(rid, round(x * 2), round(y * 2), round(w * 2), round(dr * 2), (round(x * 2), ay)))
    order = [rid for _, rid in sorted(zip(placed, ids), key=lambda t: (t[0][4], t[0][0]))]
    for p, q in zip(order, order[1:]):
        if rng.random() < 0.5:
            relations.append([p, q, rng.choice((1, 2, 3))])
    # A few required neighbours: consecutive rooms of one bay in the witness.
    bays = {}
    for (x, y, w, dr, side), rid in zip(placed, ids):
        bays.setdefault((side, next(i for i, (a, b) in enumerate(spans) if a <= x < b)), []).append((x, rid))
    for key in sorted(bays):
        group = [rid for _, rid in sorted(bays[key])]
        if len(group) >= 2 and rng.random() < 0.5:
            required.append(sorted(group[:2]))
    rooms.sort(key=lambda r: r["id"])
    design = {"id": f"blocks-{canonical_hash([list(root), fill, salt])[:12]}",
              "source_kind": "declared_concept_design", "units": "m", "delta_m": 0.5,
              "boundary": rect(0, 0, L, W), "circulation": hall, "exclusions": [rect(0, 0, 0.5, 0.5)],
              "access_points_m": [[0.25, cy + 0.25], [L - 0.25, cy + CORRIDOR_M - 0.25]],
              "rooms": rooms, "relations": sorted(relations), "required": sorted(required), "forbidden": []}
    project = {"version": NETWORK_VERSION, "design": design,
               "requirements": {"rule_version": "metric-engineering-v1", "basis": "declared_project_requirements",
                                "corridor_min_width_m": CORRIDOR_M, "zones": {}, "rooms": dict(sorted(rules.items()))},
               "corridor_segments": segments}
    c = compile_project(project)
    witness = tuple(sorted(witness))
    if not c.validate(witness)["engineering_pass"]:
        raise ValueError("constructive witness invalid")
    area = sum(w * dr for _, _, w, dr, _ in placed)
    s = c.scenario
    return project, {"rooms": len(placed), "fill": fill, "root": [L, d0, d1, list(branches)],
                     "occupancy": area / c.mapping["available_continuous_area_m2"],
                     "grid_cells": s.width * s.height, "project_sha256": canonical_hash(project)}, witness
