"""Finding erg's real shape: correct.statements, correct.Told and sim/looks.py (the last needs erg and mujoco).
Written by an AI assistant (Claude Code), 2027-01-01."""
import math
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import correct  # noqa: E402
import walk  # noqa: E402
import world as w  # noqa: E402

try:
    import body
    import looks
except ImportError:
    body = None
torch.set_num_threads(1)


def frame(r):
    """One sensor at the origin that looks along x with one zone."""
    return torch.zeros(1, 2), torch.zeros(1, 1), torch.tensor([[[r]]]), torch.zeros(1, 1, 1, dtype=torch.bool)


class Statements(unittest.TestCase):
    def test_sure_along_the_ray_and_unsure_across(self):
        W, y = correct.statements(frame(2.0), torch.tensor([[[2.0, 0.1]]]))         # says: 2.075 along x; believed 2.0, and 0.1 beside
        self.assertAlmostEqual(W[0, 0, 0, 0].item(), 400, places=2)
        self.assertAlmostEqual(W[0, 0, 1, 1].item(), 1 / (0.05 ** 2 + 0.1 ** 2), places=2)
        self.assertAlmostEqual(y[0, 0, 0].item(), 400 * 0.075, places=3)
        self.assertAlmostEqual(y[0, 0, 1].item(), -0.1 / (0.05 ** 2 + 0.1 ** 2), places=3)

    def test_a_reading_of_something_else_says_nothing(self):
        W, y = correct.statements(frame(2.0), torch.tensor([[[2.3, 0.0]]]))
        self.assertEqual((W.abs().max().item(), y.abs().max().item()), (0.0, 0.0))

    def test_an_old_place_gives_the_same_statement(self):
        a, b = (correct.Told(torch.tensor([[2.0, 0.0]]), 1) for _ in range(2))
        a.at = b.at = torch.tensor([[2.05, 0.01]])
        a.update(frame(2.0))
        b.update(frame(2.0), at=torch.tensor([[[2.02, -0.01]]]))
        self.assertTrue(torch.allclose(a.at, b.at, atol=1e-6))

    def test_follows_what_erg_was_told(self):
        f = correct.Told(torch.zeros(1, 2), 1)
        f.at = torch.zeros(1, 2)
        for _ in range(100):
            f.walk_on(torch.tensor([0.1]), torch.tensor([0.02]))
        self.assertTrue(torch.allclose(f.at, torch.tensor([[-0.65, -0.13]]), atol=1e-5))


@unittest.skipUnless(body, "no checkout of erg in ERG, or no mujoco")
class Looks(unittest.TestCase):
    def test_what_comes_back_is_erg_where_it_is(self):
        keep, w.SENSORS = w.SENSORS, walk.SIX + [walk.SEVENTH]
        self.addCleanup(setattr, w, "SENSORS", keep)
        start = torch.tensor([[2.0, 0.9], [3.2, 1.4]])
        b = body.Bodies(start, 4)
        for _ in range(40):
            place = b.step(torch.full((2,), 0.1), start, start[:, 1], 0.065)
        self.assertTrue(torch.allclose(torch.tensor(b.at_raw(1), dtype=torch.float32), place[1], atol=1e-5))
        look = looks.Looks(b, 0.03)
        r = look.ranges().reshape(2, 7, w.ZONES, w.SUB)[..., 0]
        seen = r < w.RANGE
        self.assertTrue((seen.sum((1, 2)) >= 3).all())
        for s, (x, y, yaw) in enumerate(w.SENSORS):
            a = torch.deg2rad(torch.tensor(float(yaw))) + ((torch.arange(w.ZONES) + 0.5) / w.ZONES - 0.5) * w.FOV
            hit = torch.tensor([x, y]) + r[:, s, :, None] * torch.stack([a.cos(), a.sin()], -1)
            wide = r[:, s] * math.radians(45 / 16)
            self.assertTrue(((hit - place[:, None]).norm(dim=-1) - wide < 0.22)[seen[:, s]].all(), s)
        self.assertTrue((looks.Looks(b, 1.0).ranges() == w.RANGE).float().mean() > seen.logical_not().float().mean())


if __name__ == "__main__":
    unittest.main()
