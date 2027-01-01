"""device/occupancy.c against sim/world.py. Needs a C compiler (cc, gcc or clang); skipped without one. Written by an AI assistant (Claude
Code), 2027-01-01."""
import ctypes as C
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
import person as P  # noqa: E402
import world as w  # noqa: E402

torch.set_num_threads(1)
CC = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
F8, U8 = C.c_float * 8, C.c_uint8 * 8


class Sensor(C.Structure):
    _fields_ = [("x", C.c_float), ("y", C.c_float), ("height", C.c_float), ("dir", C.c_float * 48), ("mid", C.c_float * 16), ("up", F8), ("flat", F8)]


@unittest.skipUnless(CC, "no C compiler")
class Occupancy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        out = str(Path(cls.tmp.name) / "occupancy.so")
        flags = ["-shared", "-O2", "-Wall", "-Wextra", "-Werror", "-std=c99"] + ([] if sys.platform == "win32" else ["-fPIC", "-lm"])
        subprocess.run([CC, str(ROOT / "device" / "occupancy.c"), "-o", out, *flags], check=True)
        cls.c = C.CDLL(out)
        cls.c.occ_init.argtypes = [C.POINTER(Sensor)] + [C.c_float] * 4
        cls.c.occ_probability.argtypes, cls.c.occ_probability.restype = [C.c_float], C.c_float
        cls.c.occ_columns.argtypes = [C.POINTER(Sensor), C.c_void_p, C.c_void_p, C.c_float, C.c_float, C.c_void_p, C.c_void_p]

    def sensor(self, x, y, yaw, height=0.1):
        s = Sensor()
        self.c.occ_init(C.byref(s), x, y, height, math.radians(yaw))
        return s

    def test_the_same_map_as_the_simulation(self):
        sensors = [self.sensor(*s) for s in w.SENSORS]
        n, size = 6, w.NX * w.NY
        wd = P.Person(n, 17, around=True)
        which = (C.c_uint16 * size)(*range(size))
        maps = [(C.c_float * size)() for _ in range(n)]
        readings = wd._ranges
        for _ in range(120):
            got = readings()
            wd._ranges = lambda: got
            wd.sense(wd.erg)
            _, _, r, nothing = got
            for e in range(n):
                cells, erg = (C.c_uint8 * size)(), (C.c_float * 2)(*wd.erg[e].tolist())
                for k, s in enumerate(sensors):
                    self.c.occ_evidence(C.byref(s), F8(*r[e, k].tolist()), U8(*[int(v) for v in nothing[e, k]]), erg, cells)
                self.c.occ_update(maps[e], which, size, cells, erg)
            wd.step_time()
        mine = torch.tensor([list(m) for m in maps])
        far = (mine - wd.logodds).abs() > 1e-3
        # a point exactly on the border of two cells can fall to either side in the two ways of rounding
        self.assertLess(far.float().mean().item(), 0.002)
        p = torch.tensor([[self.c.occ_probability(v) for v in m[:50]] for m in maps])
        self.assertLess((p - torch.sigmoid(mine[:, :50] - 1.386)).abs().max().item(), 1e-5)

    def test_ergs_own_edge_is_left_out_and_a_thing_beyond_it_is_not(self):
        s, erg = self.sensor(0.5, 1.0, 0), (C.c_float * 2)(2.0, 1.0)
        half = math.sin(math.pi / 32)
        for z in (3, 4):                                          # the two middle zones, straight at erg
            a = ((z + 0.5) / 8 - 0.5) * math.pi / 4
            for gap in (0.0, 0.05, 0.10, 0.20, 0.30, 0.40):       # the reading ends this far in front of erg's edge
                r = 1.5 - 0.18 - gap
                away = math.hypot(0.5 + r * math.cos(a) - 2.0, r * math.sin(a))
                cells = (C.c_uint8 * (w.NX * w.NY))()
                self.c.occ_evidence(C.byref(s), F8(*[r] * 8), U8(*[int(k != z) for k in range(8)]), erg, cells)
                self.assertEqual(any(c & 2 for c in cells), away >= 0.23 + r * half, (z, gap))

    def test_evidence_sent_and_joined(self):
        size = w.NX * w.NY
        g = torch.Generator().manual_seed(5)
        a, b = (torch.randint(0, 4, (size,), generator=g).tolist() for _ in range(2))
        message = (C.c_uint8 * 285)(*[255] * 285)                 # 1134 cells, four to a byte: 284, and one that must stay
        self.c.occ_pack((C.c_uint8 * size)(*a), message)
        self.assertEqual((message[0], message[283], message[284]), (a[0] + 4 * a[1] + 16 * a[2] + 64 * a[3], a[1132] + 4 * a[1133], 255))
        cells = (C.c_uint8 * size)(*b)
        self.c.occ_add(message, cells)
        self.assertEqual(list(cells), [x | y for x, y in zip(a, b)])

    def columns(self, s, at):
        """at(row, column) -> distance along the ray in mm, or None for no valid reading."""
        mm, st = (C.c_int16 * 64)(), (C.c_uint8 * 64)()
        for row in range(8):
            for c in range(8):
                v = at(row, c)
                mm[row * 8 + c], st[row * 8 + c] = (int(v), 5) if v is not None else (0, 255)
        r, no = F8(), U8()
        self.c.occ_columns(C.byref(s), mm, st, 0.04, 0.40, r, no)
        return list(r), list(no)

    def test_the_floor_is_not_a_thing_and_a_box_is(self):
        s = self.sensor(0, 0, 0)
        elevation = [((k + 0.5) / 8 - 0.5) * math.pi / 4 for k in range(8)]
        floor = lambda row: 100 / math.sin(-elevation[row]) if elevation[row] < 0 and 0.1 / math.sin(-elevation[row]) < 3.5 else None
        r, no = self.columns(s, lambda row, c: floor(row))
        self.assertEqual(no, [1] * 8)

        # a table's edge 2 m away and 0.6 to 0.9 m high: erg walks under it
        over = lambda row, c: 2000 / math.cos(elevation[row]) if 0.6 < 0.1 + 2 * math.tan(elevation[row]) < 0.9 else floor(row)
        self.assertTrue(any(over(row, 0) and not floor(row) for row in range(8)))
        r, no = self.columns(s, over)
        self.assertEqual(no, [1] * 8)

        def box(row, c):                                          # its face 1 m away, 0.3 m high, in columns 2 to 4
            d = 1000 / math.cos(elevation[row])
            f = floor(row)
            if c in (2, 3, 4) and 0 <= 0.1 + math.tan(elevation[row]) <= 0.3 and (f is None or d < f):
                return d
            return f
        r, no = self.columns(s, box)
        self.assertEqual(no, [1, 1, 0, 0, 0, 1, 1, 1])
        for c in (2, 3, 4):
            self.assertAlmostEqual(r[c], 1.0, delta=0.01)

    def test_where_nothing_comes_back_no_cell_is_free(self):
        s = self.sensor(0.5, 1.0, 0)
        r, no = self.columns(s, lambda row, c: None if c < 4 else 3000)
        self.assertEqual(no[:4], [1] * 4)
        cells = (C.c_uint8 * (w.NX * w.NY))()
        self.c.occ_evidence(C.byref(s), F8(*r), U8(*no), None, cells)
        below = [v for i, v in enumerate(cells) if i // w.NX < 9]          # the first columns look to smaller y
        above = [v for i, v in enumerate(cells) if i // w.NX > 11]
        self.assertEqual(max(below), 0)
        self.assertGreater(sum(v & 1 for v in above), 20)


if __name__ == "__main__":
    unittest.main()
