"""Large-deck study: block decomposition, and does a learned assignment prior help?

Synthetic evaluation. Arms, each a full ``concept_project.generate`` run with
the same budget, seed and machine share:

* ``robust``          product default (monolithic exact packing first), the control;
* ``blocks``          exact block decomposition first (``decompose``), no guide;
* ``blocks_prior``    decomposition whose master follows the classical domain prior;
* ``blocks_learned``  decomposition whose master follows the frozen learned prior
                      (``assignment_model.LearnedPrior``, checkpoint hash pinned).

Instances are witness-feasible: ``block_family`` decks (off-centre corridor,
heterogeneous room depths and rotation) and ``bays`` decks, the capacity
study's two largest free-mode roots on 0.5 m and 0.25 m grids, where
``robust`` failed in the capacity study. The ``bays`` programmes use fresh
salts: the decomposition was developed while looking at capacity-v1's failed
instances (salt 7), so those are not reused. Pilot and main roots or salts
are disjoint, and all evaluation salts are disjoint from the training salts of
the learned prior.

Stages: ``pilot`` (classical arms, pilot roots) checks the pipeline; ``run`` is
the frozen main study. Failures count as no design (HV 0) and as the full
budget in time to first design.
"""
import argparse, json, multiprocessing, os, platform, statistics, sys, time
from collections import defaultdict
from pathlib import Path

from .suite import canonical_hash

VERSION = "blocks-study-v1"
SECONDS = 60.0
SEEDS = (11, 29)
FILLS = (0.95, 1.00)
PILOT_FILLS = (1.00,)
# block_family roots: (length, side-0 depth, side-1 depth, branch x); bays roots: capacity_study.ROOTS indices.
PILOT_ROOTS = {"blocks": ((44, 5.5, 4.5, (14, 28)), (72, 4.5, 6.0, (14, 30, 46))), "bays": ((1, 0.5),)}
MAIN_ROOTS = {"blocks": ((40, 5.0, 7.0, (13, 26)), (60, 4.5, 6.5, (12, 28, 44)),
                         (80, 6.0, 4.5, (14, 32, 50, 64)), (96, 5.0, 5.5, (14, 30, 46, 62, 78))),
              "bays": ((2, 0.5), (3, 0.5), (2, 0.25), (3, 0.25))}
BAYS_FILLS = (0.90, 1.00)
METHODS = ("robust", "blocks", "blocks_prior", "blocks_learned")
PILOT_METHODS = ("robust", "blocks", "blocks_prior")

_PRIOR = None


def project(family, root, fill, salt):
    """``blocks``: root is a block_family root. ``bays``: root is (capacity_study.ROOTS index, grid m)."""
    if family == "blocks":
        from .block_family import instance
        p, meta, _ = instance(root, fill, salt)
        return p, meta
    from .capacity_study import ROOTS, project as bays
    ri, grid = root
    p, _, meta = bays(ROOTS[ri], grid, "free", fill, salt)
    return p, meta


def _guide(method, model_dir):
    global _PRIOR
    if method == "blocks_prior":
        from .assignment_model import domain_prior
        return domain_prior
    if method == "blocks_learned":
        if _PRIOR is None:
            import torch
            from .assignment_model import LearnedPrior
            torch.set_num_threads(1)
            meta = json.loads((Path(model_dir) / "assignment_model.json").read_text(encoding="utf-8"))
            _PRIOR = LearnedPrior(model_dir, expected_sha256=meta["sha256"])
        return _PRIOR
    return None


def run_one(task):
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from .concept_project import generate
    family, root, fill, salt, seed, method, seconds, model_dir = task
    p, meta = project(family, root, fill, salt)
    strategy = "robust" if method == "robust" else "blocks"
    t0 = time.perf_counter()
    c, archive, r = generate(p, seconds, seed, None, strategy=strategy, block_guide=_guide(method, model_dir))
    wall = time.perf_counter() - t0
    if not all(d["audit"]["engineering_pass"] for d in r["designs"]):
        raise RuntimeError("unaudited design returned")
    first_phase = r["phases"][0]
    work = first_phase.get("work", {})
    return {"family": family, "root": root if isinstance(root, int) else list(root), "fill": fill,
            "seed": seed, "method": method, "rooms": meta["rooms"], "occupancy": meta["occupancy"],
            "feasible": r["metrics"]["has_feasible"], "first_s": r["first_feasible_s"],
            "hv": r["metrics"]["normalized_hypervolume"], "designs": len(archive), "seconds": seconds,
            "wall_s": wall, "first_phase": first_phase["method"], "first_phase_status": first_phase["status"],
            "cuts": work.get("cuts"), "unproven_cuts": work.get("unproven_cuts"),
            "master_solves": work.get("master_solves"), "sub_solves": work.get("sub_solves"),
            "guide_s": work.get("guide_s"), "phases": [(ph["method"], ph["status"]) for ph in r["phases"]]}


def _first(r):
    return r["first_s"] if r["first_s"] is not None else r["seconds"]


def summarise(rows, methods):
    out = []
    for fam, fill in sorted({(r["family"], r["fill"]) for r in rows}):
        sub = [r for r in rows if r["family"] == fam and r["fill"] == fill]
        entry = {"family": fam, "fill": fill, "methods": {}}
        for m in methods:
            mr = [r for r in sub if r["method"] == m]
            if mr:
                entry["methods"][m] = {"runs": len(mr), "feasible": sum(r["feasible"] for r in mr),
                                       "median_first_s": statistics.median(_first(r) for r in mr),
                                       "mean_hv": statistics.mean(r["hv"] for r in mr)}
        for a, b in (("blocks", "robust"), ("blocks_prior", "blocks"), ("blocks_learned", "blocks"),
                     ("blocks_learned", "blocks_prior")):
            if a in methods and b in methods:
                pa = {(json.dumps(r["root"]), r["seed"]): r for r in sub if r["method"] == a}
                pb = {(json.dumps(r["root"]), r["seed"]): r for r in sub if r["method"] == b}
                per_root = defaultdict(list)
                for key in sorted(pa.keys() & pb.keys()):
                    per_root[key[0]].append((pa[key]["hv"] - pb[key]["hv"], _first(pb[key]) - _first(pa[key])))
                d_hv = [statistics.mean(v[0] for v in vs) for vs in per_root.values()]
                d_t = [statistics.mean(v[1] for v in vs) for vs in per_root.values()]
                if d_hv:
                    entry[f"{a}_vs_{b}"] = {"roots": len(d_hv), "mean_delta_hv": statistics.mean(d_hv),
                                            "root_hv_wins": sum(v > 1e-9 for v in d_hv),
                                            "root_hv_losses": sum(v < -1e-9 for v in d_hv),
                                            "mean_first_s_saved": statistics.mean(d_t)}
        out.append(entry)
    return out


def execute(out, stage, workers, model_dir=None, seconds=SECONDS):
    roots = PILOT_ROOTS if stage == "pilot" else MAIN_ROOTS
    methods = PILOT_METHODS if stage == "pilot" else METHODS
    seeds = SEEDS[:1] if stage == "pilot" else SEEDS
    tasks, instances = [], {}
    for fam, rs in roots.items():
        fills = (PILOT_FILLS if stage == "pilot" else (FILLS if fam == "blocks" else BAYS_FILLS))
        for ri, root in enumerate(rs):
            # Evaluation salts < 1,000; bays salts differ from capacity-v1's 7.
            salt = (1 if stage == "pilot" else 2) + ri + (0 if fam == "blocks" else 20)
            for fill in fills:
                key = f"{fam}-{json.dumps(root)}-{fill}"
                instances[key] = project(fam, root, fill, salt)[1]
                tasks += [(fam, root, fill, salt, seed, m, seconds, str(model_dir) if model_dir else None)
                          for seed in seeds for m in methods]
    out.mkdir(parents=True, exist_ok=False)
    checkpoint = None
    if "blocks_learned" in methods:
        checkpoint = json.loads((Path(model_dir) / "assignment_model.json").read_text(encoding="utf-8"))
        checkpoint = {k: checkpoint[k] for k in ("sha256", "dataset_sha256", "feature_version", "version")}
    protocol = {"version": VERSION, "stage": stage, "roots": {k: [list(r) if not isinstance(r, int) else r for r in v]
                                                             for k, v in roots.items()},
                "methods": list(methods), "seeds": list(seeds), "seconds": seconds, "checkpoint": checkpoint,
                "workers": workers, "logical_cpus": os.cpu_count(), "python": sys.version.split()[0],
                "platform": platform.platform(), "instances": instances,
                "source_commit": os.environ.get("GITHUB_SHA", "local"),
                "note": "Synthetic, witness-feasible instances; one fresh process per run. Failures are HV 0 "
                        "and the full budget in time to first design. No tuning after results."}
    (out / "protocol.json").write_text(json.dumps(protocol, indent=1, sort_keys=True), encoding="utf-8")
    rows, started = [], time.time()
    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(workers, maxtasksperchild=1) as pool, (out / "runs.jsonl").open("w", encoding="utf-8") as log:
        for row in pool.imap_unordered(run_one, tasks):
            rows.append(row)
            log.write(json.dumps(row, sort_keys=True) + "\n")
            log.flush()
            first = "-" if row["first_s"] is None else f"{row['first_s']:.1f}s"
            print(f"[{len(rows)}/{len(tasks)} {time.time() - started:6.0f}s] {row['family']:6} rooms={row['rooms']:2d} "
                  f"fill={row['fill']:.2f} {row['method']:14} first={first} hv={row['hv']:.3f}", flush=True)
    report = {"protocol_sha256": canonical_hash(protocol), "summary": summarise(rows, methods),
              "fitting_performed": False, "real_vessel_validation": False}
    (out / "summary.json").write_text(json.dumps(report, indent=1, sort_keys=True), encoding="utf-8")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("stage", choices=("pilot", "run"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--models", type=Path, help="frozen assignment-model directory (required for run)")
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    if a.stage == "run" and a.models is None:
        p.error("--models is required for the main study")
    report = execute(a.output, a.stage, a.workers, a.models)
    print("BLOCKS_SUMMARY " + json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
