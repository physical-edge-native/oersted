"""The patches for dyne (`--places-file`): positions in metres, as the devices' in devices.yaml, so that the split can
take a patch to a device near it; an edge between patches that touch, corners included.

    python sim/places.py > sim/places.txt

Written by an AI assistant (Claude Code), 2027-01-01.
"""
import world as w


def lines():
    out = [f"place {k} {x:.2f} {y:.2f} 0.1" for k, (x, y) in enumerate(w.PATCHES.tolist())]
    for j in range(w.PY):
        for i in range(w.PX):
            for di, dj in ((1, 0), (0, 1), (1, 1), (-1, 1)):
                if 0 <= i + di < w.PX and j + dj < w.PY:
                    out.append(f"edge {j * w.PX + i} {(j + dj) * w.PX + i + di}")
    return out


if __name__ == "__main__":
    print("\n".join(lines()))
