"""sim/radio.py: with nothing lost the chain is the one without radio; what is lost is missing where it should be.
Written by an AI assistant (Claude Code), 2027-01-01."""
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import correct  # noqa: E402
import radio  # noqa: E402
import walk  # noqa: E402

torch.set_num_threads(1)
HOW = dict(predict="constant velocity, at most 1.2 m", threshold=0.3, seventh_at=walk.SEVENTH, furniture=True, finder=correct.Finder)


def go(n, seed, share=None, burst=1.0, **kw):
    how = {} if share is None else dict(radio=lambda m, place, s: radio.Radio(m, place, s, share, burst))
    return walk.run("rule, at 0.10 m/s", n, seed, True, **{**HOW, **how, **kw})[0]


class Loss(unittest.TestCase):
    def test_nothing_lost_is_the_chain_without_radio(self):
        a, b = go(12, 9), go(12, 9, 0.0)
        for k in a:
            self.assertTrue(torch.allclose(a[k].float(), b[k].float(), atol=1e-4), k)

    def test_everything_lost_and_erg_does_not_walk(self):
        r = go(3, 9, 1.0)
        self.assertLess(r["walked"].abs().max().item(), 1e-6)

    def test_share_and_length_of_what_is_lost(self):
        for share, burst in ((0.1, 1.2), (0.3, 5.0)):
            link = radio.Link((4000,), share, burst, torch.Generator().manual_seed(1))
            lost = torch.stack([~link.heard() for _ in range(400)])
            self.assertAlmostEqual(lost.float().mean().item(), share, delta=0.01)
            begins = (lost[1:] & ~lost[:-1]).sum().item()
            self.assertAlmostEqual(lost[1:].sum().item() / begins, burst, delta=0.1 * burst)

    def test_erg_keeps_a_command_for_a_moment_and_then_stops(self):
        r = radio.Radio(1, torch.zeros(1, 2), 1, 0.0)
        r.command(torch.tensor([0.1]))
        r.speed.heard = lambda: torch.tensor([False])
        v = [r.command(torch.tensor([0.1])).item() for _ in range(6)]
        self.assertEqual([x > 0 for x in v], [True] * 4 + [False] * 2)          # 0.26 s, then 0.325 s without a word


if __name__ == "__main__":
    unittest.main()
