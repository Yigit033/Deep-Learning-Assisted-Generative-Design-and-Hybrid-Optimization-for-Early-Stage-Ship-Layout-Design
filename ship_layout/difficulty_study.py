"""Difficulty-threshold study: at what problem difficulty does learned guidance help?

Synthetic evaluation only. Frozen checkpoints, no fitting, no tuning on results.

Difficulty is controlled on one deck family (a central corridor with vertical
branches, rooms on both sides that must touch the corridor):

* fill  - total room width per bay as a fraction of the bay length. At 1.0 the
          rooms tile their bays exactly with no slack.
* mode  - "zoned": every room is tied to its own bay (an assignment problem);
          "free": no zone restriction, so the solver must also decide which bay
          each room goes to. That is one-dimensional bin packing, NP-hard when tight.

Room widths are heterogeneous. Every instance carries a constructive witness
layout, independently validated, which is never shown to the solver, so an
instance is feasible by construction and a solver failure is a search failure.

Run order: ``pilot`` (classical methods only, separate geometry roots) checks
the declared range spans easy to hard; ``run`` is the frozen main study on
fresh roots and seeds.
"""
import argparse, json, math, os, statistics, time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from random import Random

from .concept_project import NETWORK_VERSION, compile_project, generate
from .engineering_comparison import rect
from .frozen_models import NETWORK_DIGESTS, verify_hashes
from .metric_geometry import polygon
from .model import Placement
from .suite import canonical_hash
from .validator import objectives

VERSION = "difficulty-threshold-v1"
# (length m, width m, vertical branch x positions). Pilot and main roots are disjoint.
PILOT_ROOTS = ((26, 10, (9,)), (34, 12, (11, 23)))
MAIN_ROOTS = ((24, 10, (10,)), (30, 12, (9, 20)), (36, 10, (12, 25)), (42, 14, (13, 28)))
FILLS = (0.70, 0.80, 0.90, 0.95, 1.00)
MODES = ("zoned", "free")
METHODS = ("legacy_classic", "legacy_ai", "repair_classic", "repair_ai")
PILOT_METHODS = ("legacy_classic", "repair_classic")
# Stage "exact" (added after the main run, same instances and seeds): does learned
# guidance still add anything once an exact packing phase is in the portfolio?
EXACT_METHODS = ("robust_classic", "robust_ai")
PILOT_SEEDS = (3,)
MAIN_SEEDS = (11, 29)
SECONDS = 8.0
WIDTHS = tuple(x / 2 for x in range(4, 10))  # 2.0 .. 4.5 m


def _half(x):
    return math.floor(x * 2 + 1e-9) / 2


def _partition(total, rng):
    """Heterogeneous room widths on the 0.5 m grid summing exactly to ``total``."""
    out, rem = [], total
    while rem > 0:
        if rem <= WIDTHS[-1]:
            out.append(rem)
            break
        options = [w for w in WIDTHS if rem - w >= WIDTHS[0]]
        w = rng.choice(options)
        out.append(w)
        rem = round(rem - w, 1)
    return out


def instance(root, fill, mode, salt):
    """Return (project, meta). Raises if the constructive witness is not valid."""
    project, meta, _ = instance_with_witness(root, fill, mode, salt)
    return project, meta


def instance_with_witness(root, fill, mode, salt):
    """Return (project, meta, witness); the witness is never given to a solver."""
    if mode not in MODES or not 0 < fill <= 1:
        raise ValueError("invalid difficulty level")
    from shapely.ops import unary_union
    L, W, branches = root
    cy, cw = W / 2 - 1, 2
    depth = cy - 0.5
    segments = [rect(0, cy, L, cw)] + [rect(x, 0, 2, W) for x in branches]
    hall = {"shell": [list(p) for p in unary_union([polygon(v) for v in segments]).exterior.coords], "holes": []}
    spans = list(zip([0] + [x + 2 for x in branches], list(branches) + [L]))
    rng = Random(canonical_hash([VERSION, list(root), fill, mode, salt]))
    bays, zones = [], {}
    for side in range(2):
        y = 0.5 if side == 0 else cy + cw
        for i, (a, b) in enumerate(spans):
            zone = f"bay-{side}-{i}"
            zones[zone] = rect(a, 0 if side == 0 else cy + cw, b - a, cy)
            capacity = _half(fill * (b - a))
            if capacity < WIDTHS[0]:
                raise ValueError("bay too short for declared fill")
            bays.append((side, zone, a, y, _partition(capacity, rng)))
    count = sum(len(ws) for *_, ws in bays)
    ids = [f"r{k:02d}" for k in range(count)]
    rng.shuffle(ids)  # room IDs never encode witness order
    rooms, rules, witness, relations, required, groups = [], {}, [], [], [], []
    k = 0
    for side, zone, a, y, widths in bays:
        x, group = a, []
        for w in widths:
            rid = ids[k]
            k += 1
            group.append(rid)
            shapes = [[w, depth]] + ([[depth, w]] if w != depth else [])
            rooms.append({"id": rid, "min_area_m2": w * depth, "shapes_m": shapes})
            rules[rid] = {"zone": zone if mode == "zoned" else None, "min_side_m": min(w, depth),
                          "min_contact_m": 1.5, "max_corridor_path_m": L + W}
            access = (round(x * 2), round(cy * 2) if side == 0 else round((cy + cw) * 2) - 1)
            witness.append(Placement(rid, round(x * 2), round(y * 2), round(w * 2), round(depth * 2), access))
            x += w
        relations += [[p, q, 3] for p, q in zip(group, group[1:])]
        if len(group) >= 2:
            required.append(group[:2])
        groups.append(group)
    half = len(groups) // 2
    for i in range(half):
        relations += [[p, q, 2] for p, q in zip(groups[i], groups[i + half])]
    rooms.sort(key=lambda r: r["id"])
    design = {"id": f"difficulty-{canonical_hash([list(root), fill, mode, salt])[:12]}",
              "source_kind": "declared_concept_design", "units": "m", "delta_m": 0.5,
              "boundary": rect(0, 0, L, W), "circulation": hall, "exclusions": [rect(0, 0, 0.5, 0.5)],
              "access_points_m": [[0.25, cy + 0.25], [L - 0.25, cy + cw - 0.25]],
              "rooms": rooms, "relations": sorted(relations), "required": sorted(required), "forbidden": []}
    project = {"version": NETWORK_VERSION, "design": design,
               "requirements": {"rule_version": "metric-engineering-v1", "basis": "declared_project_requirements",
                                "corridor_min_width_m": 2, "zones": zones if mode == "zoned" else {},
                                "rooms": dict(sorted(rules.items()))},
               "corridor_segments": segments}
    c = compile_project(project)
    witness = tuple(sorted(witness))
    audit = c.validate(witness)
    if not audit["engineering_pass"]:
        raise ValueError("constructive witness invalid")
    area = sum(r["area_m2"] for r in audit["rooms"])
    return project, {"rooms": count, "fill": fill, "mode": mode, "root": list(root),
                     "occupancy": area / c.mapping["available_continuous_area_m2"],
                     "grid_cells": c.scenario.width * c.scenario.height,
                     "project_sha256": canonical_hash(project),
                     "witness_objectives": list(objectives(c.scenario, witness))}, witness


_MODELS = None


def _models(models_dir):
    global _MODELS
    if _MODELS is None:
        import torch
        from .network_rankers import NetworkModels
        torch.set_num_threads(1)
        verify_hashes(Path(models_dir), NETWORK_DIGESTS)
        _MODELS = NetworkModels(Path(models_dir), trusted=True)
    return _MODELS


def run_one(task):
    """One solver run in a worker process; returns a result row."""
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    root_i, roots, fill, mode, seed, method, seconds, models_dir = task
    project, meta = instance(roots[root_i], fill, mode, salt=root_i)
    strategy, kind = method.split("_")
    models = _models(models_dir) if kind == "ai" else None
    c, archive, r = generate(project, seconds, seed, models, strategy=strategy)
    if not all(d["audit"]["engineering_pass"] for d in r["designs"]):
        raise RuntimeError("unaudited design returned")
    return {"root": root_i, "fill": fill, "mode": mode, "seed": seed, "method": method,
            "rooms": meta["rooms"], "occupancy": meta["occupancy"],
            "feasible": r["metrics"]["has_feasible"], "hv": r["metrics"]["normalized_hypervolume"],
            "first_s": r["first_feasible_s"], "seconds": seconds, "elapsed_s": r["search_elapsed_s"],
            "ai_calls": sum(p["successful_ai_calls"] for p in r["phases"]), "designs": len(archive)}


def _cell(rows):
    return {"runs": len(rows), "feasible_rate": sum(r["feasible"] for r in rows) / len(rows),
            "mean_hv": statistics.mean(r["hv"] for r in rows),
            # failures count as the full budget (restricted mean time to first feasible)
            "restricted_first_s": statistics.mean(r["first_s"] if r["first_s"] is not None else r["seconds"] for r in rows),
            "ai_calls": sum(r["ai_calls"] for r in rows)}


def summarise(rows, methods):
    levels = sorted({(r["mode"], r["fill"]) for r in rows})
    table = []
    for mode, fill in levels:
        sub = [r for r in rows if r["mode"] == mode and r["fill"] == fill]
        entry = {"mode": mode, "fill": fill, "mean_occupancy": statistics.mean(r["occupancy"] for r in sub),
                 "methods": {m: _cell([r for r in sub if r["method"] == m]) for m in methods}}
        for ai, control in (("legacy_ai", "legacy_classic"), ("repair_ai", "repair_classic"), ("robust_ai", "robust_classic")):
            if ai in methods and control in methods:
                a = {(r["root"], r["seed"]): r for r in sub if r["method"] == ai}
                b = {(r["root"], r["seed"]): r for r in sub if r["method"] == control}
                per_root = defaultdict(list)
                for key in sorted(a):
                    per_root[key[0]].append((a[key]["hv"] - b[key]["hv"],
                                             (b[key]["first_s"] or b[key]["seconds"]) - (a[key]["first_s"] or a[key]["seconds"])))
                d_hv = [statistics.mean(v[0] for v in vs) for vs in per_root.values()]
                d_t = [statistics.mean(v[1] for v in vs) for vs in per_root.values()]
                entry[f"{ai}_vs_{control}"] = {"mean_delta_hv": statistics.mean(d_hv),
                                               "root_wins": sum(v > 1e-9 for v in d_hv),
                                               "root_losses": sum(v < -1e-9 for v in d_hv),
                                               "mean_first_s_saved": statistics.mean(d_t)}
        table.append(entry)
    return table


def execute(out, roots, seeds, methods, models_dir, workers, label):
    out.mkdir(parents=True, exist_ok=False)
    instances = {}
    for ri, root in enumerate(roots):
        for mode in MODES:
            for fill in FILLS:
                _, meta = instance(root, fill, mode, salt=ri)
                instances[f"{ri}-{mode}-{fill}"] = meta
    protocol = {"version": VERSION, "stage": label, "roots": [list(r) for r in roots], "fills": list(FILLS),
                "modes": list(MODES), "methods": list(methods), "seeds": list(seeds), "seconds": SECONDS,
                "checkpoint_hashes": NETWORK_DIGESTS if any(m.endswith("_ai") for m in methods) else None,
                "instances": instances, "source_commit": os.environ.get("GITHUB_SHA", "local"),
                "note": "Synthetic, witness-feasible instances. Frozen checkpoints, no fitting. "
                        "Parallel workers share one machine; budgets are equal per run, not equal total time."}
    (out / "protocol.json").write_text(json.dumps(protocol, indent=1, sort_keys=True), encoding="utf-8")
    tasks = [(ri, roots, fill, mode, seed, m, SECONDS, str(models_dir) if models_dir else None)
             for ri in range(len(roots)) for mode in MODES for fill in FILLS for seed in seeds for m in methods]
    Random(4242).shuffle(tasks)
    rows, started = [], time.time()
    with ProcessPoolExecutor(max_workers=workers) as pool, (out / "runs.jsonl").open("w", encoding="utf-8") as log:
        for fut in as_completed([pool.submit(run_one, t) for t in tasks]):
            row = fut.result()
            rows.append(row)
            log.write(json.dumps(row, sort_keys=True) + "\n")
            log.flush()
            print(f"[{len(rows)}/{len(tasks)} {time.time() - started:6.0f}s] {row['mode']:5} fill={row['fill']:.2f} "
                  f"{row['method']:15} feasible={row['feasible']} hv={row['hv']:.3f}", flush=True)
    report = {"protocol_sha256": canonical_hash(protocol), "summary": summarise(rows, methods),
              "fitting_performed": False, "real_vessel_validation": False}
    (out / "summary.json").write_text(json.dumps(report, indent=1, sort_keys=True), encoding="utf-8")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("stage", choices=("pilot", "run", "exact"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--models", type=Path, help="frozen network-learning model directory (required for run)")
    p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a = p.parse_args()
    if a.stage == "pilot":
        report = execute(a.output, PILOT_ROOTS, PILOT_SEEDS, PILOT_METHODS, None, a.workers, "pilot")
    else:
        if a.models is None:
            p.error("--models is required for the main and exact stages")
        methods = METHODS if a.stage == "run" else EXACT_METHODS
        report = execute(a.output, MAIN_ROOTS, MAIN_SEEDS, methods, a.models, a.workers, a.stage)
    print("DIFFICULTY_SUMMARY " + json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
