"""Experiment 3, open loop: when does each method say that erg's way will be blocked?

    python sim/warn.py data OUT.npy [--approach | --small]       training pairs for dyne
    python sim/warn.py roll OUT.npz --seed S --n N [--model DIR] [--approach-model DIR] [--small-model DIR]
    python sim/warn.py score ROLL.npz ... --tune ROLL.npz ...    the record's measures

erg walks on along its way whatever happens; a method's score is the highest predicted occupancy where erg will be. Conditions:
docs/design/2027-01-01-experiment-3-timing.md. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import argparse
import math

import numpy as np
import torch

import chain
import person as P
import world as w

HORIZONS = (0.5, 1.0, 1.5, 2.0, 3.0)
BACK = (8, 15)                       # frames: 0.52 s and 0.98 s
NEAR = w.ERG_R + 0.10               # a cell whose middle is this near to erg's centre counts as in its way
REACH = 0.45                         # m, a person this near to a thing stands at it
RULE = 0.9                           # m around such a thing is possibly blocked


def disc(radius):
    k = int(radius / w.CELL)
    y, x = torch.meshgrid(torch.arange(-k, k + 1), torch.arange(-k, k + 1), indexing="ij")
    return [(int(a), int(b)) for a, b in zip(x.reshape(-1), y.reshape(-1)) if (a * a + b * b) * w.CELL ** 2 <= radius ** 2 + 1e-9]


def spread(field, radius, low=False):
    """The highest (lowest) value within a radius of every cell."""
    f = -field if low else field
    k = int(radius / w.CELL)
    g = torch.nn.functional.pad(f.reshape(-1, w.NY, w.NX), (k, k, k, k), value=-1e9)
    out = None
    for dx, dy in disc(radius):
        s = g[:, k + dy:k + dy + w.NY, k + dx:k + dx + w.NX]
        out = s.clone() if out is None else torch.maximum(out, s)
    out = out.reshape(field.shape)
    return -out if low else out


class Seen:
    """What the room's devices keep of the past besides the evidence: since when a cell has been occupied, and whether it
    was clearly free shortly before. Cells on the outline of a standing thing waver and never were; a person who walks up changes free cells."""

    def __init__(self, n):
        c = (n, w.NX * w.NY)
        self.since, self.free_at, self.came = torch.full(c, float("inf")), torch.full(c, -99.0), torch.zeros(c, dtype=torch.bool)

    def update(self, now, t):
        new = (now > 0.5) & self.since.isinf()
        self.came = torch.where(new, t - self.free_at < 1.5, self.came)
        self.since = torch.where(new, torch.tensor(float(t)), torch.where(now < 0.3, torch.tensor(float("inf")), self.since))
        self.free_at = torch.where(now < 0.02, torch.tensor(float(t)), self.free_at)
        there = ~self.since.isinf()
        age = torch.where(there, t - self.since, torch.tensor(-1.0))
        self.old = there & ~self.came & (age > 2.0)
        self.arrived = there & self.came
        stands = spread(torch.where(there & ~self.came, age, torch.tensor(-1.0)), 0.3) > 2.0      # a thing that was there before
        arrived = spread(torch.where(there & self.came, age, torch.tensor(-1.0)), REACH)
        return torch.where(stands & (arrived > 0.1), arrived, torch.tensor(0.0))     # s that somebody has stood at the thing here, 0 if nobody


def shifts(now, before, R=6):
    """For every patch the shift (cells, up to R along x and y, in 0.52 s) that maps the earlier picture of its surroundings (0.9 m) best on the
    present one: (n, patches) twice."""
    n = len(now)
    a = now.reshape(n, 1, w.NY, w.NX)
    b = torch.nn.functional.pad(before.reshape(n, 1, w.NY, w.NX), (R, R, R, R))
    best, sx, sy = torch.full((n, w.N_PATCH), 1e9), torch.zeros(n, w.N_PATCH), torch.zeros(n, w.N_PATCH)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            e = (a - b[:, :, R - dy:R - dy + w.NY, R - dx:R - dx + w.NX]) ** 2
            e = torch.nn.functional.avg_pool2d(e, 9, stride=3, padding=3, count_include_pad=False).reshape(n, -1) + 2e-4 * math.hypot(dx, dy)
            take = e < best
            best, sx, sy = torch.where(take, e, best), torch.where(take, float(dx), sx), torch.where(take, float(dy), sy)
    return sx, sy


def constant_velocity(now, before, R=6, most=None):
    """Every patch with something in it is moved on with its shift. most: cells, nothing is moved farther than that along x or y."""
    return moved(now, *shifts(now, before, R), most)


def moved(now, sx, sy, most=None):
    n, occ = len(now), w.to_patches(now)
    cell = w.to_patches(torch.arange(w.NX * w.NY).float()[None])[0].long()
    ix, iy = cell % w.NX, cell // w.NX
    out = []
    for h in HORIZONS:
        f = h / (BACK[0] * P.DT)
        mx, my = ((s[..., None] * f).round().clamp(-(most or 99), most or 99) for s in (sx, sy))
        jx, jy = (ix + mx).long(), (iy + my).long()
        ok = (jx >= 0) & (jx < w.NX) & (jy >= 0) & (jy < w.NY)
        to = (jy.clamp(0, w.NY - 1) * w.NX + jx.clamp(0, w.NX - 1)).reshape(n, -1)
        out.append(torch.zeros(n, w.NX * w.NY).scatter_reduce_(1, to, (occ * ok).reshape(n, -1), "amax"))
    return out


def inputs(frames, dwell, approach, small):
    past = [w.to_patches(frames[i]) for i in (-1, -1 - BACK[0], -1 - BACK[1])]
    if small:
        return torch.stack([p.amax(-1) for p in past], -1)
    x = torch.cat(past, -1)
    return torch.cat([x, (w.to_patches(dwell).amax(-1, keepdim=True) / 3).clamp(max=1)], -1) if approach else x


def frames_of(wd, seen, believed=None, perfect=False):
    """believed: where erg is thought to be (its true place if None). perfect: the true state in place of the twin."""
    frame = wd.sense(wd.erg if believed is None else believed)
    now = wd.occupied(wd.t) if perfect else wd.twin()[0]
    return frame, now, seen.update(now, wd.t)


def data(a):
    n, rows = 400, []
    wd, seen, frames = P.Person(n, 2000 + a.seed), Seen(n), []
    last = int((P.LENGTH - max(HORIZONS)) / P.DT)
    for k in range(last):
        _, now, dwell = frames_of(wd, seen)
        frames = (frames + [now])[-16:]
        if k >= 46 and (k - 46) % 12 == 0:
            y = [w.to_patches(wd.occupied(wd.t + h)) for h in HORIZONS]
            y = torch.stack([y[1].amax(-1), y[3].amax(-1)], -1) if a.small else torch.cat(y, -1)
            rows.append(torch.cat([inputs(frames, dwell, a.approach, a.small).reshape(n, -1), y.reshape(n, -1)], 1))
        wd.step_time()
    v_in, v_out = (3, 2) if a.small else (27 + a.approach, 45)
    all_ = torch.stack(rows, 1).reshape(n * len(rows), -1).numpy().astype(np.float32)
    np.save(a.out[0], all_)
    open(a.out[0].replace(".npy", ".txt"), "w").write(f"input places 0 {w.N_PATCH} {v_in}\noutput places 0 {w.N_PATCH} {v_out}\n")
    print(a.out[0], all_.shape)


def roll(a):
    n = a.n
    wd, seen, frames = P.Person(n, a.seed), Seen(n), []
    models = {"model": a.model, "model with approach": a.approach_model, "small model": a.small_model}
    models = {k: chain.SnModel(v) for k, v in models.items() if v}
    score = {k: [] for k in ["last value", "constant velocity", "rule", *models]}
    for k in range(int(P.LENGTH / P.DT)):
        _, now, dwell = frames_of(wd, seen)
        frames = (frames + [now])[-16:]
        if len(frames) == 16 and wd.t >= P.WARM:
            maps = {"last value": [now] * 5, "constant velocity": constant_velocity(now, frames[-1 - BACK[0]]),
                    "rule": [spread((dwell > 0).float(), RULE)] * 5}
            for name, m in models.items():
                q = m.forward(inputs(frames, dwell, name == "model with approach", name == "small model"))
                if name == "small model":                     # a patch's value for all its cells, +1 s and +2 s; the nearer one before 1.5 s
                    c = [w.to_cells(q[..., i:i + 1].expand(-1, -1, 9)) for i in (0, 1)]
                    maps[name] = [c[0], c[0], c[1], c[1], c[1]]
                else:
                    maps[name] = [w.to_cells(q[..., 9 * i:9 * i + 9]) for i in range(5)]
            for name, m in maps.items():
                worst, line = torch.zeros(n), []
                # the method's own map only: today's map mixed in, as in the first runs, drowned every prediction
                for h, f in zip(HORIZONS, m):
                    at = (w.CELLS - wd.way(wd.t + h)[:, None]).norm(dim=-1) < NEAR
                    worst = torch.maximum(worst, (f * at).amax(1))
                    line.append(worst)
                score[name].append(torch.stack(line, -1))
        wd.step_time()
    t0 = P.LENGTH / P.DT
    frames_scored = len(score["rule"])
    times = (np.arange(int(t0) - frames_scored, int(t0)) * P.DT).astype(np.float32)
    np.savez_compressed(a.out[0], times=times, blocked=wd.blocked_at().numpy(), start=wd.start.numpy(), moves=wd.moves.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy(),
                        arrive=wd.arrive.numpy(), **{"s:" + k: torch.stack(v, 1).numpy().astype(np.float16) for k, v in score.items()})
    print(a.out[0], n, "episodes")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["data", "roll"])
    p.add_argument("out", nargs="+")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=250)
    p.add_argument("--approach", action="store_true")
    p.add_argument("--small", action="store_true")
    p.add_argument("--model")
    p.add_argument("--approach-model")
    p.add_argument("--small-model")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    {"data": data, "roll": roll}[a.what](a)
