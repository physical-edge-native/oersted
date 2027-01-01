"""device/find_erg.c against sim/correct.py. Needs a C compiler; skipped without one. Written by an AI assistant (Claude Code), 2027-01-01."""
import ctypes as C
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "tests")]
import correct  # noqa: E402
import person as P  # noqa: E402
import walk  # noqa: E402
import world as w  # noqa: E402
from test_occupancy import CC, F8, U8, Sensor  # noqa: E402

torch.set_num_threads(1)
F2 = C.c_float * 2


class Share(C.Structure):
    _fields_ = [("x", C.c_float), ("y", C.c_float), ("count", C.c_float)]


class Erg(C.Structure):
    _fields_ = [("at", F2), ("speed", F2)]


@unittest.skipUnless(CC, "no C compiler")
class FindErg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        out = str(Path(cls.tmp.name) / "find.so")
        flags = ["-shared", "-O2", "-Wall", "-Wextra", "-Werror", "-std=c99"] + ([] if sys.platform == "win32" else ["-fPIC", "-lm"])
        subprocess.run([CC, str(ROOT / "device/occupancy.c"), str(ROOT / "device/find_erg.c"), "-o", out, *flags], check=True)
        cls.c = C.CDLL(out)
        cls.c.occ_init.argtypes = [C.POINTER(Sensor)] + [C.c_float] * 4
        cls.c.find_look.restype = Share
        cls.c.find_step.argtypes = [C.POINTER(Erg), C.c_void_p, C.c_int, C.c_float]
        cls.keep = w.SENSORS
        w.SENSORS = walk.SIX + [(0.35, 0.7, 0)]
        cls.sensors = []
        for x, y, yaw in w.SENSORS:
            s = Sensor()
            cls.c.occ_init(C.byref(s), x, y, 0.1, math.radians(yaw))
            cls.sensors.append(s)

    @classmethod
    def tearDownClass(cls):
        w.SENSORS = cls.keep

    def test_follows_erg_as_in_the_simulation_also_with_a_board_lost(self):
        n, boards = 4, len(self.sensors)
        for lost in (None, 1):
            wd = P.Person(n, 21, around=True, film=True, furniture=True)
            mine = [Erg(F2(*(wd.erg[e] + 0.02).tolist()), F2(0, 0)) for e in range(n)]
            x, far = torch.full((n,), 3.6), []
            for _ in range(int(P.LENGTH / P.DT)):
                frame = wd.sense(wd.erg)
                at = torch.tensor([list(m.at) for m in mine])
                sums, counts = correct.shares(frame, at[:, None].expand(-1, boards, -1))
                for e in range(n):
                    shares = []
                    for k, s in enumerate(self.sensors):
                        q = self.c.find_look(C.byref(s), F8(*frame[2][e, k].tolist()), U8(*[int(v) for v in frame[3][e, k]]), mine[e].at)
                        self.assertAlmostEqual(q.count, counts[e, k].item())
                        self.assertAlmostEqual(q.x, sums[e, k, 0].item(), delta=1e-4)
                        self.assertAlmostEqual(q.y, sums[e, k, 1].item(), delta=1e-4)
                        if k != lost:
                            shares.append(q)
                    self.c.find_step(C.byref(mine[e]), (Share * len(shares))(*shares), len(shares), P.DT)
                if wd.t >= P.WARM:
                    far.append((at - wd.erg).norm(dim=-1))
                    x = x - P.SPEED * P.DT
                wd.erg = torch.stack([x, wd.y], -1)
                wd.t += P.DT
            self.assertGreater((torch.stack(far) < 0.05).float().mean().item(), 0.9, lost)

    def test_one_step_by_hand(self):
        e = Erg(F2(1, 2), F2(0.1, 0))
        self.c.find_step(C.byref(e), (Share * 2)(Share(0.04, -0.02, 1), Share(0.04, 0, 3)), 2, 0.065)     # fix 0.03, -0.0075
        self.assertAlmostEqual(e.speed[0], 0.109 * 0.98, places=6)
        self.assertAlmostEqual(e.speed[1], -0.00225 * 0.98, places=6)
        self.assertAlmostEqual(e.at[0], 1 + 0.012 + 0.109 * 0.98 * 0.065, places=6)
        self.assertAlmostEqual(e.at[1], 2 - 0.003 - 0.00225 * 0.98 * 0.065, places=6)

    def test_no_faster_than_erg_can_walk(self):
        e = Erg(F2(1, 2), F2(0, 0))
        for _ in range(50):
            self.c.find_step(C.byref(e), (Share * 1)(Share(0.2, -0.2, 2)), 1, 0.065)
            self.assertLessEqual(max(abs(e.speed[0]), abs(e.speed[1])), 0.16)
        self.assertAlmostEqual(e.speed[0], 0.16 * 0.98, places=6)

    def test_nobody_heard_or_one_zone_only(self):
        for shares, n in ((None, 0), ((Share * 1)(Share(0.05, 0.05, 1)), 1)):
            e = Erg(F2(1, 2), F2(0.15, 0))
            for _ in range(200):
                self.c.find_step(C.byref(e), shares, n, 0.065)
            self.assertLess(e.speed[0], 0.003)
            self.assertLess(e.at[0], 1.5)                             # does not run away
            self.assertEqual(e.at[1], 2)


if __name__ == "__main__":
    unittest.main()
