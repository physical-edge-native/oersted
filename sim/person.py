"""The scene of experiment 3 (docs/design/2027-01-01-experiment-3-timing.md): a person, and a box or a chair beside erg's way.

The person walks up, stops, and then, in half of the episodes, pushes the thing across erg's way; in the other half they leave without
moving it, or never stopped. Everything up to the first movement is drawn from the same distributions in both halves.
Seen at the sensors' height only: two legs, a box, or four chair legs. Bending is not simulated: it happens in both halves alike, so it could
tell nothing here. Time runs in steps of a sensor frame. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import math

import torch

import world as w

DT = 0.065                  # s, the measured time between frames (15.4 per second)
LEG, CHAIR_LEG, CHAIR = 0.05, 0.02, 0.20        # radii; half the side of the chair
WARM, LENGTH = 3.0, 14.0    # s before erg starts to walk; s in all
SPEED = 0.15
BODY = 0.14                 # radius of a person's body above the knees
AWAY = 9.0                  # where things are that an episode does not have


class Person(w.World):
    def __init__(self, n, seed, around=False, film=False, empty=False, furniture=False):
        """around: the person stands on the far side of the thing (half of the episodes) or beside it along erg's way, and pushes away
        from where they stand. Otherwise always on the far side, so that every push goes into erg's way.
        film: erg's way is 0.7 m from a wall; things start with their near side at least 1 m from it and are pushed at 0.3 to 0.5 m/s."""
        super().__init__(n, seed)
        g = self.g
        u = lambda a, b: a + (b - a) * torch.rand(n, generator=g)
        flip = lambda: (torch.rand(n, generator=g) < 0.5)
        self.y = u(0.9, 1.8)                                     # erg's way: a straight line along x
        self.erg = torch.stack([torch.full((n,), 3.6), self.y], -1)
        self.goal = torch.stack([torch.full((n,), 0.6), self.y], -1)
        if film:
            self.y = torch.full((n,), 0.7)
            self.erg, self.goal = torch.stack([self.erg[:, 0], self.y], -1), torch.stack([self.goal[:, 0], self.y], -1)
        side = torch.where(w.H - self.y > self.y, 1.0, -1.0)     # the side of the way with more room
        room = torch.where(side > 0, w.H - self.y, self.y)
        self.side = side
        # the person stands in front of the sensors, which are 0.35 m from the walls
        least = 1.2 if film else 0.5                             # of the thing's middle
        off = least + (room - 0.78 - least).clamp(min=0) * torch.rand(n, generator=g)
        self.arrive, stop = WARM + u(0.0, 5.0), u(0.5, 3.0)
        self.push = u(0.3, 0.5 if film else 1.0)                 # m/s
        self.far = u(0.8, 1.6) + (0.5 if film else 0.0)
        # where along the way: 0 to 0.8 m ahead of erg when the thing would reach it
        reach = self.arrive + stop + (off - 0.38).clamp(min=0) / self.push
        x = (3.6 - SPEED * (reach - WARM).clamp(min=0) - u(0.0, 0.8)).clamp(0.5, 3.6)
        self.thing = torch.stack([x, self.y + side * off], -1)
        self.chair = flip()
        kind = torch.rand(n, generator=g)
        self.moves = kind < 0.5
        self.passes = kind > 0.75                                # never stops
        self.start = torch.where(self.moves, self.arrive + stop, torch.tensor(1e3))
        self.leave = torch.where(self.passes, self.arrive, self.arrive + stop)
        self.walk = u(0.6, 1.2)
        self.come, self.go = torch.where(flip(), 1.0, -1.0), torch.where(flip(), 1.0, -1.0)   # from which side along x, and to
        self.along = torch.zeros(n)                              # 1, -1: pushed along x; 0: into erg's way
        if around:
            self.along = torch.where(flip(), torch.where(flip(), 1.0, -1.0), torch.tensor(0.0))
        into = (self.along == 0).float()
        self.to = torch.stack([self.along, -side * into], -1)    # the direction of a push
        self.stand = (self.thing - self.to * torch.where(into > 0, 0.33, 0.38)[:, None]).clamp(min=0.08)
        # a thing that only stands there (a disc of 15 cm radius), 12 to 20 cm beside erg as it passes, on the side away from the person
        beside = self.y - side * (w.ERG_R + 0.15 + u(0.12, 0.20))
        self.furniture = torch.stack([u(2.4, 2.7), beside], -1) if furniture else None
        if empty:                                                # nobody and nothing in the room: erg must walk through
            self.thing, self.stand = torch.full((n, 2), AWAY), torch.full((n, 2), AWAY + 5)
            self.moves, self.start = torch.zeros(n, dtype=torch.bool), torch.full((n,), 1e3)
        self.at = None                                           # erg's place along x, where it does not simply walk on

    raised = ()                 # numbers of the sensors that stand 50 cm high and look level, over a box of 30 cm

    def _ranges(self):
        pos, th, r, nothing = super()._ranges()
        for k in self.raised:                                    # their lower rows reach a box only from 0.5 m on
            near = r[:, k] < 0.5
            r[:, k] = torch.where(near, torch.tensor(0.02), r[:, k])
            nothing[:, k] |= near
        return pos, th, r, nothing

    def _above(self):
        if not self.raised:
            return None
        pos = torch.tensor([w.SENSORS[k][:2] for k in self.raised])
        yaw = torch.deg2rad(torch.tensor([float(w.SENSORS[k][2]) for k in self.raised]))
        th = yaw[:, None] + ((torch.arange(w.ZONES) + 0.5) / w.ZONES - 0.5) * w.FOV
        d = torch.stack([th.cos(), th.sin()], -1)
        m = self.body_at(self.t)[0][:, None] - pos               # (n, sensors, 2)
        along = torch.einsum("nsc,szc->nsz", m, d)
        h2 = (m ** 2).sum(-1)[..., None] - along ** 2
        hit = (h2 < BODY ** 2) & (along > 0)
        r = torch.where(hit, along - (BODY ** 2 - h2).clamp(min=0).sqrt(), torch.tensor(w.RANGE))
        return pos, th, (r + w.NOISE * torch.randn(r.shape, generator=self.g)).clamp(0.02, w.RANGE), ~hit | (r >= w.RANGE)

    def shift(self, t):
        """How far the thing has been moved at time t."""
        return torch.minimum((t - self.start).clamp(min=0) * self.push, self.far)

    def thing_at(self, t):
        return self.thing + self.to * self.shift(t)[:, None]

    def box_at(self, t):
        return torch.where(self.chair[:, None], torch.tensor(AWAY), self.thing_at(t))

    def body_at(self, t):
        """The person: along the far side of the thing, so that only moving it brings anything into erg's way."""
        before = (self.arrive - t).clamp(min=0) * self.walk
        after = torch.where(self.moves, torch.tensor(0.0), (t - self.leave).clamp(min=0) * self.walk)
        x = self.come * before + torch.where(self.passes, -self.come, self.go) * after
        return self.stand + self.to * self.shift(t)[:, None] + torch.stack([x, torch.zeros(self.n)], -1), (before > 0) | (after > 0)

    def round_things(self, t):
        p, walking = self.body_at(t)
        swing = 0.15 * math.sin(2 * math.pi * 0.9 * t) * walking.float()
        legs = [p + torch.stack([swing * s, torch.full((self.n,), 0.09 * s)], -1) for s in (1, -1)]
        c = torch.where(self.chair[:, None], self.thing_at(t), torch.tensor(AWAY))
        feet = [c + CHAIR * torch.tensor([a, b]) for a in (1.0, -1.0) for b in (1.0, -1.0)]
        more = [] if self.furniture is None else [self.furniture]
        return torch.stack(legs + feet + more, 1), torch.tensor([LEG] * 2 + [CHAIR_LEG] * 4 + [0.15] * len(more))

    def way(self, t):
        """Where erg will be at time t if it walks on."""
        return torch.stack([self.erg0x(t), self.y], -1)

    def erg0x(self, t):
        return torch.full((self.n,), 3.6 - SPEED * max(t - WARM, 0.0))

    def room_left(self, t):
        """Distance between erg's edge and the nearest thing if erg walks on to time t."""
        keep, self.erg = self.erg, self.way(t)
        gap = self.gap(t)
        self.erg = keep
        return gap

    def blocked_at(self):
        """The first time at which something is within 10 cm of erg if it walks on; infinite if never."""
        out = torch.full((self.n,), float("inf"))
        for k in range(int(LENGTH / DT)):
            t = k * DT
            if t >= WARM:
                out = torch.where((self.room_left(t) < 0.10) & out.isinf(), torch.tensor(t), out)
        return out

    def step_time(self):
        self.t += DT
        self.erg = self.way(self.t)
