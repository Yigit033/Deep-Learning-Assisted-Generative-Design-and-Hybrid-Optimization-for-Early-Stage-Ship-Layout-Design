"""Room-to-block assignment priors for the decomposition master (inference only).

``decompose.Decomposer`` accepts a ``guide`` that scores every (room, block)
pair; the master then minimises the summed scores among assignments that
satisfy its constraints and cuts. A guide only orders the search: every
reported layout is still solved exactly per block and audited.

Two guides:

* ``domain_prior`` (classical): a room prefers blocks that hold a larger share
  of its admissible rectangles, ``-log(n_rk / n_r)``.
* ``LearnedPrior``: a bipartite graph neural network over rooms and blocks.
  Rooms and blocks exchange messages along their candidate edges, so a room's
  score depends on which other rooms compete for the same block. Its output is
  a distribution over each room's candidate blocks; the score is ``-log p``.

Features are scale-free ratios so one model serves decks of any size.
"""
import hashlib
import json
from math import log
from pathlib import Path

ROOM_FEATURES = ("area_share", "long_side", "short_side", "aspect", "blocks", "required", "relations")
BLOCK_FEATURES = ("size_share", "front_share", "front_per_cell", "area_demand", "front_demand", "rooms", "aspect")
EDGE_FEATURES = ("option_share", "options", "area_need", "front_need", "front_tight", "best_front")
FEATURE_VERSION = "assignment-features-v1"


def domain_prior(dec):
    out = {}
    for rid, per in dec.options.items():
        total = sum(len(v) for v in per.values())
        for k, idxs in per.items():
            out[(rid, k)] = -log(len(idxs) / total)
    return out


def features(dec):
    """Room, block and edge feature rows plus the edge list, from a built ``Decomposer``."""
    s = dec.s
    rooms = sorted(dec.options)
    blocks = sorted({k for per in dec.options.values() for k in per})
    used_cells = sum(dec.sizes[k] for k in blocks) or 1
    used_front = sum(dec.front_size.get(k, 0) for k in blocks) or 1
    by_id = {r.id: r for r in s.rooms}
    req = {r: 0 for r in rooms}
    for a, b in s.required:
        req[a] += 1
        req[b] += 1
    rel = {r: 0.0 for r in rooms}
    for a, b, w in s.relations:
        rel[a] += w
        rel[b] += w
    area = {}
    for (rid, k) in dec.x:
        area[(rid, k)] = min(dec.rects[rid][i][0].w * dec.rects[rid][i][0].h for i in dec.options[rid][k])
    room_rows = []
    for rid in rooms:
        r = by_id[rid]
        long_side = max(max(w, h) for w, h in r.shapes)
        short_side = min(min(w, h) for w, h in r.shapes)
        room_rows.append([r.min_area_cells / used_cells * len(rooms), long_side / max(s.width, s.height) * 10,
                          short_side / max(s.width, s.height) * 10, short_side / long_side,
                          len(dec.options[rid]) / len(blocks), req[rid], rel[rid] / 10])
    block_rows = []
    for k in blocks:
        cand = [rid for rid in rooms if k in dec.options[rid]]
        size, front = dec.sizes[k], max(1, dec.front_size.get(k, 0))
        x0, y0, x1, y1 = dec.bounds[k]
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        block_rows.append([size / used_cells * len(blocks), front / used_front * len(blocks), front / size,
                           sum(area[(r, k)] for r in cand) / size, sum(dec.front_need[(r, k)] for r in cand) / front,
                           len(cand) / len(rooms), min(bw, bh) / max(bw, bh)])
    edges, edge_rows = [], []
    ri, bi = {r: i for i, r in enumerate(rooms)}, {k: i for i, k in enumerate(blocks)}
    for rid in rooms:
        total = sum(len(v) for v in dec.options[rid].values())
        best = min(dec.front_need[(rid, k)] for k in dec.options[rid])
        for k, idxs in sorted(dec.options[rid].items()):
            front = max(1, dec.front_size.get(k, 0))
            edges.append((ri[rid], bi[k]))
            edge_rows.append([len(idxs) / total, log(1 + len(idxs)) / 10, area[(rid, k)] / dec.sizes[k],
                              dec.front_need[(rid, k)] / front, float(dec.front_need[(rid, k)] == best),
                              best / max(1, dec.front_need[(rid, k)])])
    return {"rooms": rooms, "blocks": blocks, "room_x": room_rows, "block_x": block_rows,
            "edges": edges, "edge_x": edge_rows}


def build_network(hidden=64, rounds=3):
    import torch
    from torch import nn

    def mlp(i, o):
        return nn.Sequential(nn.Linear(i, hidden), nn.ReLU(), nn.Linear(hidden, o))

    class Bipartite(nn.Module):
        def __init__(self):
            super().__init__()
            self.room_in = mlp(len(ROOM_FEATURES), hidden)
            self.block_in = mlp(len(BLOCK_FEATURES), hidden)
            self.edge_in = mlp(len(EDGE_FEATURES), hidden)
            self.to_block = nn.ModuleList([mlp(2 * hidden, hidden) for _ in range(rounds)])
            self.to_room = nn.ModuleList([mlp(2 * hidden, hidden) for _ in range(rounds)])
            self.block_up = nn.ModuleList([mlp(2 * hidden, hidden) for _ in range(rounds)])
            self.room_up = nn.ModuleList([mlp(2 * hidden, hidden) for _ in range(rounds)])
            self.edge_up = nn.ModuleList([mlp(3 * hidden, hidden) for _ in range(rounds)])
            self.norm_r = nn.ModuleList([nn.LayerNorm(hidden) for _ in range(rounds)])
            self.norm_b = nn.ModuleList([nn.LayerNorm(hidden) for _ in range(rounds)])
            self.norm_e = nn.ModuleList([nn.LayerNorm(hidden) for _ in range(rounds)])
            self.out = mlp(3 * hidden, 1)

        def forward(self, room_x, block_x, edge_x, src, dst):
            hr, hb, he = self.room_in(room_x), self.block_in(block_x), self.edge_in(edge_x)
            deg_b = torch.zeros(len(hb)).index_add_(0, dst, torch.ones(len(dst))).clamp(min=1).unsqueeze(1)
            deg_r = torch.zeros(len(hr)).index_add_(0, src, torch.ones(len(src))).clamp(min=1).unsqueeze(1)
            for t in range(len(self.to_block)):
                mb = torch.zeros_like(hb).index_add_(0, dst, self.to_block[t](torch.cat([hr[src], he], 1))) / deg_b
                hb = self.norm_b[t](hb + self.block_up[t](torch.cat([hb, mb], 1)))
                mr = torch.zeros_like(hr).index_add_(0, src, self.to_room[t](torch.cat([hb[dst], he], 1))) / deg_r
                hr = self.norm_r[t](hr + self.room_up[t](torch.cat([hr, mr], 1)))
                he = self.norm_e[t](he + self.edge_up[t](torch.cat([hr[src], hb[dst], he], 1)))
            return self.out(torch.cat([hr[src], hb[dst], he], 1)).squeeze(1)

    return Bipartite()


def tensors(f):
    import torch
    src = torch.tensor([e[0] for e in f["edges"]], dtype=torch.long)
    dst = torch.tensor([e[1] for e in f["edges"]], dtype=torch.long)
    return (torch.tensor(f["room_x"], dtype=torch.float32), torch.tensor(f["block_x"], dtype=torch.float32),
            torch.tensor(f["edge_x"], dtype=torch.float32), src, dst)


def room_log_softmax(logits, src, n_rooms):
    """Log-probabilities of each edge within its room's candidate blocks."""
    import torch
    top = torch.full((n_rooms,), -1e30).scatter_reduce(0, src, logits, reduce="amax")
    z = torch.zeros(n_rooms).index_add_(0, src, torch.exp(logits - top[src]))
    return logits - top[src] - torch.log(z[src])


class LearnedPrior:
    """A frozen bipartite GNN; call it as a ``guide``."""

    def __init__(self, directory, *, expected_sha256=None):
        import torch
        directory = Path(directory)
        meta = json.loads((directory / "assignment_model.json").read_text(encoding="utf-8"))
        if meta["feature_version"] != FEATURE_VERSION:
            raise ValueError("assignment model was trained on other features")
        blob = (directory / "assignment_model.pt").read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        if expected_sha256 is not None and digest != expected_sha256:
            raise ValueError("assignment model checksum mismatch")
        self.sha256 = digest
        self.net = build_network(meta["hidden"], meta["rounds"])
        import io
        self.net.load_state_dict(torch.load(io.BytesIO(blob), weights_only=True))
        self.net.eval()

    def __call__(self, dec):
        import torch
        f = features(dec)
        rx, bx, ex, src, dst = tensors(f)
        with torch.no_grad():
            logp = room_log_softmax(self.net(rx, bx, ex, src, dst), src, len(f["rooms"]))
        return {(f["rooms"][i], f["blocks"][j]): -float(lp)
                for (i, j), lp in zip(f["edges"], logp.tolist())}
