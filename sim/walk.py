"""Experiment 3, closed loop along erg's way: what the rules give and what they cost.

    python sim/walk.py --n 250 --seed S [--film] [--layouts | --later | --prediction MODEL_DIR] [--out FILE.npz]

erg walks along its line and may slow down or stop; it does not go around. It sees only what the room's devices see, 4 frames (0.26 s)
old. All policies meet the same episodes. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import argparse

import numpy as np
import torch

import chain
import person as P
import warn as W
import world as w

OLD = 4                     # frames between a sensor's frame and erg acting on it
HALF = 0.20 + w.ERG_R       # from a thing's middle to erg's middle where its track begins
SIX = list(w.SENSORS)
POLICIES = {
    # name: (walking speed, stops for what is in its way, rule, distance kept before a track)
    "walks on": (0.15, False, None, 0.0),
    "stops for what is in its way": (0.15, True, None, 0.0),
    "the same at 0.10 m/s": (0.10, True, None, 0.0),
    "the same at 0.05 m/s": (0.05, True, None, 0.0),
    "rule: waits before the track": (0.15, True, "wait", 0.15),
    "rule, 0.30 m before the track": (0.15, True, "wait", 0.30),
    "rule only if the person is behind the thing": (0.15, True, "behind", 0.15),
    "rule: slows down to 0.05 m/s": (0.15, True, "slow", 0.15),
}
# chosen after the counted runs of the policies above
LATER = {
    "rule, at 0.10 m/s": (0.10, True, "wait", 0.15),
    "rule only if the person is behind the thing, at 0.10 m/s": (0.10, True, "behind", 0.15),
}
AHEAD = (0, 1, 2, 3)        # the horizons used: 0.5, 1, 1.5 and 2 s
# --prediction: each of these without a prediction, with constant velocity and with the trained model
WITH = ["stops for what is in its way", "the same at 0.10 m/s", "rule: waits before the track", "rule, at 0.10 m/s", "rule only if the person is behind the thing, at 0.10 m/s"]


def standing(seen, dwell, y):
    """Where a thing is at which somebody stands (x, NaN if none), and whether the person is farther from erg's way than it."""
    near = W.spread((dwell > 0).float(), 0.3) > 0
    thing, man = (seen.old & near).float(), (seen.arrived & near).float()
    mean = lambda m, c: (m * w.CELLS[:, c]).sum(1) / m.sum(1)
    there = (dwell > 0).any(1) & (thing.sum(1) > 0) & (man.sum(1) > 0)
    x = torch.where(there, mean(thing, 0), torch.tensor(float("nan")))
    close = (mean(thing, 1) - y).abs() < 1.3
    behind = (mean(man, 1) - y).abs() > (mean(thing, 1) - y).abs() + 0.05
    return torch.where(close, x, torch.tensor(float("nan"))), behind


LAYOUTS = {                 # only sensors at hand: seven
    "level": ((), False),
    "every second one at 50 cm": ((0, 2, 4), False),
    "all at 50 cm": (tuple(range(6)), False),
    "a seventh on the short wall, along erg's way": ((), True),
    "the seventh, and every second one at 50 cm": ((0, 2, 4), True),
}
SEVENTH = (0.35, 1.35, 0)


def run(name, n, seed, film, layout="level", predict=None, threshold=0.5, empty=False, perfect=False, off=0.0, wider=0.0, idle=0.0, furniture=False, finder=None, body=None,
        seventh_at=None, watch=None, radio=None, eyes=None, looks=None):
    """predict: None, "constant velocity", or a model (chain.SnModel). erg then also stops when something is predicted, above the threshold, to
    be within 10 cm of it at the time it would be there. empty: nothing in the room. perfect: the true state in place of the sensors.
    wider: m, added to the 10 cm beside erg and to the view ahead. idle: waits of 1 s at random, this many per second of walking. Both are controls
    that stand without predicting. off: m, how far erg is from where the devices think it is, in a random direction, the same all the time.
    finder(start, seed): what the devices find out about erg's place (correct.Finder); without it they know it. body(start, seed): erg's walking body
    (body.Bodies); without it erg is a point that follows its command exactly. seventh_at: another place for the seventh sensor.
    watch: called after every step with what there is to see (film.py).
    radio(n, place, seed): radio.Radio with the share of lost messages; needs a finder and the prediction "at most 1.2 m".
    eyes: world.Eyes: what does not come back to the sensors, and their errors.
    looks(bodies): looks.Looks: erg's shape as the sensors see it, in place of a disc; needs a body."""
    speed, stops, rule, keep = {**POLICIES, **LATER}[name]
    raised, seventh = LAYOUTS[layout]
    w.SENSORS = SIX + [seventh_at or SEVENTH] * (seventh or seventh_at is not None)
    wd, seen, views = P.Person(n, seed, around=True, film=film, empty=empty, furniture=furniture), W.Seen(n), []
    angle = 2 * np.pi * torch.rand(n, generator=torch.Generator().manual_seed(seed))
    error = off * torch.stack([angle.cos(), angle.sin()], -1)
    wd.raised, wd.eyes = raised, eyes
    x, v = torch.full((n,), 3.6), torch.zeros(n)
    hit, stood, slow = torch.zeros(n, dtype=torch.bool), torch.zeros(n), torch.zeros(n)
    hit_speed = torch.zeros(n)
    frames = int(P.LENGTH / P.DT)
    pictures, pause, dice = [], torch.zeros(n), torch.Generator().manual_seed(seed + 300)
    place = torch.stack([x, wd.y], -1)
    radio = radio and radio(n, place, seed)
    unknown, sent = None, torch.zeros(n)
    finder, body, known, off_line = finder and finder(place, seed), body and body(place, seed), [], torch.zeros(n)
    wd.looks, within8 = looks and looks(body), []
    for _ in range(frames):
        wd.erg = place
        if radio:
            radio.begin(wd)
            frame = wd.sense(radio.at, radio.evidence_heard(), radio.area)
            finder.update(frame, radio.at, radio.shares_heard())
            now, later, unknown = radio.predict(wd.twin()[0], 12)
            dwell = seen.update(now, wd.t)
        else:
            frame, now, dwell = W.frames_of(wd, seen, finder.at if finder else wd.erg + error, perfect)
        if finder:
            if not radio:
                finder.update(frame)
            known.append((finder.at - wd.erg).norm(dim=-1) < 0.05)
            within8.append((finder.at - wd.erg).norm(dim=-1) < 0.08)
            x = finder.at[:, 0]                           # all that is decided below is decided from there
        pictures = (pictures + [now])[-16:]
        if not radio:
            later = []
        if predict is not None and not radio and len(pictures) == 16:
            if hasattr(predict, "maps"):
                later = predict.maps(pictures, dwell)
            elif isinstance(predict, str):
                later = W.constant_velocity(now, pictures[-1 - W.BACK[0]], **{"constant velocity": {}, "constant velocity, short reach": dict(R=3), "constant velocity, at most 1.2 m": dict(most=12)}[predict])
            else:
                q = predict.forward(W.inputs(pictures, dwell, False, False))
                later = [w.to_cells(q[..., 9 * i:9 * i + 9]) for i in range(5)]
        views = (views + [(now, *standing(seen, dwell, wd.y), later)])[-OLD - 1:]
        want = torch.full((n,), speed if wd.t >= P.WARM else 0.0)
        pic, at, behind, later = views[0]
        if wd.t >= P.WARM:
            if stops:                                     # something within 10 cm of its body on the next 25 cm
                ahead = x[:, None] - w.CELLS[:, 0]
                lane = (ahead > -0.05) & (ahead < 0.25 + W.NEAR + wider) & ((w.CELLS[:, 1] - wd.y[:, None]).abs() < W.NEAR + wider)
                want = torch.where(((pic > 0.5) & lane).any(1), torch.tensor(0.0), want)
                for i in AHEAD if later else ():
                    there = torch.stack([x - speed * (W.HORIZONS[i] - OLD * P.DT), wd.y], -1)
                    near = (w.CELLS - there[:, None]).norm(dim=-1) < W.NEAR
                    want = torch.where(((later[i] > threshold) & near).any(1), torch.tensor(0.0), want)
            if rule:
                gap = x - at - HALF                       # to the track of the thing; negative inside it: then erg walks on and out
                on = (gap > 0) & (gap < keep + 0.11 + 0.15 * OLD * P.DT)
                if rule == "behind":
                    on &= behind
                want = torch.where(on, torch.tensor(0.0), want) if rule != "slow" else torch.where((gap < keep + 0.11) & (gap > -2 * HALF), want.clamp(max=0.05), want)
        if idle and wd.t >= P.WARM:
            begins = (pause <= 0) & (torch.rand(n, generator=dice) < idle * P.DT)
            pause = torch.where(begins, torch.tensor(1.0), pause - P.DT)
            want = torch.where(pause > 0, torch.tensor(0.0), want)
        if radio:                                         # nothing is known there: not entered
            lane = (x[:, None] - w.CELLS[:, 0] > 0) & (x[:, None] - w.CELLS[:, 0] < 0.25 + W.NEAR) & ((w.CELLS[:, 1] - wd.y[:, None]).abs() < W.NEAR)
            want = torch.where((unknown & lane).any(1), torch.tensor(0.0), want)
            sent = torch.maximum(torch.minimum(want, sent + 0.2 * P.DT), sent - 0.2 * P.DT)   # what the PC takes erg to do
            want = radio.command(want)
        v = torch.maximum(torch.minimum(want, v + 0.2 * P.DT), v - 0.2 * P.DT)
        if body:
            place = body.step(v, finder.at if finder else place, wd.y, P.DT)
            off_line = torch.maximum(off_line, (place[:, 1] - wd.y).abs())
        else:
            place = torch.stack([place[:, 0] - v * P.DT, wd.y], -1)
        x = place[:, 0]
        if finder:
            finder.walk_on(sent if radio else v, body and body.side)                            # the PC gives the speed, so it knows it
        if radio:
            radio.places(finder.at)
        wd.erg = place
        if watch:
            watch(dict(t=wd.t, wd=wd, now=now, later=later, found=finder.at if finder else place, v=v, body=body))
        wd.t += P.DT
        now_hit = (wd.gap(wd.t) <= 0) & ~hit
        hit_speed = torch.where(now_hit, v, hit_speed)
        hit |= now_hit
        if wd.t >= P.WARM:
            stood += (v < 0.02) * P.DT
    out = {"hit": hit, "speed": hit_speed, "stood": stood, "walked": 3.6 - x}
    if finder:
        out["known"] = torch.stack(known[int(P.WARM / P.DT):]).float().mean(0)
        out["near"] = torch.stack(within8[int(P.WARM / P.DT):]).float().mean(0)
    if body:
        out.update(fell=torch.tensor(body.fell), off_line=off_line)
    return out, wd


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=250)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--control", help="the trained model: no prediction, constant velocity, a wider margin and the model, at 0.10 m/s")
    p.add_argument("--furniture", action="store_true", help="something stands close to erg's way")
    p.add_argument("--layouts", action="store_true", help="two policies with every placing of the sensors")
    p.add_argument("--later", action="store_true", help="the policies chosen after the first counted runs")
    p.add_argument("--prediction", help="the trained model: compare without a prediction, constant velocity, and the model")
    p.add_argument("--thresholds", type=float, nargs=2, default=(0.5, 0.5), help="for constant velocity and the model")
    p.add_argument("--film", action="store_true", help="the distances and speeds proposed for the film (person.py)")
    p.add_argument("--out")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    out = {}
    runs = [(p_, l, None) for l in LAYOUTS for p_ in ("stops for what is in its way", "rule: waits before the track")] if a.layouts else [(p_, "level", None) for p_ in (LATER if a.later else POLICIES)]
    if a.prediction:
        runs = [(p_, "level", q) for p_ in WITH for q in (None, "constant velocity", "model")]
        model = chain.SnModel(a.prediction)
    if a.control:
        model, out_of = chain.SnModel(a.control), {"no prediction": {}, "constant velocity": dict(predict="constant velocity", threshold=0.3),
                                                   "20 cm more margin": dict(wider=0.20), "model at 0.01": dict(threshold=0.01)}
        out_of["model at 0.01"]["predict"] = model
        for policy in ("the same at 0.10 m/s", "rule, at 0.10 m/s"):
            for how, kw in out_of.items():
                r, wd = run(policy, a.n, a.seed, a.film, furniture=a.furniture, **kw)
                out.update({f"{policy} / {how}:{k}": v.numpy() for k, v in r.items()})
        runs = []
    for policy, layout, q in runs:
        r, wd = run(policy, a.n, a.seed, a.film, layout, model if q == "model" else q, a.thresholds[q == "model"])
        name = f"{policy} / {layout}" if a.layouts else f"{policy} / {q or 'no prediction'}" if a.prediction else policy
        out.update({f"{name}:{k}": v.numpy() for k, v in r.items()})
        into = wd.moves & (wd.along == 0)
        print(f"{name:45s}  contact {100 * r['hit'].float().mean():5.1f} % (pushed into the way: {100 * r['hit'][into].float().mean():5.1f} %), stood {r['stood'][~into].mean():.1f} s where nothing came, walked {r['walked'].mean():.2f} m", flush=True)
    out.update(moves=wd.moves.numpy(), along=wd.along.numpy(), passes=wd.passes.numpy(), push=wd.push.numpy())
    if a.out:
        np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
