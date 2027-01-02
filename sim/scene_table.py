"""What the scene itself allows, whatever the model: geometry only, no sensors, no prediction (experiment 3, section 4b).

    python sim/scene_table.py

A thing (a box 40 x 30 cm) is pushed straight across erg's way. erg walks on, or starts to stop `AGE` after the first movement, as if
everything were seen perfectly from that moment. Contact: the disc of erg (18 cm) and the box overlap. Two cases: erg is not yet in
the track when the movement starts (its edge 0 to 0.6 m before it), or it is already in it. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import torch

AGE = 0.24                                           # s, at worst at 10 steps per second (record, section 2)
STOP = {0.15: 0.107, 0.10: 0.049, 0.05: 0.016}       # m, at most, erg's MuJoCo model with the ramped command
R, HX, HY = 0.18, 0.20, 0.15


def contact(distance, push, walk, react, inside):
    """Share of movements that end in contact. distance: from erg's way (its middle line) to the near side of the box at the start; the
    box is pushed 0.6 m beyond the line. react: erg stops (inside the track: it walks on, the faster way out)."""
    edge = HX + R
    ahead = torch.linspace(-edge, edge, 401) if inside else torch.linspace(edge, edge + 0.6, 401)
    t = torch.arange(0, (distance + 0.6) / push + 6, 0.02)
    brake = STOP[walk]
    T = 2 * brake / walk                                  # an even slowing-down over the measured distance
    u = (t - AGE).clamp(0, T)
    x = walk * t.clamp(max=AGE) + walk * u - walk * u * u / (2 * T) if react and not inside else walk * t
    y = distance + HY - (push * t).clamp(max=distance + HY + 0.6)
    dx = ((x[:, None] - ahead).abs() - HX).clamp(min=0)
    dy = (y.abs() - HY).clamp(min=0)[:, None]
    return 100 * ((dx ** 2 + dy ** 2).sqrt() <= R).any(0).float().mean().item()


def main():
    torch.set_num_threads(1)
    print("Time from the first movement until the box is 10 cm from erg's side, if erg is in the track:\n\n| box starts at | 0.3 m/s | 0.5 m/s | 1.0 m/s |\n|---|---:|---:|---:|")
    for d in (0.5, 1.0, 1.5):
        print(f"| {d} m | " + " | ".join(f"{(d - R - 0.10) / v:.1f} s" for v in (0.3, 0.5, 1.0)) + " |")
    print("\nContact, in % of the places erg can be in:\n\n| box starts at | pushed at | not yet in the track, walks on | stops, from 0.15 m/s | from 0.10 m/s | from 0.05 m/s | already in the track, walks on |\n|---|---:|---:|---:|---:|---:|---:|")
    for d in (0.5, 1.0, 1.5):
        for v in (0.3, 0.5, 1.0):
            row = [contact(d, v, 0.15, False, False), *(contact(d, v, s, True, False) for s in STOP), contact(d, v, 0.15, False, True)]
            print(f"| {d} m | {v} m/s | " + " | ".join(f"{x:.0f} %" for x in row) + " |")


if __name__ == "__main__":
    main()
