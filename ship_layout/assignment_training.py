"""Train the room-to-block assignment prior (research code, not shipped).

Training data are synthetic witness-feasible decks from two generators, on
randomly drawn roots with salts disjoint from every evaluation instance:

* ``block_family``: off-centre corridor, heterogeneous room depths, rotation;
* ``difficulty_study`` free mode: rooms that fill their bay's depth.

The label of a room is the block its constructive witness puts it in. Several
blocks can be right for one room, so the target is a distribution and the
loss is the cross-entropy of the witness block among the room's candidate
blocks. Instances are split into training and validation by instance;
early stopping uses validation loss. Seeds, data hash and metrics are written
next to the checkpoint.
"""
import argparse, hashlib, json, multiprocessing, os, time
from pathlib import Path
from random import Random

from .assignment_model import FEATURE_VERSION, build_network, features, room_log_softmax, tensors

VERSION = "assignment-training-v1"
SALT_BASE = 100_000  # evaluation instances use salts below 1,000


def draw_root(rng, family):
    """A random deck root on the 0.5 m grid."""
    n_branch = rng.randint(1, 5)
    span = rng.choice([x / 2 for x in range(20, 41)])  # 10..20 m between branches
    xs, x = [], 0.0
    for _ in range(n_branch):
        x += span + rng.choice([0, 0.5, 1.0, 1.5, 2.0])
        xs.append(x)
        x += 2.0
    length = x + span
    if family == "blocks":
        d0 = rng.choice([x / 2 for x in range(8, 17)])  # 4..8 m
        d1 = rng.choice([x / 2 for x in range(8, 17)])
        return (length, d0, d1, tuple(xs))
    width = rng.choice([x for x in range(10, 17, 2)])
    return (length, width, tuple(xs))


def make(task):
    """One training instance: (features, labels) or None if the drawn deck is unusable."""
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from time import perf_counter
    from .concept_project import compile_project
    from .decompose import Decomposer
    family, salt = task
    rng = Random(f"{VERSION}:{family}:{salt}")
    root = draw_root(rng, family)
    fill = rng.choice((0.85, 0.9, 0.95, 1.0))
    try:
        if family == "blocks":
            from .block_family import instance
            project, meta, witness = instance(root, fill, SALT_BASE + salt)
        else:
            from .difficulty_study import instance_with_witness
            project, meta, witness = instance_with_witness(root, fill, "free", SALT_BASE + salt)
    except ValueError:
        return None
    if not 8 <= meta["rooms"] <= 64:
        return None
    c = compile_project(project)
    dec = Decomposer(c, perf_counter() + 300, workers=1)
    if dec.status is not None:
        return None
    f = features(dec)
    target = {p.room_id: dec.cell_block[(p.x, p.y)] for p in witness}
    labels = []
    for e, (i, j) in enumerate(f["edges"]):
        if target[f["rooms"][i]] == f["blocks"][j]:
            labels.append(e)
    if len(labels) != len(f["rooms"]):
        raise RuntimeError("witness block is not a candidate block")
    return {"family": family, "salt": salt, "root": list(root), "fill": fill, "rooms": meta["rooms"],
            "features": f, "labels": labels}


def build_dataset(out, n_per_family, workers):
    tasks = [(fam, s) for fam in ("blocks", "bays") for s in range(n_per_family)]
    ctx = multiprocessing.get_context("spawn")
    rows = []
    with ctx.Pool(workers) as pool:
        for row in pool.imap(make, tasks, chunksize=4):
            if row is not None:
                rows.append(row)
    blob = json.dumps(rows, sort_keys=True).encode()
    (out / "dataset.json").write_bytes(blob)
    return rows, hashlib.sha256(blob).hexdigest()


def train(rows, out, *, seed=0, epochs=80, hidden=64, rounds=3, lr=1e-3, patience=12):
    import torch
    torch.manual_seed(seed)
    order = list(range(len(rows)))
    Random(seed).shuffle(order)
    n_val = max(1, len(rows) // 5)
    val, tr = [rows[i] for i in order[:n_val]], [rows[i] for i in order[n_val:]]
    prepared = lambda part: [(tensors(r["features"]), torch.tensor(r["labels"]), len(r["features"]["rooms"]))
                             for r in part]
    tr_t, val_t = prepared(tr), prepared(val)
    net = build_network(hidden, rounds)
    opt = torch.optim.Adam(net.parameters(), lr=lr)

    def evaluate(data):
        net.eval()
        loss = hits = n = 0.0
        with torch.no_grad():
            for (rx, bx, ex, src, dst), lab, nr in data:
                lp = room_log_softmax(net(rx, bx, ex, src, dst), src, nr)
                loss += -lp[lab].sum().item()
                # top-1: the label edge has the room's highest probability
                best = torch.full((nr,), -1e30).scatter_reduce(0, src, lp, reduce="amax")
                hits += (lp[lab] >= best[src[lab]] - 1e-9).sum().item()
                n += nr
        return loss / n, hits / n

    history, best, best_state, stale = [], None, None, 0
    for epoch in range(epochs):
        net.train()
        rng = Random(seed * 1000 + epoch)
        idx = list(range(len(tr_t)))
        rng.shuffle(idx)
        for i in idx:
            (rx, bx, ex, src, dst), lab, nr = tr_t[i]
            lp = room_log_softmax(net(rx, bx, ex, src, dst), src, nr)
            loss = -lp[lab].mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        tl, ta = evaluate(tr_t)
        vl, va = evaluate(val_t)
        history.append({"epoch": epoch, "train_loss": tl, "train_top1": ta, "val_loss": vl, "val_top1": va})
        print(f"epoch {epoch:3d} train {tl:.4f}/{ta:.3f} val {vl:.4f}/{va:.3f}", flush=True)
        if best is None or vl < best - 1e-4:
            best, stale = vl, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            stale += 1
            if stale >= patience:
                break
    import io
    buf = io.BytesIO()
    torch.save(best_state, buf)
    blob = buf.getvalue()
    (out / "assignment_model.pt").write_bytes(blob)
    # Baselines on validation: uniform over candidate blocks, and the classical domain prior.
    uniform, prior = _uniform_loss(val), _prior_loss(val)
    return {"hidden": hidden, "rounds": rounds, "lr": lr, "seed": seed, "epochs_run": len(history),
            "best_val_loss": best, "val_uniform_loss": uniform, "val_domain_prior_loss": prior,
            "train_instances": len(tr), "val_instances": len(val), "history": history,
            "sha256": hashlib.sha256(blob).hexdigest()}


def _uniform_loss(rows):
    """Validation cross-entropy of a uniform choice among each room's candidate blocks."""
    from collections import Counter
    from math import log
    total = n = 0.0
    for r in rows:
        count = Counter(i for i, _ in r["features"]["edges"])
        total += sum(log(c) for c in count.values())
        n += len(count)
    return total / n


def _prior_loss(rows):
    """Validation cross-entropy of the classical domain prior (share of a room's rectangles per block)."""
    from math import log
    total = n = 0.0
    for r in rows:
        f = r["features"]
        share = [row[0] for row in f["edge_x"]]  # option_share
        for e in r["labels"]:
            total += -log(max(share[e], 1e-12))
            n += 1
    return total / n


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--per-family", type=int, default=300)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    t = time.time()
    rows, data_sha = build_dataset(a.output, a.per_family, a.workers)
    print(f"dataset {len(rows)} instances in {time.time() - t:.0f}s sha256 {data_sha}", flush=True)
    result = train(rows, a.output, seed=a.seed)
    meta = {"version": VERSION, "feature_version": FEATURE_VERSION, "dataset_sha256": data_sha,
            "dataset_instances": len(rows), "salt_base": SALT_BASE, "per_family": a.per_family,
            **{k: v for k, v in result.items()}}
    (a.output / "assignment_model.json").write_text(json.dumps(meta, indent=1, sort_keys=True), encoding="utf-8")
    print("TRAINING " + json.dumps({k: v for k, v in meta.items() if k != "history"}), flush=True)


if __name__ == "__main__":
    main()
