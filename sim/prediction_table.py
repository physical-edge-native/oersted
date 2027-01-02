"""Where can a prediction help at all? Geometry only: no sensors, no model (experiment 3, section 4c).

    python sim/prediction_table.py

A box (40 x 30 cm) is pushed straight across erg's way. Three ergs meet the same pushes:
  seen       stops when the box comes within 10 cm of the strip erg walks in (what stopping for what is in the way can do at best)
  predicted  stops as soon as the box moves, if it will be in erg's way within the horizon (the best any prediction from a movement can do)
  rule       never enters the track while the person stands there (contact 0 by its making; its cost is the waiting)
All act 0.24 s late and need erg's measured stopping distance. "Gain" is seen minus predicted: no prediction can gain more. Written by an AI
assistant (Claude Code), 2027-01-01.
"""
import torch

from scene_table import AGE, HX, HY, R, STOP

HORIZON = 2.0


def contact(distance, push, walk, when):
    """Share of contacts; distance from the middle of erg's way to the near side of the box. erg's middle is 0 to 1 m before the middle of the track."""
    ahead = torch.linspace(0, 1.0, 501)
    t = torch.arange(0, (distance + 0.6) / push + 4, 0.02)
    enters = max(distance - R - 0.10, 0.0) / push          # the box reaches the strip
    start = {"never": 1e9, "seen": enters + AGE, "predicted": max(enters - HORIZON, 0.0) + AGE}[when]
    T = 2 * STOP[walk] / walk
    u = (t - start).clamp(0, T)
    x = walk * t.clamp(max=start) + walk * u - walk * u * u / (2 * T)
    x = x[:, None].expand(-1, len(ahead))
    if when != "never":
        # erg stops only where stopping helps: not once it is in the track or has passed it
        at = walk * start
        on = torch.minimum(walk * t, torch.tensor(1e9))[:, None].expand_as(x)
        x = torch.where(ahead - at > HX + R, x, on)
    y = distance + HY - (push * t).clamp(max=distance + HY + 0.6)
    dx = ((x - ahead).abs() - HX).clamp(min=0)
    dy = (y.abs() - HY).clamp(min=0)[:, None]
    return 100 * ((dx ** 2 + dy ** 2).sqrt() <= R).any(0).float().mean().item()


def main():
    torch.set_num_threads(1)
    print("| box starts at | pushed at | erg walks at | walks on | seen | predicted | most a prediction can gain |\n|---|---:|---:|---:|---:|---:|---:|")
    for walk in STOP:
        for d in (0.5, 0.75, 1.0, 1.5):
            for v in (0.3, 0.5, 1.0):
                n, s, p = (contact(d, v, walk, w) for w in ("never", "seen", "predicted"))
                print(f"| {d} m | {v} m/s | {walk} m/s | {n:.0f} % | {s:.0f} % | {p:.0f} % | {s - p:.0f} |")


if __name__ == "__main__":
    main()
