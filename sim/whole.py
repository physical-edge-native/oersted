"""Experiment 10: everything that was tested one by one, together (docs/design/2027-01-01-experiment-10-whole.md).

    ERG=path/to/erg python sim/whole.py [OUT.npz] --seed S [--n 125] [--plain] [--empty] [--cases NAME ...]

Needs the library of sim/boards (cargo build --release) and an erg with the standing mode (erg#254). Written by an AI assistant (Claude Code), 2027-01-01."""
import argparse

import numpy as np
import torch

import body
import correct
import looks
import radio
import walk

CASES = {
    "on the PC, nothing lost": None,
    "on the boards, nothing lost": dict(),
    "all at once": dict(share=0.2, board=3, burst=1.25),
    "all at once, 5 lost in a row": dict(share=0.2, board=3, burst=5.0),
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", nargs="?")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=125)
    p.add_argument("--cases", nargs="+", default=list(CASES)[:3])
    p.add_argument("--plain", action="store_true", help="without the waiting rule")
    p.add_argument("--empty", action="store_true")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    out = {}
    for name in a.cases:
        kw = CASES[name]
        how = dict(predict="constant velocity, at most 1.2 m") if kw is None else dict(radio=lambda n, place, seed: radio.Whole(n, place, seed, **kw))
        r, wd = walk.run("the same at 0.10 m/s" if a.plain else "rule, at 0.10 m/s", a.n, a.seed, True, threshold=0.3, furniture=not a.empty, empty=a.empty, seventh_at=walk.SEVENTH,
                         finder=correct.Told, body=lambda place, seed: body.Bodies(place, seed, standing=True), looks=looks.Looks, **how)
        out.update({f"{name}:{k}": v.numpy() for k, v in r.items()})
        into = wd.moves & (wd.along == 0)
        print(f"{name}: contact {int(r['hit'][into].sum())} of {int(into.sum())}, other {int(r['hit'][~into].sum())}, stood {r['stood'][~into].mean():.2f} s, way {r['walked'][~into].mean():.2f} m, known "
              f"{100 * r['known'].mean():.1f} %, within 8 cm {100 * r['near'].mean():.1f} %, fell {int(r['fell'].sum())}, off line {100 * r['off_line'].max():.1f} cm", flush=True)
    out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
