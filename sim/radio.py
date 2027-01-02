"""Lost messages in the simulated chain (docs/design/2027-01-01-experiment-6-radio.md).

Six boards own an area each (graph.area), a seventh has only a sensor; the PC holds the global model and decides erg's speed. Every frame these messages
go by radio, and each can be lost on its own:

    evidence   a sensor's board -> the owner of an area it can see (to itself: never lost)
    share      a sensor's board -> PC: what it sees of erg
    place      PC -> every board: where erg is; a board that hears nothing keeps the last place
    picture    owner of an area -> owners of touching areas: its cells and the shifts of its patches; without it the last ones are used
    map        owner of an area -> PC: its cells now and expected
    speed      PC -> erg: erg keeps the last one for 0.3 s, then it stops

A message that is later than one frame counts as lost: the chain does not wait. An area of which the PC has heard nothing for 1 s is unknown, and
erg does not enter it. Written by an AI assistant (Claude Code), 2027-01-01."""
import numpy as np
import torch

import graph
import person as P
import warn as W
import world as w

AREA = torch.tensor([graph.area(c % w.NX // 3, c // w.NX // 3) for c in range(w.NX * w.NY)])     # of every cell
OWN = torch.stack([AREA == a for a in range(6)])                                                 # (6, cells)
PATCH_AREA = torch.tensor([graph.area(p % graph.NX, p // graph.NX) for p in range(w.N_PATCH)])
OWN_PATCH = torch.stack([PATCH_AREA == a for a in range(6)])
TOUCH = torch.tensor([[abs(a % 3 - b % 3) <= 1 for b in range(6)] for a in range(6)])
ALIVE, OLDEST = 0.3, 1.0        # s


class Link:
    """Two states, good and bad; in the bad one everything is lost. share: of the messages that are lost; burst: mean number lost in a row."""

    def __init__(self, shape, share, burst, g):
        self.bad = torch.rand(shape, generator=g) < share
        self.back = 1 / burst if share < 1 else 0.0
        self.fall = min(1.0, share * self.back / max(1 - share, 1e-9))
        self.g = g

    def heard(self):
        u = torch.rand(self.bad.shape, generator=self.g)
        self.bad = torch.where(self.bad, u >= self.back, u < self.fall)
        return ~self.bad


class Radio:
    def __init__(self, n, place, seed, share, burst=1.0):
        boards = len(w.SENSORS)
        g = torch.Generator().manual_seed(seed + 7000)
        link = lambda *shape: Link((n, *shape), share, burst, g)
        self.evidence, self.share, self.place, self.picture, self.map, self.speed = link(boards, 6), link(boards), link(boards), link(6, 6), link(6), link()
        self.area = AREA
        self.at = place[:, None].expand(n, boards, 2).clone()                     # where every board believes erg to be
        self.twins = []
        self.views = []                                                           # of every owner: its own cells and the last it heard of the others
        self.view = torch.full((n, 6, w.NX * w.NY), 0.2)
        self.sx, self.sy = torch.zeros(n, 6, w.N_PATCH), torch.zeros(n, 6, w.N_PATCH)     # shifts as last heard, by receiver
        self.now, self.later = torch.full((n, w.NX * w.NY), 0.2), None
        self.age, self.silent = torch.zeros(n, 6), torch.zeros(n)
        self.last = torch.zeros(n)

    def begin(self, wd):
        """Before the sensors are read."""

    def evidence_heard(self):
        """(n, sensors, cells)"""
        ok = self.evidence.heard()
        for k in range(6):
            ok[:, k, k] = True
        return ok[:, :, AREA]

    def shares_heard(self):
        return self.share.heard()

    def places(self, place):
        self.at = torch.where(self.place.heard()[..., None], place[:, None], self.at)

    def predict(self, twin, most):
        """twin: the owners' cells. -> the PC's picture now and expected, and which cells are of an unknown area."""
        ok = self.picture.heard() & TOUCH
        ok |= torch.eye(6, dtype=torch.bool)
        self.view = torch.where(ok[:, :, AREA], twin[:, None], self.view)         # ok[n, receiver, owner of the cell]
        self.views = (self.views + [self.view])[-1 - W.BACK[0]:]
        self.twins = (self.twins + [twin])[-1 - W.BACK[0]:]
        later = None
        if len(self.views) > W.BACK[0]:
            n = len(twin)
            sx, sy = W.shifts(twin, self.twins[0])                                # right for every owner that heard all it needs; the others anew
            needs = TOUCH[:, AREA]
            old = (((self.view != twin[:, None]) | (self.views[0] != self.twins[0][:, None])) & needs).any(-1)
            e, o = old.nonzero(as_tuple=True)
            if len(e):
                own = OWN_PATCH[o]
                for s, f in zip((sx, sy), W.shifts(self.view[e, o], self.views[0][e, o])):
                    s[e[:, None].expand_as(own)[own], torch.arange(w.N_PATCH).expand_as(own)[own]] = f[own]
            new = ok[:, :, PATCH_AREA]
            self.sx, self.sy = torch.where(new, sx[:, None], self.sx), torch.where(new, sy[:, None], self.sy)
            near = (self.view * TOUCH[:, AREA]).reshape(n * 6, -1)
            maps = W.moved(near, self.sx.reshape(n * 6, -1), self.sy.reshape(n * 6, -1), most)
            later = [(m.reshape(n, 6, -1) * OWN).sum(1) for m in maps]            # every owner says it for its own cells
        up = self.map.heard()
        self.age = torch.where(up, 0.0, self.age + P.DT)
        got = up[:, AREA]
        self.now = torch.where(got, twin, self.now)
        if later:
            self.later = later if self.later is None else [torch.where(got, a, b) for a, b in zip(later, self.later)]
        return self.now, self.later or [], (self.age > OLDEST)[:, AREA]

    def command(self, want):
        ok = self.speed.heard()
        self.silent = torch.where(ok, 0.0, self.silent + P.DT)
        self.last = torch.where(ok, want, torch.where(self.silent > ALIVE, 0.0, self.last))
        return self.last


class Off(Radio):
    """Nothing is lost by radio, but one board goes off at a moment drawn for every episode: 0.3 to 1.3 s after the push begins, or after the person
    has come and stopped where nothing is pushed. Its sensor is gone. Its area: the others use the last cells for 1 s, then nothing from there; for
    the PC it is unknown from then on. takes_over: s after which another board has the area, beginning with an empty map; None: nobody."""

    def __init__(self, n, place, seed, board, takes_over=None, share=0.0, burst=1.0):
        super().__init__(n, place, seed, share, burst)
        self.board, self.takes_over, self.when = board, takes_over, None
        self.wait = 0.3 + torch.rand(n, generator=torch.Generator().manual_seed(seed + 8000))

    def begin(self, wd):
        if self.when is None:
            self.when = torch.where(wd.moves, wd.start, wd.arrive + 1.0) + self.wait
            self.kept = torch.full((len(self.when), w.NX * w.NY), 0.2)
        self.off = wd.t >= self.when
        self.since = wd.t - self.when
        self.back = self.off & (self.since >= self.takes_over) if self.takes_over is not None else torch.zeros_like(self.off)
        if self.takes_over is not None:
            new = self.back & (self.since < self.takes_over + P.DT)
            wd.logodds = torch.where(new[:, None] & OWN[self.board], torch.tensor(0.0), wd.logodds)

    def evidence_heard(self):
        ok = super().evidence_heard()
        ok[:, self.board] &= ~self.off[:, None]
        return ok

    def shares_heard(self):
        ok = super().shares_heard()
        ok[:, self.board] &= ~self.off
        return ok

    def predict(self, twin, most):
        gone = (self.off & ~self.back)[:, None] & OWN[self.board]
        self.kept = torch.where(gone, self.kept, twin)
        silent = gone & (self.since > OLDEST)[:, None]
        now, later, unknown = super().predict(torch.where(silent, torch.tensor(0.0), self.kept), most)
        return now, later, unknown | silent


class Whole(Off):
    """Everything together (experiment 10): the boards' own solver (sim/boards), messages that are lost, and a board that goes off for good. The
    boards step every 0.1 s, a neighbour's cells are used one step late, and the PC puts together the last it heard from every board."""

    def __init__(self, n, place, seed, board=None, share=0.0, burst=1.0, rows=700):
        super().__init__(n, place, seed, board or 0, None, share, burst)
        import boards
        self.goes_off, self.c = board is not None, boards.library()
        self.h = self.c.boards_new(n, 100, 5, 10, 3, rows, False, 1000)
        self.out = np.zeros((n, 6, 4, w.NX * w.NY), np.uint8)
        self.parts = torch.zeros(n, 6, 4, w.NX * w.NY)
        self.t, self.next = 0.0, 0.0

    def begin(self, wd):
        super().begin(wd)
        if not self.goes_off:
            self.off = torch.zeros_like(self.off)

    def predict(self, twin, most):
        if self.t >= self.next - 1e-9:
            self.next += 0.1
            on = torch.ones(len(twin), 6, dtype=torch.bool)
            on[:, self.board] = ~self.off
            give = lambda x: np.ascontiguousarray(x.numpy().astype(np.uint8))
            cells, arrive, alive = give((twin * 255).round()), give(self.picture.heard()), give(on)
            self.c.boards_step_lossy(self.h, cells.ctypes.data, arrive.ctypes.data, alive.ctypes.data, self.out.ctypes.data)
            up = self.map.heard() & on                                             # a board's cells and prediction are one message
            self.age = torch.where(up, 0.0, self.age + 0.1)
            self.parts = torch.where(up[:, :, None, None], torch.tensor(self.out, dtype=torch.float32) / 255, self.parts)
            self.now = torch.where(up[:, AREA], twin, self.now)
        self.t += P.DT
        known = self.age <= OLDEST
        ahead = (self.parts * known[:, :, None, None]).amax(1)
        return self.now * known[:, AREA], [ahead[:, h] for h in range(4)], ~known[:, AREA]


def main():
    """Experiment 6: the same episodes with more and more messages lost."""
    import argparse

    import correct
    import walk
    p = argparse.ArgumentParser()
    p.add_argument("out", nargs="?")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=125)
    p.add_argument("--loss", nargs="+", default=["0", "0.01", "0.05", "0.2", "0.05x5", "0.2x5"], help="share, or share x mean burst")
    p.add_argument("--off", action="store_true", help="experiment 8: nothing lost, but a corner board goes off")
    p.add_argument("--plain", action="store_true", help="without the waiting rule")
    p.add_argument("--empty", action="store_true")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    out = {}
    cases = {"all boards on": lambda n, place, seed: Radio(n, place, seed, 0.0)}
    if a.off:
        for board in (0, 2, 3, 5):
            for takes_over in (None, 1.5):
                name = f"room{board} off, " + ("nobody takes over" if takes_over is None else "its area taken over after 1.5 s")
                cases[name] = lambda n, place, seed, board=board, t=takes_over: Off(n, place, seed, board, t)
    else:
        cases = {}
        for what in a.loss:
            share, burst = (float(x) for x in (what.split("x") + ["1"])[:2])
            name = f"{100 * share:g} % lost" + (f", {burst:g} in a row" if burst > 1 else "")
            cases[name] = lambda n, place, seed, share=share, burst=burst: Radio(n, place, seed, share, max(burst, 1 / (1 - share) if share < 1 else 1))
    for name, how in cases.items():
        r, wd = walk.run("the same at 0.10 m/s" if a.plain else "rule, at 0.10 m/s", a.n, a.seed, True, predict="constant velocity, at most 1.2 m", threshold=0.3, furniture=not a.empty, empty=a.empty,
                         seventh_at=walk.SEVENTH, finder=correct.Finder, radio=how)
        out.update({f"{name}:{k}": v.numpy() for k, v in r.items()})
        into = wd.moves & (wd.along == 0)
        print(f"{name}: contact {100 * r['hit'][into].float().mean():.1f} % of {int(into.sum())}, other {int(r['hit'][~into].sum())}, stood {r['stood'][~into].mean():.2f} s, way {r['walked'][~into].mean():.2f} m, known {100 * r['known'].mean():.1f} %", flush=True)
    out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
