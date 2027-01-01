"""correct.Old: shifts as old as on a board. Written by an AI assistant (Claude Code), 2027-01-01."""
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import correct  # noqa: E402
import warn as W  # noqa: E402
import world as w  # noqa: E402


def pictures(at):
    """A thing of 3 x 3 cells whose corner is at column at(k) in picture k."""
    out = []
    for k in range(30):
        p = torch.zeros(1, w.NY, w.NX)
        p[0, 10:13, at(k):at(k) + 3] = 0.8
        out.append(p.reshape(1, -1))
    return out


class Shifts(unittest.TestCase):
    def test_without_age_it_is_constant_velocity(self):
        seen, old = pictures(lambda k: 5 + k // 4), correct.Old(0, 1)
        for k in range(16, 30):
            now = seen[k - 15:k + 1]
            for a, b in zip(old.maps(now, None), W.constant_velocity(now[-1], now[-1 - W.BACK[0]], most=12)):
                self.assertLess((a - b).abs().max().item(), 0.003)       # a byte

    def test_a_start_is_noticed_later_by_the_age_of_the_shifts(self):
        seen = pictures(lambda k: 5 + max(0, k - 18) // 2)               # starts at 20, one cell in two pictures

        def first(old):
            for k in range(16, 30):
                right = old.maps(seen[k - 15:k + 1], None)[3].reshape(w.NY, w.NX)[11].nonzero().max().item()
                if right > 7 + max(0, k - 18) // 2:
                    return k
        new, late = first(correct.Old(0, 1)), first(correct.Old(2, 4))
        self.assertTrue(2 <= late - new <= 5, (new, late))


if __name__ == "__main__":
    unittest.main()
