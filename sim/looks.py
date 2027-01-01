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


def places(n, seed, share, furniture, assumed=1.0):
    """Who knows where erg is, its real shape seen: with the global model, with the own and the neighbours' statements, alone. All are told erg's
    speed. Every board keeps its own belief. -> {name: share of the time within 5 cm, per episode}"""
    import body
    import correct
    import person as P
    import walk
    w.SENSORS = walk.SIX + [walk.SEVENTH]
    wd = P.Person(n, seed, around=True, film=True, furniture=furniture)
    b = body.Bodies(wd.erg, seed)
    wd.looks, boards = Looks(b, share), len(w.SENSORS)
    links = torch.eye(boards)
    for i, j in ((0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5), (0, 4), (1, 3), (1, 5), (2, 4), (0, 6), (3, 6)):
        links[i, j] = links[j, i] = 1
    how = {"with the global model": torch.ones(boards, boards), "own and neighbours": links, "alone": torch.eye(boards)}
    begin = wd.erg + 0.02 * torch.randn(n, 2, generator=torch.Generator().manual_seed(seed))
    at = {k: begin[:, None].expand(-1, boards, -1).clone() for k in how}
    v, good = {k: torch.zeros(n, boards, 2) for k in how}, {k: [] for k in how}
    for k in range(int(P.LENGTH / P.DT)):
        frame = wd._ranges()
        told = 0.10 if wd.t >= P.WARM and not 110 < k < 135 else 0.0                # walks, waits 1.6 s, walks on
        for name, hears in how.items():
            W, y = correct.statements(frame, at[name])
            A, g = torch.einsum("bc,ncij->nbij", hears, W), torch.einsum("bc,nci->nbi", hears, y + torch.einsum("nbij,nbj->nbi", W, at[name]))
            g = g - torch.einsum("nbij,nbj->nbi", A, at[name])                       # statements about places, each turned to the hearer's own
            fix = torch.linalg.solve(A + 300.0 * torch.eye(2), g)
            at[name] = at[name] + 0.03 * fix
            v[name] = (v[name] + 0.0005 / 0.065 * fix).clamp(-0.16, 0.16) * 0.98
            if wd.t >= P.WARM:
                good[name].append((at[name] - wd.erg[:, None]).norm(dim=-1) < 0.05)
            at[name] = at[name] + (v[name] - torch.tensor([assumed * told, 0.0])) * P.DT
        wd.erg = b.step(torch.full((n,), told), wd.erg, wd.y, P.DT)
        wd.t += P.DT
    return {k: torch.stack(g).float().mean((0, 2)).numpy() for k, g in good.items()}


def main():
    """Experiment 9."""
    import argparse

    import body
    import correct
    import walk
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["places", "walk"])
    p.add_argument("out", nargs="?")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=125)
    p.add_argument("--share", type=float, default=0.1, help="of a zone's rays that have to meet erg")
    p.add_argument("--assumed", type=float, default=1.0, help="how much of its commanded speed erg is thought to walk")
    p.add_argument("--furniture", action="store_true")
    p.add_argument("--empty", action="store_true")
    p.add_argument("--plain", action="store_true")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    if a.what == "places":
        out = places(a.n, a.seed, a.share, a.furniture, a.assumed)
        print(", ".join(f"{k}: {100 * v.mean():.1f} %" for k, v in out.items()), flush=True)
    else:
        out, told = {}, lambda place, seed: correct.Told(place, seed, a.assumed)
        for name, kw in {"a disc": dict(finder=correct.Finder), "its shape": dict(finder=told, looks=lambda b: Looks(b, a.share))}.items():
            r, wd = walk.run("the same at 0.10 m/s" if a.plain else "rule, at 0.10 m/s", a.n, a.seed, True, predict="constant velocity, at most 1.2 m", threshold=0.3, furniture=a.furniture, empty=a.empty,
                             seventh_at=walk.SEVENTH, body=body.Bodies, **kw)
            out.update({f"{name}:{k}": v.numpy() for k, v in r.items()})
            into = wd.moves & (wd.along == 0)
            print(f"{name}: contact {100 * r['hit'][into].float().mean():.1f} % of {int(into.sum())}, other {int(r['hit'][~into].sum())}, stood {r['stood'][~into].mean():.2f} s, way {r['walked'][~into].mean():.2f} m, "
                  f"known {100 * r['known'].mean():.1f} %, within 8 cm {100 * r['near'].mean():.1f} %, fell {int(r['fell'].sum())}", flush=True)
        out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
