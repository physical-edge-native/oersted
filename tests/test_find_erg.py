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


class Says(C.Structure):
    _fields_ = [(k, C.c_float) for k in ("xx", "xy", "yy", "x", "y")]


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
        cls.c.find_look.restype = Says
        cls.c.find_from.argtypes, cls.c.find_from.restype = [Says, F2, F2], Says
        cls.c.find_step.argtypes = [C.POINTER(Erg), C.c_void_p, C.c_int, F2, C.c_float]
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
        """A disc of 9 cm radius stands for erg, near the size of its real shape: the C code has to agree with the simulation, not to find it well."""
        n, boards = 4, len(self.sensors)
        for lost in (None, 1):
            wd = P.Person(n, 21, around=True, film=True, furniture=True)
            self.addCleanup(setattr, w, "ERG_R", w.ERG_R)
            w.ERG_R = 0.09
            start = wd.erg + 0.02
            mine = [Erg(F2(*start[e].tolist()), F2(0, 0)) for e in range(n)]
            theirs = correct.Told(wd.erg, 1)
            theirs.at = start.clone()
            heard = torch.ones(n, boards)
            if lost is not None:
                heard[:, lost] = 0
            x = torch.full((n,), 3.6)
            for _ in range(int(P.LENGTH / P.DT)):
                frame = wd.sense(wd.erg)
                v = 0.10 if wd.t >= P.WARM else 0.0
                for e in range(n):
                    says = [self.c.find_look(C.byref(s), F8(*frame[2][e, k].tolist()), U8(*[int(q) for q in frame[3][e, k]]), mine[e].at)
                            for k, s in enumerate(self.sensors) if k != lost]
                    self.c.find_step(C.byref(mine[e]), (Says * len(says))(*says), len(says), F2(-v, -0.01), P.DT)
                theirs.update(frame, heard=heard)
                theirs.walk_on(torch.full((n,), v), torch.full((n,), 0.01))
                at = torch.tensor([list(m.at) for m in mine])
                self.assertLess((at - theirs.at).abs().max().item(), 1e-4, (wd.t, lost))
                x = x - v * P.DT
                wd.erg = torch.stack([x, wd.y], -1)
                wd.t += P.DT
            w.ERG_R = 0.18

    def test_measured_from_an_old_place(self):
        s = self.sensors[1]
        r, no, old, new = F8(*[0.9] * 8), U8(*[0] * 8), F2(2.0, 1.30), F2(2.04, 1.33)
        a, b = self.c.find_look(C.byref(s), r, no, new), self.c.find_from(self.c.find_look(C.byref(s), r, no, old), old, new)
        self.assertGreater(a.xx, 0)
        for k in ("xx", "xy", "yy", "x", "y"):
            self.assertAlmostEqual(getattr(a, k), getattr(b, k), delta=2e-3 * max(1, abs(getattr(a, k))), msg=k)

    def test_nobody_heard_and_erg_walks_on_as_told(self):
        e = Erg(F2(1, 2), F2(0, 0))
        for _ in range(100):
            self.c.find_step(C.byref(e), None, 0, F2(-0.1, 0.02), 0.065)
        self.assertAlmostEqual(e.at[0], 0.35, places=4)
        self.assertAlmostEqual(e.at[1], 2.13, places=4)

    def test_no_faster_beside_what_was_told_than_erg_can_walk(self):
        e = Erg(F2(1, 2), F2(0, 0))
        for _ in range(20):                                       # far more than any reading can say, to reach the limit
            self.c.find_step(C.byref(e), (Says * 1)(Says(4000, 0, 4000, 80000, -80000)), 1, F2(0, 0), 0.065)
        self.assertLessEqual(max(abs(e.speed[0]), abs(e.speed[1])), 0.16)
        self.assertGreater(e.speed[0], 0.05)

    def test_one_step_by_hand(self):
        e = Erg(F2(1, 2), F2(0.1, 0))
        self.c.find_step(C.byref(e), (Says * 2)(Says(200, 0, 50, 10, -2), Says(500, 0, 150, 10, -3)), 2, F2(0, 0), 0.065)     # fix 0.02, -0.01
        self.assertAlmostEqual(e.speed[0], (0.1 + 0.0005 / 0.065 * 0.02) * 0.98, places=6)
        self.assertAlmostEqual(e.at[0], 1 + 0.03 * 0.02 + e.speed[0] * 0.065, places=6)
        self.assertAlmostEqual(e.at[1], 2 - 0.03 * 0.01 + e.speed[1] * 0.065, places=6)


if __name__ == "__main__":
    unittest.main()
