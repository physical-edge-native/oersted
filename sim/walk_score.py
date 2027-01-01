"""Tables from walk.py's files: python sim/walk_score.py FILE.npz ... [--pairs "A" "B" ...]  (each pair: A minus B)

Contact: share of the pushes into erg's way that end in contact. Standing and way: episodes in which nothing came into the way. 95 %
intervals by bootstrap over episodes; the differences are paired. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import argparse

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("files", nargs="+")
p.add_argument("--pairs", nargs="*", default=[])
a = p.parse_args()
rolls = [np.load(f) for f in a.files]
get = lambda k: np.concatenate([r[k] for r in rolls])
rng = np.random.default_rng(0)


def interval(x):
    return np.percentile(x[rng.integers(0, len(x), (4000, len(x)))].mean(1), [2.5, 97.5])


into = get("moves") & (get("along") == 0)
names = [k[:-4] for k in rolls[0].files if k.endswith(":hit")]
print(f"{len(into)} episodes, {into.sum()} pushes into the way\n")
print("| | contact | 95 % interval | standing where nothing came | way in the same time |\n|---|---:|---|---:|---:|")
for n in names:
    h = 100 * get(n + ":hit")[into].astype(float)
    lo, hi = interval(h)
    print(f"| {n} | {h.mean():.1f} % | {lo:.1f} to {hi:.1f} | {get(n + ':stood')[~into].mean():.2f} s | {get(n + ':walked')[~into].mean():.2f} m |")
if a.pairs:
    print("\n| difference | contact, points | 95 % interval | standing, s | 95 % interval |\n|---|---:|---|---:|---|")
for x, y in zip(a.pairs[::2], a.pairs[1::2]):
    d = 100 * (get(x + ":hit")[into].astype(float) - get(y + ":hit")[into])
    t = (get(x + ":stood") - get(y + ":stood"))[~into]
    (lo, hi), (l2, h2) = interval(d), interval(t)
    print(f"| {x} minus {y} | {d.mean():+.1f} | {lo:+.1f} to {hi:+.1f} | {t.mean():+.2f} | {l2:+.2f} to {h2:+.2f} |")
