"""The chain from the twin to erg's command: tokens, the two models as dyne wrote them, the stand-in controller.

Token of a patch: (c0, c1, c2, seen), docs/design/2027-01-01-demo.md section 4. Written by an AI assistant (Claude Code),
2027-01-01.
"""
import json
import math
from pathlib import Path

import torch

import world as w

CAP = 0.6
EVERY = 5                       # frames between the frames the prediction reads (0.5 s)

# A patch's centre is a cell's centre, so the distance splits into columns and rows (offsets of up to 6 cells = 0.6 m).
_off = torch.arange(-6, 7)
_sq = (_off ** 2).float()
_col = 3 * torch.arange(w.PX) + 1 + _off[:, None]           # (13, PX)
_row = 3 * torch.arange(w.PY) + 1 + _off[:, None]           # (13, PY)


def clearance(occupied):
    """(n, cells) of 0 or 1 -> (n, patches): distance to the nearest occupied cell, capped, as a share of the cap."""
    far = 1e4 * (occupied <= 0.5).float().reshape(-1, w.NY, w.NX)
    far = torch.nn.functional.pad(far, (6, 6, 6, 6), value=1e4)
    along = far[:, :, 6 + _col[0]] + _sq[0]
    for k in range(1, 13):
        along = torch.minimum(along, far[:, :, 6 + _col[k]] + _sq[k])
    best = along[:, 6 + _row[0]] + _sq[0]
    for k in range(1, 13):
        best = torch.minimum(best, along[:, 6 + _row[k]] + _sq[k])
    return ((best.sqrt() * w.CELL - w.CELL / 2).clamp(0, CAP) / CAP).reshape(len(occupied), -1)


def plain_tokens(now, one, two, seen):
    return torch.stack([clearance(now), clearance(one), clearance(two), w.to_patches(seen).mean(-1)], -1)


class SnModel:
    """A converted model read from dyne's output directory and run here (crates/dyne-split/src/sn/model.rs): the same
    formulas, in f32 tensors and in another order of additions, so equal within rounding and not bit for bit."""

    def __init__(self, out):
        out = Path(out)
        self.plan = json.loads((out / "plan.json").read_text())
        part = lambda k: json.loads((out / "parts" / f"part-{k:04d}.weights.json").read_text())
        layout = json.loads((out / "layout.json").read_text())
        file = out / "global.json"                                  # missing for a model trained without one: then its correction is zero
        glob = json.loads(file.read_text()) if file.exists() else dict(summary_dimension=1, hidden=1, own=[0], mean=[0], bias=[0], out=[0])
        assert layout["rounds"] == 1 and layout["inputs_without_place"] == 0 and layout["weights_shared_because"] == "trained"
        num = lambda v, *shape: torch.tensor([float(a) for a in v], dtype=torch.float32).reshape(*shape)
        weights = part(0)
        net = weights["local"]["weights"]
        dense = lambda l: (num(l["w"], l["n_out"], l["n_in"]), num(l["bias"], -1))
        (self.w1, self.b1), = [dense(l) for l in net["phi"]]
        (self.w2, self.b2), (self.w3, self.b3) = [dense(l) for l in net["psi"]]
        self.rel_scale = float(net["rel_scale"])
        k, h = glob["summary_dimension"], glob["hidden"]
        self.proj = num(weights["summary"] or [0] * weights["values_in"], k, -1).T                      # (values_in, k)
        self.g_own, self.g_mean = num(glob["own"], h, k), num(glob["mean"], h, k)
        self.g_bias, self.g_out = num(glob["bias"], -1), num(glob["out"], -1)
        self.pos = torch.tensor([[float(c) for c in p] for p in layout["positions"]])
        self.boundary = torch.tensor(layout["boundary"], dtype=torch.float32)
        self.outside = torch.zeros(len(self.pos), weights["values_out"])
        self.part = torch.zeros(len(self.pos), dtype=torch.long)
        for p in self.plan["parts"]:
            for first, last in p["units"]:
                self.part[first:last + 1] = p["id"]          # both ends belong to the range
        assert sum(b - a + 1 for p in self.plan["parts"] for a, b in p["units"]) == len(self.pos)
        places = json.loads((out / "neighbors.json").read_text())["places"]
        self.adj = torch.tensor([(i, j) for i, list_ in enumerate(places) for j in list_]).T

    def forward(self, x):
        """x: (n, patches, values_in) -> (n, patches, values_out)."""
        P, k = len(self.part), int(self.part.max()) + 1
        one = torch.nn.functional.one_hot(self.part, k).float()          # (P, parts)
        s = torch.einsum("npc,ck->npk", x, self.proj)
        s = torch.einsum("npk,pq->nqk", s, one) / one.sum(0)[:, None]
        mean = s.mean(1, keepdim=True)
        g = torch.tanh(s @ self.g_own.T + mean @ self.g_mean.T + self.g_bias) @ self.g_out   # (n, parts)
        i, j = self.adj
        rel = ((self.pos[j] - self.pos[i]) / self.rel_scale).expand(len(x), -1, -1)
        m = torch.tanh(torch.cat([x[:, i], x[:, j], rel], -1) @ self.w1.T + self.b1)
        total = torch.zeros(len(x), P, m.shape[-1]).index_add_(1, i, m)
        extra = torch.cat([self.boundary[:, None], self.outside], -1).expand(len(x), -1, -1)
        q = torch.cat([x, total, extra, g[:, self.part, None]], -1)
        return torch.tanh(q @ self.w2.T + self.b2) @ self.w3.T + self.b3


class Controller:
    """The stand-in: not learned, the same in every condition. It reads tokens only, and the walls and the goal."""

    def __init__(self):
        f, l, t = torch.meshgrid(torch.tensor([0.0, 0.05, 0.10, 0.15]), torch.tensor([-0.05, 0.0, 0.05]), torch.tensor([-0.3, 0.0, 0.3]), indexing="ij")
        self.cmd = torch.stack([f.reshape(-1), l.reshape(-1), t.reshape(-1)], -1)          # (36, 3)
        p, yaw, path = torch.zeros(len(self.cmd), 2), torch.zeros(len(self.cmd)), []
        for _ in range(20):
            c, s = yaw.cos(), yaw.sin()
            p = p + 0.1 * torch.stack([c * self.cmd[:, 0] - s * self.cmd[:, 1], s * self.cmd[:, 0] + c * self.cmd[:, 1]], -1)
            yaw = yaw + 0.1 * self.cmd[:, 2]
            path.append(p)
        self.path = torch.stack([path[4], path[9], path[14], path[19]], 1)                 # (36, 4 times, 2)
        self.turned = yaw

    @staticmethod
    def look(field, p):
        """Bilinear lookup of (n, patches, c) at (n, ..., 2)."""
        u = (p[..., 0] / (3 * w.CELL) - 0.5).clamp(0, w.PX - 1.001)
        v = (p[..., 1] / (3 * w.CELL) - 0.5).clamp(0, w.PY - 1.001)
        i, j = u.floor().long(), v.floor().long()
        a, b = (u - i)[..., None], (v - j)[..., None]
        n = len(field)
        at = lambda i, j: field.gather(1, (j * w.PX + i).reshape(n, -1, 1).expand(-1, -1, field.shape[-1])).reshape(*i.shape, -1)
        return (1 - a) * (1 - b) * at(i, j) + a * (1 - b) * at(i + 1, j) + (1 - a) * b * at(i, j + 1) + a * b * at(i + 1, j + 1)

    @staticmethod
    def route(tok, goal):
        """Distance to go (m) from every patch, around patches that are blocked now."""
        n = len(tok)
        cost = 1 + 30 * (tok[..., 0] * CAP < w.ERG_R).float() + 0.3 * (1 - tok[..., 3])
        cost = cost.reshape(n, 1, w.PY, w.PX)
        go = (w.PATCHES - goal[:, None]).norm(dim=-1).reshape(n, 1, w.PY, w.PX)
        v = torch.where(go < 0.22, go, torch.tensor(1e3))
        pad = torch.nn.functional.pad
        for _ in range(26):
            b = pad(v, (1, 1, 1, 1), value=1e3)
            side = torch.stack([b[:, :, 1:-1, :-2], b[:, :, 1:-1, 2:], b[:, :, :-2, 1:-1], b[:, :, 2:, 1:-1]]).min(0).values + 0.3 * cost
            diag = torch.stack([b[:, :, :-2, :-2], b[:, :, :-2, 2:], b[:, :, 2:, :-2], b[:, :, 2:, 2:]]).min(0).values + 0.424 * cost
            v = torch.minimum(v, torch.minimum(side, diag))
        return v.reshape(n, -1)

    def __call__(self, tok, erg, yaw, goal):
        c, s = yaw.cos()[:, None, None], yaw.sin()[:, None, None]
        q = self.path
        p = erg[:, None, None] + torch.stack([c * q[..., 0] - s * q[..., 1], s * q[..., 0] + c * q[..., 1]], -1)  # (n, 36, 4, 2)
        k = self.look(tok[..., :3], p) * CAP                                       # (n, 36, 4, 3)
        gap = torch.stack([(k[:, :, 0, 0] + k[:, :, 0, 1]) / 2, k[:, :, 1, 1], (k[:, :, 2, 1] + k[:, :, 2, 2]) / 2, k[:, :, 3, 2]], -1)
        to_wall = torch.stack([p[..., 0], w.W - p[..., 0], p[..., 1], w.H - p[..., 1]], -1).min(-1).values
        risk = (0.28 - gap).clamp(min=0).sum(-1) * 4 + (0.22 - to_wall).clamp(min=0).sum(-1) * 2
        v = self.route(tok, goal)[..., None].clamp(max=60)
        end = self.look(v, p[:, :, 3])[..., 0]
        # the way down the route from here, for the heading
        e = 0.3
        at = lambda dx, dy: self.look(v, erg[:, None] + torch.tensor([dx, dy]))[:, 0, 0]
        want = torch.atan2(at(0, -e) - at(0, e), at(-e, 0) - at(e, 0))
        near = (goal - erg).norm(dim=-1) < 0.5
        line = torch.atan2(goal[:, 1] - erg[:, 1], goal[:, 0] - erg[:, 0])
        want = torch.where(near, line, want)
        straight = (p[:, :, 3] - goal[:, None]).norm(dim=-1)
        end = torch.where(near[:, None], straight, end)
        heading = 0.15 * (1 - torch.cos(yaw[:, None] + self.turned - want[:, None]))
        return self.cmd[(end + heading + risk).argmin(1)]
