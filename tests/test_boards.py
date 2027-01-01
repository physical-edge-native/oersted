"""sim/boards.py: dyne's solver for boards in the closed loop. Needs the library of sim/boards (cargo build --release); skipped without it.
Written by an AI assistant (Claude Code), 2027-01-01."""
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import boards  # noqa: E402
import world as w  # noqa: E402

try:
    boards.library()
    HERE = True
except OSError:
    HERE = False


def picture(t, speed):
    """A thing of 4 x 4 cells at t s, walking along x; its column is rounded to a cell."""
    p = torch.zeros(1, w.NY, w.NX)
    x = 4 + int(round(10 * speed * t))
    p[0, 10:14, x:x + 4] = 0.9
    return p.reshape(1, -1), x


@unittest.skipUnless(HERE, "sim/boards is not built")
class Boards(unittest.TestCase):
    def test_a_thing_that_walks_is_where_it_will_be_also_over_the_border_of_two_areas(self):
        b, t, off, gone = boards.OnBoards(0xffffffff), 0.0, [], 0
        for k in range(70):
            p, x = picture(t, 0.5)
            maps = b.maps([p], None)
            for h, ahead in enumerate((0.5, 1.0, 1.5, 2.0)) if t > 1.5 else ():
                cols = (maps[h].reshape(w.NY, w.NX)[10:14] > 0.3).any(0).nonzero()[:, 0]
                if len(cols):
                    off.append(abs((cols.min() + cols.max()).item() / 2 - (4 + 5 * (t + ahead) + 1.5)))
                gone += not len(cols)
            t += 0.065
        # the shift is found in whole cells of 0.5 s, 2 or 3 for 2.5. Where a thing will cross a border, the two boards may use different ones for
        # a step or two, and then neither expects it: known, see experiment 4, G9
        self.assertLess(sorted(off)[int(0.9 * len(off))], 3.5)
        self.assertLess(gone, 0.1 * (gone + len(off)))
        self.assertGreater(x, 24)                                  # from the first area into the second
        self.assertEqual(b.counted()[1:], [0, 0, 0])

    def test_a_small_limit_leaves_patches_over(self):
        g, b = torch.Generator().manual_seed(1), boards.OnBoards(50)
        for _ in range(30):
            b.maps([torch.rand(1, w.NX * w.NY, generator=g)], None)
        n = b.counted()
        self.assertEqual(n[0], 6 * 19)
        self.assertGreater(n[1], 60)
        self.assertGreater(n[3], 0)


if __name__ == "__main__":
    unittest.main()
