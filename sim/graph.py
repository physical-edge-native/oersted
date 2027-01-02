"""The fallback of experiment 4 for `dyne partition --from-graph`: constant velocity per patch and the global model that finds erg.

    python sim/graph.py OUT.dcg [--reach 4]      10 steps per second

A unit is a patch of 3 x 3 cells. In a step it needs, from every patch at most `reach` patches away along x and y, the 9 cells (one byte each) and the
shift found there (two bytes): 11 bytes. The cells of 0.52 s ago it has kept. With nothing moved farther than 1.2 m, 4 patches are enough; as first
simulated it was 8. Operations are counted from the formula, not measured. The evidence: every sensor sends each board the cells
it can see of that board's patches, 2 bits per cell, 3 bytes per patch (`deliveries`). The seventh sensor's board, room6, has no patches.
Written by an AI assistant (Claude Code), 2027-01-01."""
import argparse
import json
import math

NX, NY = 14, 9                      # patches of 0.3 m
SHIFTS, AROUND = 13 * 13, 81        # shifts tried; cells compared for each
SENSORS = [(0.672, 0.35, 90), (2.017, 0.35, 90), (3.1, 0.35, 90), (0.672, 2.284, -90), (2.017, 2.284, -90), (3.361, 2.284, -90), (0.35, 1.35, 0)]
OPS = SHIFTS * AROUND * 3 + 4 * 9 * 4


def area(x, y):
    """Three areas along the room, 5, 4 and 5 patches wide, on each side: what stands in front of each sensor. Areas that do not touch are 5 patches apart.
    An area stays on one device; which one is up to dyne, so that it can plan for the loss of a board."""
    return (0 if x < 5 else 1 if x < 9 else 2) + (0 if y < 5 else 3)


def sees(sensor, x, y):
    """Whether the sensor can see a cell of the patch: 45 degrees wide, 3.5 m far. A cell's corner counts, so this is rather too much than too little."""
    sx, sy, yaw = sensor
    for i in range(4):
        for j in range(4):
            dx, dy = 0.3 * x + 0.1 * i - sx, 0.3 * y + 0.1 * j - sy
            turn = (math.degrees(math.atan2(dy, dx)) - yaw + 180) % 360 - 180
            if math.hypot(dx, dy) <= 3.6 and abs(turn) <= 22.5:
                return True
    return False


def graph(reach):
    place = lambda i: (i % NX, i // NX)
    units = [dict(id=i, field=0, compute=OPS, memory=9 * 8 + 4, rate_hz="10/1", pin=None, pos=[round(0.15 + 0.3 * x, 2), round(0.15 + 0.3 * y, 2), 0.1],
                  group=area(x, y), sensor=None, zone=None) for i in range(NX * NY) for x, y in [place(i)]]
    near = lambda i, j: i != j and max(abs(p - q) for p, q in zip(place(i), place(j))) <= reach
    couplings = [dict(src=j, dst=i, strength="1/1", timescale_s="inf", kind="info", bytes=11) for j in range(NX * NY) for i in range(NX * NY) if near(i, j)]
    return dict(version=1, fields=[dict(id=0, reach=dict(kind="finite", hops=1), solve="explicit", form="values", role="local", label="occupancy")],
                units=units, couplings=couplings,
                reduction=[dict(up=3, down=2, bytes=4, every=1)],
                deliveries=[dict(unit=i, device=f"room{k}", bytes=3) for i in range(NX * NY) for k, s in enumerate(SENSORS) if sees(s, *place(i))])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--reach", type=int, default=4)
    a = p.parse_args()
    g = graph(a.reach)
    with open(a.out, "w", newline="\n") as f:
        json.dump(g, f)
    print(len(g["units"]), "patches,", len(g["couplings"]), "couplings")
