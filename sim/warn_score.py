"""Experiment 3, open loop: missed blocks and false alarms from warn.py's rolls.

    python sim/warn_score.py --tune TUNE.npz ... --test TEST.npz ...

An alarm is a method's score above its threshold. The threshold of every method, period and horizon is the lowest with at most 20 % false
alarms on the tuning rolls (other seeds than the test). A block is missed if there is no alarm by the time erg needs (NEED before the way is
blocked); the age of the data is simulated: erg acts on the newest frame that could have reached it. Written by an AI assistant (Claude
Code), 2027-01-01.
"""
import argparse

import numpy as np

HORIZONS = (0.5, 1.0, 1.5, 2.0, 3.0)
PERIODS = (0.05, 0.1, 0.2, 0.4)
NEED = 0.107 / 0.15 + 0.10 / 0.15          # s: erg's stop and the distance kept
BEFORE, AFTER = 0.031 + 0.009, 0.001 + 0.009 + 0.020    # s at worst: read-out and evidence to the PC; models, tokens, erg's step
MANY = 0.20


def load(files):
    rolls = [np.load(f) for f in files]
    return {k: (rolls[0][k] if k == "times" else np.concatenate([r[k] for r in rolls])) for k in rolls[0].files}


def as_acted(d, name, period):
    """Times at which erg acts on a new step, and the score behind each: (steps,), (episodes, steps, horizons)."""
    t = d["times"]
    steps = np.arange(t[0] + 0.5, t[-1], period)
    frame = np.searchsorted(t, steps - BEFORE, side="right") - 1
    return steps + AFTER, d["s:" + name][:, frame].astype(np.float32)


def alarms(d, times, s, threshold):
    """For every episode: did an alarm stand at the last moment that helps; the longest false alarm, s, if nothing ever blocks."""
    on = s > threshold
    period = times[1] - times[0]
    k = np.searchsorted(times, d["blocked"] - NEED, side="right") - 1
    warned = on[np.arange(len(on)), np.clip(k, 0, len(times) - 1)] & (k >= 0)
    run, longest = np.zeros(len(on)), np.zeros(len(on))
    for j in range(len(times)):
        run = (run + period) * on[:, j]
        longest = np.maximum(longest, run)
    return warned, longest


def evaluate(tune, test, name, period, h):
    (tt, ts), (et, es) = as_acted(tune, name, period), as_acted(test, name, period)
    free = np.isinf(tune["blocked"])
    threshold = None
    for c in ([0.5] if name == "rule" else np.linspace(0.02, 0.98, 49)):
        if (alarms(tune, tt, ts[..., h], c)[1][free] > 0.5).mean() <= MANY or name == "rule":     # the rule is on or off: its false alarms are its cost, not a setting
            threshold = c
            break
    if threshold is None:
        threshold = 1.0                                        # never alarms: it cannot stay below the limit
    warned, longest = alarms(test, et, es[..., h], threshold)
    return ~warned, longest > 0.5, threshold


def interval(x):
    rng = np.random.default_rng(0)
    return np.percentile(x[rng.integers(0, len(x), (2000, len(x)))].mean(1) * 100, [2.5, 97.5])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tune", nargs="+", required=True)
    p.add_argument("--test", nargs="+", required=True)
    a = p.parse_args()
    tune, test = load(a.tune), load(a.test)
    names = [k[2:] for k in test if k.startswith("s:")]
    b = ~np.isinf(test["blocked"])
    # an earlier block than the first step erg could act on counts for nobody
    b &= test["blocked"] - NEED > test["times"][0] + 0.6
    free = np.isinf(test["blocked"])
    lead = test["blocked"] - test["start"]
    print(f"{b.sum()} blocked and {free.sum()} free episodes; first movement less than {NEED:.2f} s before the block in {100 * (lead[b] < NEED).mean():.0f} %\n")
    miss, rule = {}, evaluate(tune, test, "rule", 0.1, 3)
    print("| method | horizon | period | missed blocks | 95 % interval | false alarms | missed, slow (under 0.5 m/s) | missed, fast (from 0.7 m/s) |\n|---|---:|---:|---:|---|---:|---:|---:|")
    for name in names:
        for period, h in [(0.1, h) for h in range(5)] + [(q, 3) for q in PERIODS if q != 0.1]:
            m, f, _ = evaluate(tune, test, name, period, h)
            miss[name, period, h] = m
            lo, hi = interval(m[b].astype(float))
            slow, fast = b & (test["push"] < 0.5), b & (test["push"] >= 0.7)
            print(f"| {name} | {HORIZONS[h]} s | {period} s | {100 * m[b].mean():.1f} % | {lo:.1f} to {hi:.1f} | {100 * f[free].mean():.1f} % | {100 * m[slow].mean():.1f} % | {100 * m[fast].mean():.1f} % |")
    print("\n| difference in missed blocks (points, horizon 2 s) | | 95 % interval |\n|---|---:|---|")
    pairs = [(f"{n}, 0.1 s minus 0.05 s", (n, 0.1, 3), (n, 0.05, 3)) for n in names if "model" in n]
    pairs += [(f"{n}, 0.2 s minus 0.1 s", (n, 0.2, 3), (n, 0.1, 3)) for n in names if "model" in n]
    pairs += [(f"{x} minus {y}", (x, 0.1, 3), (y, 0.1, 3)) for x, y in (("model", "constant velocity"), ("model", "last value"), ("model with approach", "model"), ("small model", "model")) if x in names]
    for text, x, y in pairs:
        d = (miss[x].astype(float) - miss[y])[b]
        lo, hi = interval(d)
        print(f"| {text} | {100 * d.mean():+.1f} | {lo:+.1f} to {hi:+.1f} |")
    print("\n| alarm in the half second after the person has arrived, before anything moves (period 0.1 s, horizon 2 s) | episodes that will move | that stop but will not move |\n|---|---:|---:|")
    for name in names:
        times, s = as_acted(test, name, 0.1)
        on = s[..., 3] > evaluate(tune, test, name, 0.1, 3)[2]
        # the first half second after arriving, which every episode with a stop has in full before anything moves
        window = (times[None] > test["arrive"][:, None]) & (times[None] <= test["arrive"][:, None] + 0.5)
        any_ = (on & window).any(1)
        m, n = test["moves"], ~test["moves"] & ~test["passes"]
        print(f"| {name} | {100 * any_[m].mean():.1f} % | {100 * any_[n].mean():.1f} % |")
    with_rule = {n: miss[n, 0.1, 3] & rule[0] for n in names if n != "rule"}
    print("\n| with the rule added (period 0.1 s, horizon 2 s) | missed blocks | missed, fast | false alarms of the rule alone |\n|---|---:|---:|---:|")
    fast = b & (test["push"] >= 0.7)
    for n, m in with_rule.items():
        print(f"| {n} | {100 * m[b].mean():.1f} % | {100 * m[fast].mean():.1f} % | {100 * rule[1][free].mean():.1f} % |")


if __name__ == "__main__":
    main()
