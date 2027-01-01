"""erg as the distance sensors see it: rays against the shapes of its body in MuJoCo, in place of a disc (docs/design/2027-01-01-experiment-9-legs.md).

Written by an AI assistant (Claude Code), 2027-01-01."""
import math

import mujoco
import numpy as np
import torch

import world as w

ROWS, SUB = 8, 6                    # zones one above the other, as beside each other; rays per zone along each direction
HEIGHT = 0.10                       # m, of the sensors above the floor
LOW, HIGH = 0.04, 0.40              # m above the floor: what is lower or higher is not taken for a thing (device/occupancy.c)


class Looks:
    """share: what part of a zone's rays has to meet erg for a reading to come back from it. Thin legs fill little of a zone; how much the
    sensor needs is not known, so it is varied."""

    def __init__(self, bodies, share=0.1, tube=None):
        self.b, self.share, self.tube = bodies, share, tube           # tube: radius and height (m) of a light upright tube on erg's back
        k = ROWS * SUB
        off = ((np.arange(k) + 0.5) / k - 0.5) * w.FOV
        self.pos, self.dirs = [], []
        for x, y, yaw in w.SENSORS:
            a, up = np.meshgrid(np.radians(yaw) + off, off, indexing="ij")                      # (columns, rows)
            self.pos.append([x, y, HEIGHT])
            self.dirs.append(np.stack([np.cos(up) * np.cos(a), np.cos(up) * np.sin(a), np.sin(up)], -1))
        self.flat = np.cos(off)
        self.sine = np.sin(off)

    def ranges(self):
        """(n, sensors, zones * 3): along the floor to erg; RANGE where no reading comes back from it."""
        b, k = self.b, ROWS * SUB
        out = np.full((b.n, len(self.pos), w.ZONES * w.SUB), w.RANGE)
        group = np.array([1, 1, 1, 1, 1, 1], np.uint8)
        for e in range(b.n):
            d, m = b.env[e].data, b.env[e].model
            # room -> the body's world: the body began at `zero` with heading zero_yaw, in the room at `start` heading along -x
            turn = b.zero_yaw[e] - math.pi
            c, s = math.cos(turn), math.sin(turn)
            for j, (p, v) in enumerate(zip(self.pos, self.dirs)):
                q = np.array(p[:2]) - b.start[e]
                at = b.at_raw(e)
                if np.linalg.norm(np.array(p[:2]) - at) > w.RANGE + 0.3:
                    continue
                origin = np.array([b.zero[e][0] + c * q[0] - s * q[1], b.zero[e][1] + s * q[0] + c * q[1], p[2]])
                # only columns that can meet erg
                to = np.arctan2(at[1] - p[1], at[0] - p[0])
                a = np.arctan2(v[:, 0, 1], v[:, 0, 0])
                wide = math.asin(min(1.0, 0.25 / max(np.linalg.norm(at - np.array(p[:2])), 0.25)))
                zones = np.unique(np.nonzero(np.abs((a - to + np.pi) % (2 * np.pi) - np.pi) < wide)[0] // SUB)
                for z in zones:
                    u = v[z * SUB:z * SUB + SUB]                                                # (3, rows, 3)
                    ray = np.stack([c * u[..., 0] - s * u[..., 1], s * u[..., 0] + c * u[..., 1], u[..., 2]], -1).reshape(-1, 3)
                    hit, dist = np.full(len(ray), -1, np.int32), np.zeros(len(ray))
                    mujoco.mj_multiRay(m, d, origin, ray.ravel(), group, 1, -1, hit, dist, None, len(ray), w.RANGE)
                    on = (hit >= 0) & (m.geom_bodyid[np.maximum(hit, 0)] > 0)                   # the floor belongs to body 0
                    r = (dist.reshape(SUB, k) * self.flat)
                    high = HEIGHT + dist.reshape(SUB, k) * self.sine
                    if self.tube:                                                               # upright, over the middle of the torso, from its top
                        rad, tall = self.tube
                        o, flat = origin[:2] - d.qpos[:2], ray[:, :2]
                        A, H, C = (flat ** 2).sum(1), flat @ o, o @ o - rad ** 2
                        D = H ** 2 - A * C
                        t = np.where(D > 0, (-H - np.sqrt(np.maximum(D, 0))) / A, -1.0)
                        z_at, base = origin[2] + t * ray[:, 2], d.qpos[2] + 0.0165
                        first = (D > 0) & (t > 0) & (z_at > base) & (z_at < base + tall) & (~on | (t < dist))
                        dist, on = np.where(first, t, dist), on | first
                        r, high = dist.reshape(SUB, k) * self.flat, HEIGHT + dist.reshape(SUB, k) * self.sine
                    on = on.reshape(SUB, k) & (high > LOW) & (high < HIGH)
                    # the zones one above the other, each with SUB x SUB rays: the nearest one from which enough comes back
                    near = [r[:, g:g + SUB][on[:, g:g + SUB]].mean() for g in range(0, k, SUB) if on[:, g:g + SUB].mean() >= self.share]
                    if near:
                        out[e, j, z * w.SUB:z * w.SUB + w.SUB] = min(near)
        return torch.tensor(out, dtype=torch.float32)
