"""Table and paired differences from run.py's files: python score.py DIR. 95 % intervals by bootstrap over episodes.

Written by an AI assistant (Claude Code), 2027-01-01.
"""
import glob
import re
import sys

import numpy as np

runs = {}
for f in sorted(glob.glob(sys.argv[1] + "/*.npz")):
    runs.setdefault(re.sub(r"-\d+\.npz$", "", f.split("/")[-1]), []).append(np.load(f))
runs = {k: {m: np.concatenate([r[m] for r in v]) for m in ("hit", "done", "when")} for k, v in runs.items()}
rng = np.random.default_rng(0)


def interval(x):
    i = rng.integers(0, len(x), (4000, len(x)))
    return np.percentile(x[i].mean(1) * 100, [2.5, 97.5])


print("| condition | episodes | collision | 95 % interval | goal, no collision | neither | median time to goal |\n|---|---:|---:|---|---:|---:|---:|")
for k, r in sorted(runs.items(), key=lambda a: -a[1]["hit"].mean()):
    lo, hi = interval(r["hit"].astype(float))
    print(f"| `{k}` | {len(r['hit'])} | {100 * r['hit'].mean():.1f} % | {lo:.1f} to {hi:.1f} | {100 * r['done'].mean():.1f} % | {100 * (~r['hit'] & ~r['done']).mean():.1f} % | {np.nanmedian(r['when']):.1f} s |")
chain = "twin-model-model"
print("\n| difference in collisions (points) | | 95 % interval |\n|---|---:|---|")
for a, b in [("none", "true"), ("true-last", "true"), ("twin-last-plain", "true-last"), ("twin-model-plain", "twin-last-plain"), (chain, "twin-last-model"), (chain, "twin-model-plain"),
             (chain, "true"), (chain, "none"), (chain + "+delay3+loss0.1", chain), (chain + "+pose", chain), (chain + "-light", chain)]:
    if a in runs and b in runs and len(runs[a]["hit"]) == len(runs[b]["hit"]):
        d = runs[a]["hit"].astype(float) - runs[b]["hit"]
        lo, hi = interval(d)
        print(f"| `{a}` minus `{b}` | {100 * d.mean():+.1f} | {lo:+.1f} to {hi:+.1f} |")
