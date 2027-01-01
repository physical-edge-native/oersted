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
        self.assertLess(sorted(off)[int(0.9 * len(off))], 3.5)      # the shift is found in whole cells of 0.5 s, 2 or 3 for 2.5
        self.assertEqual(gone, 0)                                  # one board moves it, also over a border
        self.assertGreater(x, 24)                                  # from the first area into the second
        self.assertEqual(b.counted()[1:], [0, 0, 0])

    def test_six_boards_are_one_when_cells_come_in_time(self):
        g = torch.Generator().manual_seed(3)
        seen = [torch.nn.functional.avg_pool2d((torch.rand(1, 1, w.NY, w.NX, generator=g) > 0.8).float(), 3, 1, 1).reshape(1, -1) for _ in range(40)]
        one, six, late = (boards.OnBoards(0xffffffff, **kw) for kw in (dict(whole=True), dict(late=0.0), dict(late=1.0)))
        same = []
        for p in seen:
            a, b, c = (torch.stack(x.maps([p], None)) for x in (one, six, late))
            self.assertTrue(torch.equal(a, b))
            same.append(torch.equal(a, c))
        self.assertFalse(all(same))

    def test_nothing_lost_and_all_on_is_the_same_and_a_board_that_is_off_says_nothing(self):
        import radio
        g = torch.Generator().manual_seed(3)
        plain, whole = boards.OnBoards(700), radio.Whole(1, torch.zeros(1, 2), 1)
        off = radio.Whole(1, torch.zeros(1, 2), 1, board=3)
        whole.off, off.off = torch.tensor([False]), torch.tensor([True])
        for k in range(40):
            p = torch.nn.functional.avg_pool2d((torch.rand(1, 1, w.NY, w.NX, generator=g) > 0.8).float(), 3, 1, 1).reshape(1, -1)
            a = plain.maps([p], None)
            now, later, unknown = whole.predict(p, 12)
            self.assertTrue(all(torch.equal(x, y) for x, y in zip(a, later)))
            self.assertFalse(unknown.any().item())
            now, later, unknown = off.predict(p, 12)
        self.assertTrue(torch.equal(unknown[0], radio.OWN[3]))
        self.assertEqual(now[0][radio.OWN[3]].max().item(), 0.0)

    def test_everything_lost_and_erg_does_not_walk(self):
        import correct
        import radio
        import walk
        how = lambda share: dict(threshold=0.3, seventh_at=walk.SEVENTH, empty=True, finder=correct.Finder, radio=lambda n, place, seed: radio.Whole(n, place, seed, share=share))
        self.assertLess(walk.run("rule, at 0.10 m/s", 2, 9, True, **how(1.0))[0]["walked"].abs().max().item(), 1e-6)
        self.assertGreater(walk.run("rule, at 0.10 m/s", 2, 9, True, **how(0.0))[0]["walked"].min().item(), 1.0)

    def test_a_small_limit_leaves_patches_over(self):
        g, b = torch.Generator().manual_seed(1), boards.OnBoards(50)
        for _ in range(30):
            b.maps([torch.rand(1, w.NX * w.NY, generator=g)], None)
        n = b.counted()
        self.assertEqual(n[0], 6 * 14)
        self.assertGreater(n[1], 60)
        self.assertGreater(n[3], 0)


if __name__ == "__main__":
    unittest.main()
