"""Experiment 7: what does not come back to the distance sensors, and their errors (docs/design/2027-01-01-experiment-7-returns.md).

    python sim/returns.py [OUT.npz] --seed S [--n 250] [--light NAME ...] [--plain] [--empty]
Written by an AI assistant (Claude Code), 2027-01-01."""
import argparse

import numpy as np
import torch

import correct
import walk
import world as w

LIGHT = {"everything comes back": None, "dark room": (2.4, 3.5), "in between": (1.6, 2.5), "bright light": (1.0, 1.1)}      # m, 90 % come back: dark things, others


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", nargs="?")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=250)
    p.add_argument("--light", nargs="+", default=list(LIGHT))
    p.add_argument("--plain", action="store_true", help="without the waiting rule")
    p.add_argument("--empty", action="store_true")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    out = {}
    for light in a.light:
        for trusting in (False, True) if LIGHT[light] else (False,):
            eyes = LIGHT[light] and w.Eyes(*LIGHT[light], trusting=trusting)
            r, wd = walk.run("the same at 0.10 m/s" if a.plain else "rule, at 0.10 m/s", a.n, a.seed, True, predict="constant velocity, at most 1.2 m", threshold=0.3, furniture=not a.empty,
                             empty=a.empty, seventh_at=walk.SEVENTH, finder=correct.Finder, eyes=eyes)
            name = light + (", nothing back taken for free" if trusting else "")
            out.update({f"{name}:{k}": v.numpy() for k, v in r.items()})
            into = wd.moves & (wd.along == 0)
            print(f"{name}: contact {100 * r['hit'][into].float().mean():.1f} % of {int(into.sum())}, other {int(r['hit'][~into].sum())}, stood {r['stood'][~into].mean():.2f} s, way {r['walked'][~into].mean():.2f} m, known {100 * r['known'].mean():.1f} %", flush=True)
    out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
