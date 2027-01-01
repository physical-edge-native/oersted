"""Tests of sim/pose.py. Written by an AI assistant (Claude Code), 2027-01-01."""
import math
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import pose  # noqa: E402
import world as w  # noqa: E402

torch.set_num_threads(1)   # many small tensors: more threads only wait for each other


def walk(kind, worse, frames=100, n=40):
    wd = w.World(n, 21)
    p = pose.Pose(kind, wd, torch.Generator().manual_seed(4), worse)
    for _ in range(frames):
        p.seen(wd.sense(p.p))
        cmd = torch.tensor([[0.1, 0.0, 0.05]]).expand(n, 3)
        wd.move(cmd)
        p.moved(cmd)
    turn = torch.remainder(p.yaw - wd.yaw + math.pi, 2 * math.pi) - math.pi
    return (p.p - wd.erg).norm(dim=-1).median().item(), turn.abs().median().item()


class Pose(unittest.TestCase):
    def test_reckoning_without_errors_is_exact(self):
        d, turn = walk("reckon", 0.0)
        self.assertLess(d, 1e-4)
        self.assertLess(turn, 1e-4)

    def test_one_correction_is_strong_across_the_room_and_weak_along_it(self):
        # all six sensors look across the room, from the long walls
        for offset, left in (((0.0, 0.06), 0.5), ((0.06, 0.0), 0.8)):
            wd = w.World(60, 22)
            wd.erg = torch.tensor([[2.0, 1.3]]).expand(60, 2)
            wrong = wd.erg + torch.tensor(offset)
            c, ok = pose.correction(wd.sense(), wrong)
            self.assertGreater(ok.float().mean().item(), 0.9)
            after = (wrong + c - wd.erg)[ok].norm(dim=-1).median().item()
            self.assertLess(after, left * 0.06)

    def test_both_is_closer_than_reckoning_alone(self):
        self.assertLess(walk("both", 2.0)[0], 0.7 * walk("reckon", 2.0)[0])


if __name__ == "__main__":
    unittest.main()
