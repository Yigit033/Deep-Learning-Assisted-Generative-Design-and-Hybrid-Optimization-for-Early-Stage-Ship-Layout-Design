"""Engine capacity study: how large a deck does the product solve, and how fast?

Synthetic evaluation of the classical ``robust`` strategy only (no learned
guidance). It sets the engine's declared capacity (``model.MAX_ROOMS``,
``model.MAX_CELLS``) from measurements instead of assumptions, and it is the
control for later work on large decks.

Instances come from the difficulty-threshold family (``difficulty_study``): a
central corridor with vertical branches and rooms on both sides, scaled here
from 14 to about 70 rooms. Each is run on the 0.5 m grid it is built on and on
a 0.25 m grid (four times the cells, the grid the deck takeoff uses on real
drawings). Every instance carries a constructive witness that the independent
validator accepts on that grid and that is never shown to the solver, so a
failure is a search failure, not infeasibility.

Each run is a fresh process, so its peak memory is its own.
"""
import argparse, copy, json, multiprocessing, os, platform, statistics, sys, time
from pathlib import Path

from .concept_project import compile_project, generate
from .difficulty_study import instance_with_witness
from .model import Placement
from .suite import canonical_hash

VERSION = "capacity-v1"
# (length m, width m, vertical branch x positions): about 15, 30, 50 and 60 rooms.
ROOTS = ((30, 12, (9, 20)), (60, 14, (12, 28, 44)), (90, 16, (14, 32, 50, 68)),
         (108, 16, (14, 32, 52, 72, 90)))
GRIDS = (0.5, 0.25)
MODES = ("zoned", "free")
FILLS = (0.90, 1.00)
SEEDS = (11, 29)
SECONDS = 60.0
SALT = 7


def project(root, grid, mode, fill, salt=SALT):
    """Return (project, witness, meta) on ``grid``; the witness is validated on that grid."""
    base, meta, coarse = instance_with_witness(root, fill, mode, salt=salt)
    p = copy.deepcopy(base)
    p["design"]["delta_m"] = grid
    c = compile_project(p)
    witness = coarse if grid == 0.5 else _refine(coarse, c, round(0.5 / grid))
    if not c.validate(witness)["engineering_pass"]:
        raise ValueError("constructive witness invalid on this grid")
    s = c.scenario
    return p, witness, {**meta, "grid_m": grid, "grid_cells": s.width * s.height,
                        "project_sha256": canonical_hash(p)}


def _refine(coarse, fine, k):
    """The coarse witness on a grid ``k`` times finer, each room with an admissible door."""
    from .validator import violations
    s = fine.scenario
    out = []
    for p in coarse:
        x, y, w, h = p.x * k, p.y * k, p.w * k, p.h * k
        ax, ay = p.access
        # The coarse door cell covers k x k fine cells; use one that touches the room.
        doors = sorted(c for c in ((ax * k + i, ay * k + j) for i in range(k) for j in range(k))
                       if c in s.corridor and ((x <= c[0] < x + w and c[1] in (y - 1, y + h))
                                               or (y <= c[1] < y + h and c[0] in (x - 1, x + w))))
        door = next((d for d in doors if fine.accepts(Placement(p.room_id, x, y, w, h, d))), None)
        if door is None:
            raise ValueError(f"no admissible door for {p.room_id} on the fine grid")
        out.append(Placement(p.room_id, x, y, w, h, door))
    layout = tuple(sorted(out))
    if violations(s, layout):
        raise ValueError("refined witness violates the grid model")
    return layout


def run_one(task):
    """One solver run in a fresh worker process; returns a result row."""
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    root_i, grid, mode, fill, seed, seconds = task
    p, _, meta = project(ROOTS[root_i], grid, mode, fill)
    t0 = time.perf_counter()
    c, archive, r = generate(p, seconds, seed, None, strategy="robust")
    wall = time.perf_counter() - t0
    if not all(d["audit"]["engineering_pass"] for d in r["designs"]):
        raise RuntimeError("unaudited design returned")
    pack = r["phases"][0]
    return {"root": root_i, "grid_m": grid, "mode": mode, "fill": fill, "seed": seed,
            "rooms": meta["rooms"], "cells": meta["grid_cells"], "occupancy": meta["occupancy"],
            "feasible": r["metrics"]["has_feasible"], "first_s": r["first_feasible_s"],
            "hv": r["metrics"]["normalized_hypervolume"], "designs": len(archive),
            "compile_s": r["compile_s"], "search_s": r["search_elapsed_s"], "audit_s": r["audit_s"],
            "wall_s": wall, "pack_status": pack["status"], "pack_build_s": pack["work"].get("build_s"),
            "pack_rectangles": pack["work"].get("rectangles"), "peak_mib": _peak_mib(), "seconds": seconds}


def _peak_mib():
    import psutil
    m = psutil.Process().memory_info()
    peak = getattr(m, "peak_wset", None)  # Windows
    if peak is None:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024  # Linux reports KiB
    return round(peak / 2**20, 1)


def summarise(rows):
    out = []
    for key in sorted({(r["root"], r["grid_m"], r["mode"]) for r in rows}):
        sub = [r for r in rows if (r["root"], r["grid_m"], r["mode"]) == key]
        out.append({"root": key[0], "grid_m": key[1], "mode": key[2],
                    "rooms": sorted({r["rooms"] for r in sub}), "cells": sub[0]["cells"],
                    "runs": len(sub), "feasible": sum(r["feasible"] for r in sub),
                    "first_s_median": statistics.median(r["first_s"] if r["first_s"] is not None else r["seconds"]
                                                        for r in sub),
                    "first_s_max": max(r["first_s"] if r["first_s"] is not None else r["seconds"] for r in sub),
                    "compile_s_max": max(r["compile_s"] for r in sub),
                    "peak_mib_max": max(r["peak_mib"] for r in sub)})
    return out


def execute(out, workers, seconds=SECONDS):
    out.mkdir(parents=True, exist_ok=False)
    tasks = [(ri, g, m, f, s, seconds) for ri in range(len(ROOTS)) for g in GRIDS for m in MODES
             for f in FILLS for s in SEEDS]
    instances = {}
    for ri, g, m, f, _, _ in tasks:
        key = f"{ri}-{g}-{m}-{f}"
        if key not in instances:
            instances[key] = project(ROOTS[ri], g, m, f)[2]
    protocol = {"version": VERSION, "roots": [list(r) for r in ROOTS], "grids_m": list(GRIDS),
                "modes": list(MODES), "fills": list(FILLS), "seeds": list(SEEDS), "seconds": seconds,
                "strategy": "robust", "learned_guidance": False, "workers": workers,
                "logical_cpus": os.cpu_count(), "python": sys.version.split()[0], "platform": platform.platform(),
                "instances": instances, "source_commit": os.environ.get("GITHUB_SHA", "local"),
                "note": "Synthetic, witness-feasible instances; one fresh process per run. "
                        "Parallel workers share one machine and CP-SAT uses up to 8 threads per run."}
    (out / "protocol.json").write_text(json.dumps(protocol, indent=1, sort_keys=True), encoding="utf-8")
    rows, started = [], time.time()
    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(workers, maxtasksperchild=1) as pool, (out / "runs.jsonl").open("w", encoding="utf-8") as log:
        for row in pool.imap_unordered(run_one, tasks):
            rows.append(row)
            log.write(json.dumps(row, sort_keys=True) + "\n")
            log.flush()
            first = "-" if row["first_s"] is None else f"{row['first_s']:.1f}s"
            print(f"[{len(rows)}/{len(tasks)} {time.time() - started:6.0f}s] rooms={row['rooms']:2d} "
                  f"cells={row['cells']:5d} {row['mode']:5} fill={row['fill']:.2f} first={first} "
                  f"peak={row['peak_mib']:.0f}MiB", flush=True)
    report = {"protocol_sha256": canonical_hash(protocol), "summary": summarise(rows),
              "fitting_performed": False, "real_vessel_validation": False}
    (out / "summary.json").write_text(json.dumps(report, indent=1, sort_keys=True), encoding="utf-8")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--seconds", type=float, default=SECONDS)
    a = p.parse_args()
    report = execute(a.output, a.workers, a.seconds)
    print("CAPACITY_SUMMARY " + json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
