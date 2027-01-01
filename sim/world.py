"""The simulated room: things that move, distance sensors, the fast occupancy layer of the twin, and erg as a disc.

Many episodes run at once (first axis: episode). Everything is drawn from one seed. CPU only.
Set-up and limits: docs/design/2027-01-01-experiment-1.md. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import math

import torch

DT = 0.1                       # s, one frame, one token, one command
CELL, NX, NY = 0.1, 42, 27     # cells
PX, PY = NX // 3, NY // 3      # patches of 3 x 3 cells
W, H = NX * CELL, NY * CELL
N_PATCH = PX * PY
ERG_R = 0.18
BOX = (0.20, 0.15)             # half sizes of the box
DISC_R = 0.15
N_DISC = 2
# the placement of 2026-11-20 (biot, measured/2026-11-21-siteA-shape/scene), looking straight into the room
SENSORS = [(0.672, 0.35, 90), (2.017, 0.35, 90), (3.1, 0.35, 90), (0.672, 2.284, -90), (2.017, 2.284, -90), (3.361, 2.284, -90)]
ZONES, SUB, FOV, RANGE, NOISE = 8, 3, math.radians(45), 3.5, 0.02
KEEP = 0.97                    # what is left of a cell's evidence after one frame in which it is not seen
L_HIT, L_FREE, L_MAX = 1.5, -1.0, 4.0
HIST = 20                      # frames kept of the twin (2 s)

cx = (torch.arange(NX) + 0.5) * CELL
cy = (torch.arange(NY) + 0.5) * CELL
CELLS = torch.stack(torch.meshgrid(cx, cy, indexing="ij"), -1).transpose(0, 1).reshape(-1, 2)  # row by row, x fastest
px = (torch.arange(PX) + 0.5) * 3 * CELL
py = (torch.arange(PY) + 0.5) * 3 * CELL
PATCHES = torch.stack(torch.meshgrid(px, py, indexing="ij"), -1).transpose(0, 1).reshape(-1, 2)


def to_patches(cells):
    """(..., NY*NX) -> (..., N_PATCH, 9): the cells of every patch, patches row by row."""
    s = cells.shape[:-1]
    c = cells.reshape(*s, PY, 3, PX, 3)
    return c.transpose(-3, -2).reshape(*s, N_PATCH, 9)


def to_cells(patches):
    s = patches.shape[:-2]
    return patches.reshape(*s, PY, PX, 3, 3).transpose(-3, -2).reshape(*s, NY * NX)


class Eyes:
    """What does not come back, and errors. far_dark, far: m, up to which 90 % of the readings of a person's legs, and of everything else, come back;
    beyond, quickly fewer (assumed shape). error: the largest lasting error of a zone, as a share of the distance; noise: from frame to frame.
    trusting: a zone from which nothing came back counts as free as far as a sensor can see. Otherwise it says nothing."""
    dark = 2                    # the first round things of a scene that are dark: the person's two legs

    def __init__(self, far_dark, far=3.5, error=0.05, noise=0.01, trusting=False):
        self.far_dark, self.far, self.error, self.noise, self.trusting, self.lasting = far_dark, far, error, noise, trusting, None

    def see(self, r, nothing, person, g):
        if self.lasting is None:
            self.lasting = 1 + self.error * (2 * torch.rand(r.shape, generator=g) - 1)
        back = torch.exp(-0.105 * (r / torch.where(person, self.far_dark, self.far)) ** 8)
        gone = torch.rand(r.shape, generator=g) > back
        r = r * self.lasting * (1 + self.noise * torch.randn(r.shape, generator=g))
        # 0.02 m and nothing: neither free nor occupied cells
        return torch.where(gone, RANGE if self.trusting else 0.02, r), nothing | gone


class World:
    def __init__(self, n, seed):
        g = self.g = torch.Generator().manual_seed(seed)
        self.n = n
        u = lambda *s: torch.rand(*s, generator=g)
        # the box: somewhere between the start and the goal
        self.box = torch.stack([1.0 + 2.0 * u(n), 0.3 + (H - 0.6) * u(n)], -1)
        # discs: back and forth between two points, at least 1 m apart; drawn again where they are not
        a, b = self._points(n), self._points(n)
        for _ in range(50):
            bad = (a - b).norm(dim=-1) < 1.0
            b = torch.where(bad[..., None], self._points(n), b)
        self.a, self.b = a, b
        self.len = (a - b).norm(dim=-1)
        self.speed = 0.1 + 0.3 * u(n, N_DISC)
        self.pause = 3.0 * u(n, N_DISC)          # s, at each end
        self.phase = u(n, N_DISC)
        self.erg = torch.stack([torch.full((n,), W - 0.35), 0.6 + (H - 1.2) * u(n)], -1)
        self.yaw = torch.full((n,), math.pi)
        self.goal = torch.stack([torch.full((n,), 0.6), 0.5 + (H - 1.0) * u(n)], -1)
        # nothing within 0.6 m of erg at the start: such a disc starts at another phase
        for _ in range(60):
            bad = (self.discs(0.0) - self.erg[:, None]).norm(dim=-1) < 0.6
            self.phase = torch.where(bad, u(n, N_DISC), self.phase)
        self.logodds = torch.zeros(n, NX * NY)
        self.seen_at = torch.full((n, NX * NY), -99.0)
        self.t = 0.0

    def _points(self, n):
        r = torch.rand(n, N_DISC, 2, generator=self.g)
        return torch.stack([0.3 + (W - 1.1) * r[..., 0], 0.2 + (H - 0.4) * r[..., 1]], -1)

    def discs(self, t):
        """Centres at time t (a number): there, pause, back, pause."""
        go = self.len / self.speed
        cycle = 2 * (go + self.pause)
        s = (t + self.phase * cycle) % cycle
        half = go + self.pause
        back = s >= half
        f = ((s - half * back) / go).clamp(max=1.0)
        f = torch.where(back, 1 - f, f)
        return self.a + (self.b - self.a) * f[..., None]

    def round_things(self, t):
        """Centres (n, things, 2) and radii (things,) of everything round, erg not among them."""
        return self.discs(t), torch.full((N_DISC,), DISC_R)

    def box_at(self, t):
        return self.box

    def occupied(self, t):
        """The true occupancy of every cell at time t, erg left out: a cell is occupied if its centre is in a thing."""
        d, radii = self.round_things(t)
        o = ((CELLS - d[:, :, None]).norm(dim=-1) < radii[:, None] + CELL / 4).any(1)
        q = (CELLS - self.box_at(t)[:, None]).abs()
        return (o | ((q[..., 0] < BOX[0]) & (q[..., 1] < BOX[1]))).float()

    def gap(self, t):
        """The distance between erg's edge and the nearest thing (negative: touching), (n,)."""
        d, radii = self.round_things(t)
        d = ((d - self.erg[:, None]).norm(dim=-1) - radii).min(1).values
        q = ((self.erg - self.box_at(t)).abs() - torch.tensor(BOX)).clamp(min=0).norm(dim=-1)
        return torch.minimum(d, q) - ERG_R

    def _above(self):
        """What sensors that stand higher see above the low things, as _ranges; None without such sensors (see person.py)."""
        return None

    looks = None                # a looks.Looks: erg's shapes instead of a disc
    eyes = None                 # a Eyes, or None: everything up to RANGE comes back, with NOISE

    def _ranges(self):
        """What the sensors see: (n, sensors, zones), RANGE where nothing is hit; the shortest of SUB rays per zone."""
        pos = torch.tensor([s[:2] for s in SENSORS])
        yaw = torch.deg2rad(torch.tensor([float(s[2]) for s in SENSORS]))
        k = ZONES * SUB
        off = ((torch.arange(k) + 0.5) / k - 0.5) * FOV
        th = yaw[:, None] + off
        d = torch.stack([th.cos(), th.sin()], -1)                      # (S, k, 2)
        best = torch.full((self.n, len(SENSORS), k), RANGE)
        centres, radii = self.round_things(self.t)
        if self.looks is None:                                          # erg is seen too, as a disc
            centres = torch.cat([centres, self.erg[:, None]], 1)
            radii = torch.cat([radii, torch.tensor([ERG_R])])
        m = centres[:, None] - pos[:, None]                            # (n, S, objects, 2)
        along = torch.einsum("nsoc,skc->nsok", m, d)
        h2 = (m ** 2).sum(-1)[..., None] - along ** 2
        hit = along - (radii[:, None] ** 2 - h2).clamp(min=0).sqrt()
        hit = torch.where((h2 < radii[:, None] ** 2) & (hit > 0), hit, torch.tensor(RANGE))
        best, first = torch.minimum(best, hit.min(2).values), hit.min(2).indices
        if self.looks is not None:
            best = torch.minimum(best, self.looks.ranges())
        rel = self.box_at(self.t)[:, None, None] - pos[:, None]
        half = torch.tensor(BOX)
        dd = torch.where(d.abs() < 1e-9, torch.tensor(1e-9), d)
        t0, t1 = (rel - half) / dd, (rel + half) / dd
        lo, hi = torch.minimum(t0, t1).amax(-1), torch.maximum(t0, t1).amin(-1)
        best = torch.minimum(best, torch.where((hi >= lo) & (lo > 0), lo, torch.tensor(RANGE)))
        # the walls: no evidence behind them
        w = torch.minimum(torch.where(d[..., 0] > 0, (W - pos[:, None, 0]) / dd[..., 0], -pos[:, None, 0] / dd[..., 0]),
                          torch.where(d[..., 1] > 0, (H - pos[:, None, 1]) / dd[..., 1], -pos[:, None, 1] / dd[..., 1]))
        wall = best >= w
        best = torch.minimum(best, w)
        z = best.reshape(self.n, -1, ZONES, SUB)
        r, j = z.min(-1)
        nothing = wall.reshape(z.shape).gather(-1, j[..., None])[..., 0] | (r >= RANGE)
        if self.eyes:
            person = ((first < self.eyes.dark) & (hit.min(2).values <= best)).reshape(z.shape).gather(-1, j[..., None])[..., 0] & ~nothing
            r, nothing = self.eyes.see(r, nothing, person, self.g)
        else:
            r = r + NOISE * torch.randn(r.shape, generator=self.g)
        zoff = ((torch.arange(ZONES) + 0.5) / ZONES - 0.5) * FOV
        return pos, yaw[:, None] + zoff, r.clamp(0.02, RANGE), nothing

    def sense(self, believed=None, heard=None, owner=None):
        """One frame of every sensor into the evidence of the cells. Cells under erg (where it is believed to be) are
        left out: evidence there is set to none.
        believed: (n, 2), or (n, sensors, 2) if every board has its own belief. heard: (n, sensors, cells), whether a sensor's evidence reaches a
        cell's owner. owner: of every cell, the board whose belief counts there."""
        pos, th, r, nothing = self._ranges()
        where = self.erg if believed is None else believed
        own = self._erg_itself(pos, th, r, where)
        pos0, th0, r0, nothing0 = pos, th, r, nothing            # kept: the names are used again for sensors that stand higher
        s = (torch.arange(int(RANGE / 0.05)) + 0.5) * 0.05
        # the free stretch of a zone: its middle and its two quarters, as a zone is a cone
        C, S = NX * NY, len(SENSORS)
        ev = torch.zeros(self.n, C if heard is None else S * C)
        hitn = torch.zeros_like(ev)
        shift = 0 if heard is None else (torch.arange(S) * C)[:, None, None]      # every sensor's evidence apart
        for q in (-0.33, 0.0, 0.33):
            a = th + q * FOV / ZONES
            p = pos[:, None, None] + s[:, None] * torch.stack([a.cos(), a.sin()], -1)[:, :, None]   # (S, Z, s, 2)
            ix, iy = (p[..., 0] / CELL).floor().long(), (p[..., 1] / CELL).floor().long()
            inside = (ix >= 0) & (ix < NX) & (iy >= 0) & (iy < NY)
            cell = (iy.clamp(0, NY - 1) * NX + ix.clamp(0, NX - 1) + shift).reshape(-1)
            free = (s < r[..., None] - 0.08) & inside
            hit = ((s - r[..., None] - 0.05).abs() < 0.05) & inside & ~(nothing | own)[..., None]
            ev.index_add_(1, cell, free.reshape(self.n, -1).float())
            hitn.index_add_(1, cell, hit.reshape(self.n, -1).float())
        if heard is not None:
            ev, hitn = ((e.reshape(self.n, S, C) * heard).sum(1) for e in (ev, hitn))
        above = self._above()
        if above is not None:                                    # hits only: free above a box says nothing about the floor
            pos, th, r, nothing = above
            for q in (-0.33, 0.0, 0.33):
                a = th + q * FOV / ZONES
                p = pos[:, None, None] + s[:, None] * torch.stack([a.cos(), a.sin()], -1)[:, :, None]
                ix, iy = (p[..., 0] / CELL).floor().long(), (p[..., 1] / CELL).floor().long()
                inside = (ix >= 0) & (ix < NX) & (iy >= 0) & (iy < NY)
                hit = ((s - r[..., None] - 0.05).abs() < 0.05) & inside & ~nothing[..., None]
                hitn.index_add_(1, (iy.clamp(0, NY - 1) * NX + ix.clamp(0, NX - 1)).reshape(-1), hit.reshape(self.n, -1).float())
        seen = (ev + hitn) > 0
        step = torch.where(hitn > 0, L_HIT, torch.where(ev > 0, L_FREE, 0.0))
        self.logodds = (torch.where(seen, self.logodds, self.logodds * KEEP) + step).clamp(-L_MAX, L_MAX)
        self.seen_at = torch.where(seen, torch.tensor(self.t), self.seen_at)
        under = (CELLS - (where[:, None] if owner is None else where[:, owner])).norm(dim=-1) < ERG_R + 0.1
        self.logodds = torch.where(under, torch.tensor(0.0), self.logodds)
        return pos0, th0, r0, nothing0                           # the readings themselves, for finding erg (pose.py)

    @staticmethod
    def _erg_itself(pos, th, r, where):
        """Readings that erg explains: the point measured is on erg, as far as the width of a zone lets one tell. Such a reading leaves no
        occupied cell; otherwise cells just outside erg would stay occupied and erg would stop for itself."""
        hit = pos[:, None] + r[..., None] * torch.stack([th.cos(), th.sin()], -1)
        return (hit - (where[:, None, None] if where.dim() == 2 else where[:, :, None])).norm(dim=-1) < ERG_R + 0.05 + r * math.sin(FOV / ZONES / 2)

    def twin(self):
        """(probability that each cell is occupied, 1 where the cell was seen in the last second). A cell without
        evidence reads 0.2, not 0.5: most of the floor is free."""
        return torch.sigmoid(self.logodds - 1.386), (self.t - self.seen_at <= 1.0).float()

    def move(self, cmd):
        """One step with cmd = (forward, sideways, turning) in erg's frame."""
        c, s = self.yaw.cos(), self.yaw.sin()
        v = torch.stack([c * cmd[:, 0] - s * cmd[:, 1], s * cmd[:, 0] + c * cmd[:, 1]], -1)
        self.erg = self.erg + DT * v
        self.erg = torch.stack([self.erg[:, 0].clamp(ERG_R, W - ERG_R), self.erg[:, 1].clamp(ERG_R, H - ERG_R)], -1)
        self.yaw = self.yaw + DT * cmd[:, 2]
        self.t += DT
