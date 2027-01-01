"""Closed-loop episodes: python run.py CONDITION [--pred DIR] [--obs DIR] [--n 1000] [--seed 1] [--delay FRAMES] [--loss P]
[--pose-error SD] [--every FRAMES] [--out FILE.npz]. Conditions and measures: docs/design/2027-01-01-experiment-1.md.

Written by an AI assistant (Claude Code), 2027-01-01.
"""
import argparse
import math

import numpy as np
import torch

import chain
import pose
import world as w

WARM = 30           # frames before erg starts (3 s): the twin is there when erg arrives
LIMIT = 600         # frames (60 s)
OLD, UNKNOWN = 3, 10  # ages in frames: older than OLD is lowered, older than UNKNOWN is not entered

p = argparse.ArgumentParser()
p.add_argument("condition")
p.add_argument("--pred"); p.add_argument("--obs")
p.add_argument("--n", type=int, default=1000); p.add_argument("--seed", type=int, default=1)
p.add_argument("--delay", type=int, default=0); p.add_argument("--loss", type=float, default=0.0)
p.add_argument("--pose-error", type=float, default=0.0, help="standard deviation, cm and degrees, constant in an episode")
p.add_argument("--pose", choices=["true", "track", "reckon", "both"], default="true", help="how erg knows where it is (pose.py)")
p.add_argument("--worse", type=float, default=1.0, help="factor on the assumed errors of reckon")
p.add_argument("--every", type=int, default=1, help="frames from one set of tokens to the next (1: 10 per second)")
p.add_argument("--perfect", action="store_true", help="check: the true state in place of what the sensors give")
p.add_argument("--out")
a = p.parse_args()
torch.set_num_threads(1)
torch.set_grad_enabled(False)

wd = w.World(a.n, a.seed)
extra = torch.Generator().manual_seed(a.seed + 500)     # errors, loss: apart from the world's own stream
err_p = 0.01 * a.pose_error * torch.randn(a.n, 2, generator=extra)
err_y = math.radians(a.pose_error) * torch.randn(a.n, generator=extra)
pred = chain.SnModel(a.pred) if a.condition.startswith("twin-model") else None
obs = chain.SnModel(a.obs) if a.condition.endswith("-model") and a.condition.startswith("twin") else None
steer = chain.Controller()
where = pose.Pose(a.pose, wd, torch.Generator().manual_seed(a.seed + 900), a.worse) if a.pose != "true" else None
if obs or pred:
    owner = (obs or pred).part                           # the device that sends a patch's token
else:
    owner = torch.zeros(w.N_PATCH, dtype=torch.long)


def seen_now():
    if a.perfect:
        now = wd.occupied(wd.t)
        return now, torch.ones_like(now)
    return wd.twin()


def tokens():
    if a.condition == "none":
        return torch.ones(a.n, w.N_PATCH, 4)
    if a.condition.startswith("true"):
        now = wd.occupied(wd.t)
        later = [now, now] if a.condition == "true-last" else [wd.occupied(wd.t + 1.0), wd.occupied(wd.t + 2.0)]
        return chain.plain_tokens(now, *later, torch.ones_like(now))
    now, seen = seen_now()
    if pred:
        past = torch.cat([w.to_patches(frames[i]) for i in (-1, -6, -11)], -1)
        q = pred.forward(past)
        later = [w.to_cells(q[..., :9]), w.to_cells(q[..., 9:])]
    else:
        later = [now, now]
    if obs:
        x = torch.cat([w.to_patches(v) for v in (now, *later, seen)], -1)
        return torch.cat([obs.forward(x).clamp(0, 1), w.to_patches(seen).mean(-1, keepdim=True)], -1)
    return chain.plain_tokens(now, *later, seen)


sensing = a.condition.startswith("twin")
frames, sent, off_p, off_y = [], [], [], []
held = torch.zeros(a.n, w.N_PATCH, 4)
stamp = torch.full((a.n, w.N_PATCH), -999)
hit = torch.zeros(a.n, dtype=torch.bool); done = hit.clone()
when = torch.full((a.n,), float("nan")); nearest = torch.full((a.n,), 9.0)
for k in range(WARM + LIMIT):
    if sensing:
        frame = wd.sense(where.p if where else wd.erg + err_p)
        if where:
            where.seen(frame)
        frames = (frames + [seen_now()[0]])[-11:]
    if len(frames) == 11 or not sensing:
        if k % a.every == 0:
            sent.append((k, tokens()))
        if sent and k - sent[0][0] >= a.delay:
            born, tok = sent.pop(0)
            got = torch.rand(a.n, int(owner.max()) + 1, generator=extra)[:, owner] >= a.loss
            held = torch.where(got[..., None], tok, held)
            stamp = torch.where(got, born, stamp)
    cmd = torch.zeros(a.n, 3)
    if k >= WARM:
        age = k - stamp
        old = (age > OLD).float() * 0.3 * age * w.DT / chain.CAP
        tok = torch.cat([(held[..., :3] - old[..., None]).clamp(min=0), held[..., 3:]], -1)
        tok = torch.where((age > UNKNOWN)[..., None], torch.tensor(0.0), tok)
        cmd = steer(tok, where.p, where.yaw, wd.goal) if where else steer(tok, wd.erg + err_p, wd.yaw + err_y, wd.goal)
        cmd = torch.where((age.min(1).values > UNKNOWN)[:, None], torch.tensor(0.0), cmd)
        cmd = torch.where((hit | done)[:, None], torch.tensor(0.0), cmd)
    live = ~(hit | done)
    wd.move(cmd)
    if where:
        where.moved(cmd)
        if k >= WARM:
            off_p.append(torch.where(live, (where.p - wd.erg).norm(dim=-1), torch.tensor(float("nan"))))
            off_y.append(torch.where(live, torch.remainder(where.yaw - wd.yaw + math.pi, 2 * math.pi).sub(math.pi).abs(), torch.tensor(float("nan"))))
    if k >= WARM:
        gap = wd.gap(wd.t)
        nearest = torch.where(live, torch.minimum(nearest, gap), nearest)
        hit |= live & (gap <= 0)
        arrived = live & ~hit & ((wd.erg - wd.goal).norm(dim=-1) < 0.2)
        when = torch.where(arrived, (k - WARM) * w.DT, when)
        done |= arrived
        if bool((hit | done).all()):
            break
name = a.condition + (f"+delay{a.delay}" if a.delay else "") + (f"+loss{a.loss}" if a.loss else "") + (f"+pose{a.pose_error:g}" if a.pose_error else "") + (f"+every{a.every}" if a.every > 1 else "") + (f"+{a.pose}" if where else "") + (f"+worse{a.worse:g}" if a.worse != 1 else "")
print(f"{name:32s} n {a.n}  collision {100 * hit.float().mean():5.1f} %  goal {100 * done.float().mean():5.1f} %  neither {100 * (~hit & ~done).float().mean():5.1f} %  median time {when.nanmedian():.1f} s")
errors = {}
if where:
    errors = {"position": torch.stack(off_p).numpy(), "heading": torch.stack(off_y).numpy()}
    q = [np.nanpercentile(v, [50, 90]) * f for v, f in zip(errors.values(), (100, 180 / math.pi))]
    print(f"{'':32s} position error median {q[0][0]:.1f} cm, 90th percentile {q[0][1]:.1f} cm; heading {q[1][0]:.1f} and {q[1][1]:.1f} degrees")
if a.out:
    np.savez(a.out, hit=hit.numpy(), done=done.numpy(), when=when.numpy(), nearest=nearest.numpy(), **errors)
