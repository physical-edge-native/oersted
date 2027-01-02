"""Experiment 4: constant velocity plus a learned correction (docs/design/2027-01-01-experiment-4-correction.md).

    python sim/correct.py data OUT.npy                  training pairs for dyne
    python sim/correct.py run [OUT.npz] --model DIR --thresholds T --seed S   closed loop
    python sim/correct.py erg --seed S                  who knows where erg is, with the global model and without

Written by an AI assistant (Claude Code), 2027-01-01.
"""
import argparse
import math

import numpy as np
import torch

import chain
import person as P
import walk
import warn as W
import world as w

USED = (0, 1, 2, 3)                 # of warn.HORIZONS: 0.5, 1, 1.5, 2 s
ROOMS = (dict(around=True), dict(around=True, film=True), dict(around=True, film=True, furniture=True))
MOMENTS = 8


def inputs(pictures, dwell, cv):
    """(n, patches, 37)"""
    now, before = pictures[-1], pictures[-1 - W.BACK[0]]
    return torch.cat([w.to_patches(v) for v in (now, before, cv[1], cv[3])] + [(w.to_patches(dwell).amax(-1, keepdim=True) / 3).clamp(max=1)], -1)


class Corrected:
    """What walk.run takes as a prediction. alone: the global model's correction is zero, as when its device is lost."""

    def __init__(self, out, alone=False):
        self.m = chain.SnModel(out)
        if alone:
            self.m.g_out = torch.zeros_like(self.m.g_out)

    def maps(self, pictures, dwell):
        cv = W.constant_velocity(pictures[-1], pictures[-1 - W.BACK[0]])
        q = self.m.forward(inputs(pictures, dwell, cv))
        return [(cv[h] + w.to_cells(q[..., 9 * i:9 * i + 9])).clamp(0, 1) for i, h in enumerate(USED)]


def data(a):
    n, all_ = 400, []
    for room, kw in enumerate(ROOMS):
        wd, seen, pictures = P.Person(n, 3000 + room, **kw), W.Seen(n), []
        g = torch.Generator().manual_seed(3100 + room)
        last = (P.LENGTH - 2.0) / P.DT - 1
        any_ = 16 + (last - 16) * torch.rand(n, MOMENTS, generator=g)
        moving = (wd.start[:, None] - 0.2 + 2.7 * torch.rand(n, MOMENTS, generator=g)) / P.DT
        when = torch.where(wd.moves[:, None] & (torch.arange(MOMENTS) < MOMENTS - 1), moving, any_).clamp(16, last).long()
        rows = torch.zeros(n, MOMENTS, w.N_PATCH * (37 + 36))
        for k in range(int(last) + 1):
            _, now, dwell = W.frames_of(wd, seen)
            pictures = (pictures + [now])[-16:]
            e, m = (when == k).nonzero(as_tuple=True)
            if len(e):
                some = [p[e] for p in pictures]
                cv = W.constant_velocity(some[-1], some[-1 - W.BACK[0]])
                true = [wd.occupied(wd.t + W.HORIZONS[h])[e] for h in USED]
                y = torch.cat([w.to_patches(t - cv[h]) for t, h in zip(true, USED)], -1)
                rows[e, m] = torch.cat([inputs(some, dwell[e], cv).reshape(len(e), -1), y.reshape(len(e), -1)], 1)
            wd.erg = wd.way(wd.t + P.DT)
            wd.t += P.DT
        all_.append(rows)
    # the rooms take turns, so that the last eighth, which dyne sets aside, holds episodes of all three and none that training saw
    out = torch.stack(all_, 1).reshape(-1, w.N_PATCH * (37 + 36)).numpy().astype(np.float32)
    np.save(a.out, out)
    open(a.out.replace(".npy", ".txt"), "w").write(f"input places 0 {w.N_PATCH} 37\noutput places 0 {w.N_PATCH} 36\n")
    print(a.out, out.shape, "mean of the targets", out[:, w.N_PATCH * 37:].mean())


def run(a):
    how = {"no prediction": {}, "constant velocity": dict(predict="constant velocity", threshold=0.3)}
    make = {"old shifts": Old}
    for name in a.also:
        if name.startswith("on the boards"):                  # "on the boards, 700 rows"
            import boards
            make[name] = lambda rows=int(name.split()[3]), whole=name.endswith("one board"): boards.OnBoards(rows, whole)
        how[name] = dict(predict=None if name in make else name, threshold=0.3)
    for t in a.thresholds:
        how[f"corrected at {t:g}"] = dict(predict=Corrected(a.model), threshold=t)
        if a.alone:
            how[f"corrected at {t:g}, global correction zero"] = dict(predict=Corrected(a.model, True), threshold=t)
        if a.without:
            how[f"trained without a global model, at {t:g}"] = dict(predict=Corrected(a.without), threshold=t)
    out = {}
    for policy in ["the same at 0.10 m/s"] + ["rule, at 0.10 m/s"] * a.rule:
        for name, kw in how.items():
            if name in make:
                kw["predict"] = make[name]()                  # every run begins without a past
            r, wd = walk.run(policy, a.n, a.seed, a.film or a.furniture, furniture=a.furniture, **kw)
            out.update({f"{policy} / {name}:{k}": v.numpy() for k, v in r.items()})
            if hasattr(kw.get("predict"), "counted"):
                print("   board steps, with patches left over, with shifts too old, such patches:", kw["predict"].counted())
            into = wd.moves & (wd.along == 0)
            print(f"{policy} / {name}: contact {100 * r['hit'][into].float().mean():.1f} % of {int(into.sum())}, stood {r['stood'][~into].mean():.2f} s, way {r['walked'][~into].mean():.2f} m", flush=True)
    out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


def shares(frame, p, erg_r=w.ERG_R, gate=0.10):
    """What every board finds in its own readings near p, the place it believes erg to be: (n, boards, 2) sums and (n, boards) counts."""
    pos, th, r, nothing = frame
    hit = pos[:, None] + r[..., None] * torch.stack([th.cos(), th.sin()], -1)
    d = p[:, :, None] - hit
    far = d.norm(dim=-1).clamp(min=1e-6)
    off = erg_r - far
    use = ((off.abs() < gate) & ~nothing).float()
    return (d / far[..., None] * (off * use)[..., None]).sum(2), use.sum(2)


class Old:
    """Constant velocity, at most 1.2 m, as a board can manage it (dyne#656): occupancy in one byte, and shifts that are from `late` to
    `late + every - 1` frames old, because a step's time does not suffice for all patches and a neighbour's shift arrives one step later."""

    def __init__(self, late=2, every=4):
        self.late, self.every, self.k, self.found = late, every, 0, None

    def maps(self, pictures, dwell):
        byte = [(p * 255).round() / 255 for p in (pictures[-1], pictures[-1 - self.late], pictures[-1 - self.late - W.BACK[0]])]
        if self.found is None or self.k % self.every == 0:
            self.found = W.shifts(byte[1], byte[2])
        self.k += 1
        return W.moved(byte[0], *self.found, 12)


class Finder:
    """The global model that finds erg, as device/find_erg.c: one place for all boards."""

    def __init__(self, start, seed):
        self.at = start + 0.02 * torch.randn(start.shape, generator=torch.Generator().manual_seed(seed))
        self.v = torch.zeros_like(self.at)

    def update(self, frame, at=None, heard=None):
        """at: (n, boards, 2), the place every board measured from, if not the one known here. heard: (n, boards), whose share arrived."""
        b = self.at[:, None].expand(-1, frame[2].shape[1], -1) if at is None else at
        s, c = shares(frame, b)
        if at is not None:                                 # a board that measured from an old place: its share is turned into one from here
            s = s + (at - self.at[:, None]) / 1.5 * c[..., None]
        if heard is not None:
            s, c = s * heard[..., None], c * heard
        total = c.sum(1)
        fix = (1.5 * s.sum(1) / total.clamp(min=1)[:, None]) * (total >= 2)[:, None]
        self.at = self.at + 0.4 * fix
        self.v = (self.v + 0.3 * fix).clamp(-0.16, 0.16) * 0.98

    def walk_on(self, told=None, side=None):
        self.at = self.at + self.v * P.DT


def statements(frame, at, behind=0.075, band=0.20):
    """What every board says about erg's place from its own readings, measured from `at` (n, boards, 2): each reading says that erg's middle is
    `behind` m behind the point measured; surely along the ray, less surely across it, as a zone is wide. -> weights (n, boards, 2, 2), of which
    three numbers differ, and weighted corrections (n, boards, 2): five numbers a board sends."""
    pos, th, r, nothing = frame
    u = torch.stack([th.cos(), th.sin()], -1)                                  # (boards, zones, 2)
    across = torch.stack([-u[..., 1], u[..., 0]], -1)
    off = pos[:, None] + (r[..., None] + behind) * u - at[:, :, None]
    use = ((off.norm(dim=-1) < band) & ~nothing).float()
    along, side = use / 0.05 ** 2, use / (0.05 ** 2 + (0.05 * r) ** 2)
    W = torch.einsum("nbz,bzi,bzj->nbij", along, u, u) + torch.einsum("nbz,bzi,bzj->nbij", side, across, across)
    y = torch.einsum("nbz,bzi->nbi", along * (off * u).sum(-1), u) + torch.einsum("nbz,bzi->nbi", side * (off * across).sum(-1), across)
    return W, y


class Told:
    """The global model for erg's real shape (experiment 9): adds up the boards' statements and moves erg's place on with the speed it was told to
    walk. share: how much of that speed erg really walks; an assumption."""

    def __init__(self, start, seed, share=1.0):
        self.at = start + 0.02 * torch.randn(start.shape, generator=torch.Generator().manual_seed(seed))
        self.v, self.share = torch.zeros_like(self.at), share

    def update(self, frame, at=None, heard=None):
        b = self.at[:, None].expand(-1, frame[2].shape[1], -1) if at is None else at
        W, y = statements(frame, b)
        y = y + torch.einsum("nbij,nbj->nbi", W, b - self.at[:, None])         # measured from an old place: turned into one from here
        if heard is not None:
            W, y = W * heard[..., None, None], y * heard[..., None]
        fix = torch.linalg.solve(W.sum(1) + 300.0 * torch.eye(2), y.sum(1))
        self.at = self.at + 0.03 * fix
        self.v = (self.v + 0.0005 / 0.065 * fix).clamp(-0.16, 0.16) * 0.98

    def walk_on(self, told=None, side=None):
        """told: m/s forward, along -x; side: m/s to erg's left, along -y."""
        none = torch.zeros(len(self.at))
        ahead = -torch.stack([none if told is None else told, none if side is None else side], -1)
        self.at = self.at + (self.v + self.share * ahead) * P.DT


def erg(a):
    """Every board keeps its own belief. With the global model all get the same correction from the sums of all; without, each from its own readings,
    or from its own and its neighbours' (along each wall and straight across; the seventh with the two at its end)."""
    w.SENSORS = walk.SIX + [(0.35, 0.7, 0)]
    out, links = {}, torch.eye(len(w.SENSORS))
    for i, j in ((0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5), (0, 6), (3, 6)):
        links[i, j] = links[j, i] = 1
    for name in ("with the global model", "each board and its neighbours", "each board alone"):
        wd = P.Person(a.n, a.seed, around=True, film=True, furniture=a.furniture)
        boards = len(w.SENSORS)
        g = torch.Generator().manual_seed(a.seed)
        b = (wd.erg + 0.02 * torch.randn(a.n, 2, generator=g))[:, None].expand(-1, boards, -1).clone()
        v, x, good = torch.zeros_like(b), torch.full((a.n,), 3.6), []
        for _ in range(int(P.LENGTH / P.DT)):
            s, c = shares(wd.sense(wd.erg), b)
            if name != "with the global model":
                heard = links if "neighbours" in name else torch.eye(boards)
                s, c = torch.einsum("ij,njk->nik", heard, s), c @ heard
                fix, ok = 1.5 * s / c.clamp(min=1)[..., None], c >= 2
            else:
                total = c.sum(1)
                fix = (1.5 * s.sum(1) / total.clamp(min=1)[:, None])[:, None].expand_as(b)
                ok = (total >= 2)[:, None].expand(-1, boards)
            k = ok.float()[..., None]
            b = b + 0.4 * k * fix
            v = (v + 0.3 * k * fix).clamp(-0.16, 0.16) * 0.98
            walks = P.SPEED if wd.t >= P.WARM else 0.0
            if walks:
                good.append((b - wd.erg[:, None]).norm(dim=-1) < 0.05)
            x = x - walks * P.DT
            wd.erg = torch.stack([x, wd.y], -1)
            b = b + v * P.DT
            wd.t += P.DT
        share = torch.stack(good).float().mean(0).mean(1)           # per episode, over time and boards
        out[name] = share.numpy()
        print(f"{name}: boards know erg within 5 cm in {100 * share.mean():.1f} % of the time")
    for name in list(out)[1:]:
        d = 100 * (out["with the global model"] - out[name])
        i = np.random.default_rng(0).integers(0, len(d), (4000, len(d)))
        print(f"with the global model minus {name}: {d.mean():+.1f} points, 95 % interval {np.percentile(d[i].mean(1), 2.5):+.1f} to {np.percentile(d[i].mean(1), 97.5):+.1f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["data", "run", "erg"])
    p.add_argument("out", nargs="?")
    p.add_argument("--model")
    p.add_argument("--without", help="a model trained without a global model")
    p.add_argument("--alone", action="store_true", help="also with the global correction set to zero")
    p.add_argument("--thresholds", type=float, nargs="*", default=[])
    p.add_argument("--rule", action="store_true")
    p.add_argument("--also", nargs="*", default=[], help="G6: 'constant velocity, short reach'; G7: 'constant velocity, at most 1.2 m'")
    p.add_argument("--film", action="store_true")
    p.add_argument("--furniture", action="store_true")
    p.add_argument("--n", type=int, default=250)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    {"data": data, "run": run, "erg": erg}[a.what](a)
