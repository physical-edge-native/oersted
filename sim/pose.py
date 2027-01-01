"""Three ways for erg to know its position and heading (docs/design/2027-01-01-experiment-2-position.md).

    track    the room's devices: each fits erg's outline to its own distance readings near erg's last position and sends
             only the sum of its corrections and their number; the heading is the direction walked
    reckon   from a marked start: the walked distance from the legs, the turning from the gyroscope
    both     reckon carried on, corrected by track's position in an extended Kalman filter, which also corrects the heading

The errors of `reckon` are assumptions, not measurements. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import math

import torch

import world as w

START_M, START_DEG, SCALE, DRIFT_DEG_S = 0.02, 2.0, 0.10, 0.1
GATE = 0.15                 # m: a reading farther than this from erg's outline is taken for something else
R_TRACK = 0.05              # m: the filter's trust in a tracked position
Q_SPEED, Q_YAW = 0.15, math.radians(0.3)     # the filter's allowance: share of the speed; rad per root second


def correction(frame, p):
    """Every device's sum of corrections of p and their number -> the mean over all devices, and whether any saw erg."""
    pos, th, r, nothing = frame
    hit = pos[:, None] + r[..., None] * torch.stack([th.cos(), th.sin()], -1)      # (n, devices, zones, 2)
    d = p[:, None, None] - hit
    far = d.norm(dim=-1).clamp(min=1e-6)
    off = w.ERG_R - far
    use = ((off.abs() < GATE) & ~nothing).float()
    sums = (d / far[..., None] * (off * use)[..., None]).sum(2)                    # what a device sends: 2 numbers
    count = use.sum(2)                                                             # and how many
    total = count.sum(1)
    return 1.5 * sums.sum(1) / total.clamp(min=1)[:, None], total >= 2


class Pose:
    def __init__(self, kind, wd, g, worse=1.0):
        n = self.n = wd.n
        self.kind = kind
        self.p = wd.erg + worse * START_M * torch.randn(n, 2, generator=g)
        self.yaw = wd.yaw + worse * math.radians(START_DEG) * torch.randn(n, generator=g)
        self.scale = 1 + worse * SCALE * torch.randn(n, 2, generator=g)            # forward, sideways
        self.drift = worse * math.radians(DRIFT_DEG_S) * torch.randn(n, generator=g)
        self.P = torch.diag(torch.tensor([START_M ** 2, START_M ** 2, math.radians(START_DEG) ** 2])).expand(n, 3, 3).clone()
        self.v = torch.zeros(n, 2)
        self.trail = []

    def moved(self, cmd):
        """After one step with the command cmd: what erg's legs and gyroscope say about it."""
        if self.kind == "track":
            self.p = self.p + self.v * w.DT
            return
        f = cmd[:, :2] * self.scale
        c, s = self.yaw.cos(), self.yaw.sin()
        v = torch.stack([c * f[:, 0] - s * f[:, 1], s * f[:, 0] + c * f[:, 1]], -1) * w.DT
        self.p = self.p + v
        self.yaw = self.yaw + (cmd[:, 2] + self.drift) * w.DT
        F = torch.eye(3).expand(self.n, 3, 3).clone()
        F[:, 0, 2], F[:, 1, 2] = -v[:, 1], v[:, 0]
        q = (Q_SPEED * f.norm(dim=-1)) ** 2 * w.DT + 1e-7                          # errors of the distance do not average out
        Q = torch.diag_embed(torch.stack([q * w.DT, q * w.DT, torch.full((self.n,), Q_YAW ** 2 * w.DT)], -1))
        self.P = F @ self.P @ F.transpose(1, 2) + Q

    def seen(self, frame):
        """After one frame of the room's sensors."""
        if self.kind == "reckon":
            return
        c, ok = correction(frame, self.p)
        if self.kind == "track":
            k = ok.float()[:, None]
            self.p = self.p + 0.4 * k * c
            self.v = (self.v + 0.3 * k * c).clamp(-0.16, 0.16) * 0.98
            self.trail = (self.trail + [self.p])[-11:]
            step = self.p - self.trail[0]
            self.yaw = torch.where(step.norm(dim=-1) > 0.05, torch.atan2(step[:, 1], step[:, 0]), self.yaw)
            return
        S = self.P[:, :2, :2] + R_TRACK ** 2 * torch.eye(2)
        K = self.P[:, :, :2] @ torch.linalg.inv(S) * ok.float()[:, None, None]
        d = (K @ c[..., None])[..., 0]
        self.p = self.p + d[:, :2]
        self.yaw = self.yaw + d[:, 2]
        self.P = self.P - K @ self.P[:, :2]
