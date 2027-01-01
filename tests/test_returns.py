"""world.Eyes: what comes back to the sensors. Written by an AI assistant (Claude Code), 2027-01-01."""
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import person as P  # noqa: E402
import world as w  # noqa: E402


class Returns(unittest.TestCase):
    def see(self, r, person, **kw):
        g = torch.Generator().manual_seed(1)
        x = torch.full((1, 1, 20000), r)
        return w.Eyes(1.0, 3.5, **kw).see(x, x < 0, torch.full_like(x, person, dtype=torch.bool), g)

    def test_nine_in_ten_at_the_stated_distance(self):
        for r, person in ((1.0, True), (3.5, False)):
            self.assertAlmostEqual(self.see(r, person)[1].float().mean().item(), 0.1, delta=0.01)
        self.assertLess(self.see(1.0, False)[1].float().mean().item(), 0.001)
        self.assertGreater(self.see(1.6, True)[1].float().mean().item(), 0.95)

    def test_errors_are_of_the_stated_size(self):
        r, gone = self.see(2.0, False, error=0.05, noise=0.0)
        self.assertLess((r[~gone] / 2 - 1).abs().max().item(), 0.0501)
        self.assertGreater((r[~gone] / 2 - 1).abs().max().item(), 0.049)

    def test_nothing_back_says_free_only_if_trusting(self):
        for trusting in (True, False):
            wd = P.Person(40, 3, film=True)
            wd.eyes = w.Eyes(0.01, 0.01, trusting=trusting)           # nothing ever comes back
            for _ in range(5):
                wd.sense()
            seen = wd.logodds != 0
            self.assertEqual(seen.any().item(), trusting)
            self.assertFalse((wd.logodds > 0).any().item())

    def test_the_legs_are_the_dark_ones(self):
        wd = P.Person(60, 4, film=True, furniture=True)
        wd.t = 6.0
        wd.eyes = w.Eyes(0.01, 100.0, error=0.0, noise=0.0)            # only the legs vanish
        pos, th, r, nothing = wd._ranges()
        hit = pos[:, None] + r[..., None] * torch.stack([th.cos(), th.sin()], -1)
        legs = wd.round_things(wd.t)[0][:, :2]
        near = (hit[:, :, :, None] - legs[:, None, None]).norm(dim=-1).amin(-1) < 0.06
        other = (hit[:, :, :, None] - torch.cat([wd.box_at(wd.t)[:, None], wd.round_things(wd.t)[0][:, 2:]], 1)[:, None, None]).norm(dim=-1).amin(-1) < 0.3
        self.assertFalse((near & ~nothing & ~other).any().item())
        self.assertTrue((~nothing).any().item())


if __name__ == "__main__":
    unittest.main()
