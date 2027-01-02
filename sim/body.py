"""erg's body in the room: its base controller walks in MuJoCo, steered only by what the devices find (docs/design/2027-01-01-experiment-5-body.md).

Needs a checkout of physical-edge-native/erg, whose path is in ERG, and its packages (mujoco, numpy).
The devices see erg as a disc of 18 cm radius at the place of its torso, not its legs. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import math
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.environ.get("ERG", "erg"))
from erg import base_controller as B  # noqa: E402
from erg import env as E  # noqa: E402

SIDE, TURN = 0.05, 0.3              # m/s, rad/s: what erg's walking is made for
DRIFT = math.radians(0.1)           # rad/s, assumed error of the gyroscope's heading, one sign per episode


class Bodies:
    """One body per episode. They start at `start` (n, 2), heading along -x in the room."""

    def __init__(self, start, seed, standing=False):
        """standing: at a zero command the legs finish their step and hold (erg#254); needs an erg that has it."""
        self.standing = standing
        self.start, self.n = start.numpy().astype(float), len(start)
        self.env, self.obs, self.legs, self.time = [], [], [], 0.0
        rng = np.random.default_rng(seed)
        self.drift = DRIFT * rng.uniform(-1, 1, self.n)
        self.fell = np.zeros(self.n, bool)
        for i in range(self.n):
            e = E.Env(links="neighbours", wire=False, command_ramp=2.0)
            self.obs.append(e.reset(seed * 1000 + i, np.zeros(3)))
            self.env.append(e)
            self.legs.append([B.LegController(leg) for leg in B.LEGS])
        self.zero = np.array([e.data.qpos[:2].copy() for e in self.env])
        self.zero_yaw = np.array([B._yaw(e.data.qpos[3:7]) for e in self.env])
        self.steps = 0

    def yaw(self):
        y = np.array([B._yaw(e.data.qpos[3:7]) for e in self.env]) - self.zero_yaw
        return (y + np.pi) % (2 * np.pi) - np.pi

    def at(self):
        """(n, 2): where the torsos are in the room."""
        d = np.array([e.data.qpos[:2].copy() for e in self.env]) - self.zero
        c, s = np.cos(self.zero_yaw), np.sin(self.zero_yaw)
        ahead, left = c * d[:, 0] + s * d[:, 1], -s * d[:, 0] + c * d[:, 1]
        return torch.tensor(self.start - np.stack([ahead, left], -1), dtype=torch.float32)

    def at_raw(self, i):
        d = self.env[i].data.qpos[:2] - self.zero[i]
        c, s = math.cos(self.zero_yaw[i]), math.sin(self.zero_yaw[i])
        return self.start[i] - np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]])

    def step(self, forward, believed, line, dt):
        """forward: m/s, as decided by the devices; believed: (n, 2), where they think erg is; line: y of the way it is to keep."""
        self.time += dt
        yaw = self.yaw() + self.drift * self.time
        v = forward.numpy().astype(float)
        off = (believed[:, 1] - line).numpy()                    # erg's left is -y in the room
        side = np.clip(0.5 * off, -SIDE, SIDE)
        turn = np.clip(-1.0 * yaw, -TURN, TURN)
        commands = np.stack([v, side, turn], -1) * (v > 0.02)[:, None]
        self.side = torch.tensor(commands[:, 1], dtype=torch.float32)
        todo = int(round(self.time / B.DT)) - self.steps
        self.steps += todo
        for i, e in enumerate(self.env):
            e.command_target = commands[i]
            for _ in range(todo):
                ins = [B.leg_input(self.obs[i][k], leg) for k, leg in enumerate(B.LEGS)]
                hold = [dict(stand=B.stand_requested(x.command)) if self.standing else {} for x in ins]
                o = [c.step(x, None, **h) for c, x, h in zip(self.legs[i], ins, hold)]
                more = dict(hold=[x.hold for x in o]) if self.standing else {}
                self.obs[i] = e.step(np.array([list(x.targets) + list(x.message) for x in o]), freq=[x.freq for x in o], **more)
            self.fell[i] |= e.data.qpos[2] < B.FALL_HEIGHT
        return self.at()


def main():
    """Experiment 5: erg as a point that knows its place, as a point that is found, and as a walking body that is found."""
    import argparse

    import correct
    import person as P
    import walk
    p = argparse.ArgumentParser()
    p.add_argument("out", nargs="?")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=250)
    p.add_argument("--furniture", action="store_true")
    p.add_argument("--empty", action="store_true")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    out, kinds = {}, {"a point, place known": {}, "a point, found": dict(finder=correct.Finder), "a walking body, found": dict(finder=correct.Finder, body=Bodies)}
    for name, kw in kinds.items():
        r, wd = walk.run("rule, at 0.10 m/s", a.n, a.seed, True, predict="constant velocity, at most 1.2 m", threshold=0.3, furniture=a.furniture, empty=a.empty,
                         seventh_at=walk.SEVENTH, **kw)
        out.update({f"{name}:{k}": v.numpy() for k, v in r.items()})
        into = wd.moves & (wd.along == 0)
        print(f"{name}: contact {100 * r['hit'][into].float().mean():.1f} % of {int(into.sum())}, other contacts {int(r['hit'][~into].sum())}, stood {r['stood'][~into].mean():.2f} s, way "
              f"{r['walked'][~into].mean():.2f} m" + "".join(f", {k} {r[k].float().mean():.3f} (worst {r[k].float().max():.3f})" for k in ("known", "fell", "off_line") if k in r), flush=True)
    out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
