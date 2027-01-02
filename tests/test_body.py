"""sim/body.py and the finder in the closed loop. The body's tests need a checkout of erg (its path in ERG) and mujoco; skipped without them.
Written by an AI assistant (Claude Code), 2027-01-01."""
import os
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import correct  # noqa: E402
import walk  # noqa: E402

try:
    import body
except ImportError:
    body = None
torch.set_num_threads(1)
HOW = dict(predict="constant velocity, at most 1.2 m", threshold=0.3, seventh_at=walk.SEVENTH)


class Found(unittest.TestCase):
    def test_found_erg_crosses_an_empty_room_without_a_stop(self):
        known, _ = walk.run("rule, at 0.10 m/s", 6, 5, True, empty=True, **HOW)
        found, _ = walk.run("rule, at 0.10 m/s", 6, 5, True, empty=True, finder=correct.Finder, **HOW)
        self.assertTrue(torch.allclose(found["walked"], known["walked"]))
        self.assertGreater(found["known"].min().item(), 0.95)

    def test_a_wrong_belief_makes_erg_stand_for_itself(self):
        class Lost(correct.Finder):
            def update(self, frame):
                self.at = self.at + torch.tensor([0.0, 0.01])      # wanders off 1 cm per step
        r, _ = walk.run("rule, at 0.10 m/s", 4, 5, True, empty=True, finder=Lost, **HOW)
        self.assertLess(r["known"].max().item(), 0.05)
        self.assertGreater(r["stood"].min().item(), 1.0)


@unittest.skipUnless(body, "no checkout of erg in ERG, or no mujoco")
class Body(unittest.TestCase):
    def test_keeps_its_line_from_a_wrong_side_and_stops(self):
        start = torch.tensor([[3.6, 0.7], [3.6, 0.7]])
        b, line = body.Bodies(start, 3), torch.tensor([0.66, 0.74])
        place = start
        for _ in range(110):
            place = b.step(torch.full((2,), 0.1), place, line, 0.065)
        self.assertLess((place[:, 1] - line).abs().max().item(), 0.025)
        self.assertTrue(0.5 < (3.6 - place[:, 0]).min().item() and (3.6 - place[:, 0]).max().item() < 0.75)
        before = place
        for _ in range(46):
            place = b.step(torch.zeros(2), place, line, 0.065)
        self.assertLess((place - before).norm(dim=1).max().item(), 0.06)
        self.assertFalse(b.fell.any())


if __name__ == "__main__":
    unittest.main()
