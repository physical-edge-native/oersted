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
        b, t = boards.OnBoards(0xffffffff), 0.0
        for k in range(70):
            p, x = picture(t, 0.5)
            maps = b.maps([p], None)
            if t > 1.5:
                for h, ahead in enumerate((0.5, 1.0, 1.5, 2.0)):
                    cols = (maps[h].reshape(w.NY, w.NX)[10:14] > 0.3).any(0).nonzero()[:, 0]
                    middle = (cols.min() + cols.max()).item() / 2
                    self.assertLessEqual(abs(middle - (4 + 5 * (t + ahead) + 1.5)), 3.5, (t, ahead))          # the shift is found in whole cells of 0.5 s: 2 or 3 for 2.5
            t += 0.065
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
