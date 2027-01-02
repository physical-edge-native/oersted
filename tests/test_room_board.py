"""device/room_board.c: seven boards that exchange bytes, against sim/world.py. Needs a C compiler; skipped without one.
Written by an AI assistant (Claude Code), 2027-01-02."""
import ctypes as C
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "tests")]
import correct  # noqa: E402
import graph  # noqa: E402
import person as P  # noqa: E402
import walk  # noqa: E402
import world as w  # noqa: E402
from test_occupancy import CC  # noqa: E402

torch.set_num_threads(1)
LONGEST, SAYS, PLACE = 65, 36, 16
MAIN = """
#include "room_board.h"
int size(void) { return (int)sizeof(rb_board); }
int sizes(int i) { return i == 0 ? RB_MESSAGE : i == 1 ? RB_SAYS : RB_PLACE; }
unsigned count(const rb_board *b, int i) { return i == 0 ? b->taken : i == 1 ? b->old : i == 2 ? b->bad : b->missed; }
"""


def frame(r, nothing):
    """8 x 8 readings that say: a thing at r (m along the floor) in every column, or nothing but something high at r."""
    mm, status = (C.c_int16 * 64)(), (C.c_uint8 * 64)(*[255] * 64)
    for c in range(8):
        row = 7 if nothing[c] else 4
        mm[row * 8 + c] = round(1000 * r[c] / math.cos(((row + 0.5) / 8 - 0.5) * math.pi / 4))
        status[row * 8 + c] = 5
    return mm, status


@unittest.skipUnless(CC, "no C compiler")
class RoomBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        out, extra = str(Path(cls.tmp.name) / "room.so"), Path(cls.tmp.name) / "extra.c"
        extra.write_text(MAIN)
        flags = ["-shared", "-O2", "-Wall", "-Wextra", "-Werror", "-std=c99", "-I", str(ROOT / "device")] + ([] if sys.platform == "win32" else ["-fPIC", "-lm"])
        subprocess.run([CC, *(str(ROOT / "device" / f) for f in ("occupancy.c", "find_erg.c", "room_board.c")), str(extra), "-o", out, *flags], check=True)
        cls.c = C.CDLL(out)
        cls.c.rb_init.argtypes, cls.c.rb_init.restype = [C.c_void_p, C.c_int] + [C.c_float] * 4, C.c_bool
        cls.c.rb_hear.argtypes, cls.c.rb_hear.restype = [C.c_void_p, C.c_char_p, C.c_int], C.c_bool
        cls.c.rb_place.argtypes = [C.c_uint32, C.c_bool, C.c_void_p, C.c_void_p]
        cls.sensors = walk.SIX + [walk.SEVENTH]

    def board(self, k):
        b = C.create_string_buffer(self.c.size())
        x, y, yaw = self.sensors[k]
        self.assertTrue(self.c.rb_init(b, k, x, y, 0.1, math.radians(yaw)))
        return b

    def sent(self, f, size, *a):
        m = (C.c_uint8 * size)()
        return bytes(m[:f(*a, m)])

    def cells(self, b):
        v = (C.c_double * 225)()
        return list(v[:self.c.rb_cells(b, v)])

    def order(self, k):
        """The cells of area k in the solver's order: patch by patch, nine cells each."""
        return [(py * 3 + i // 3) * w.NX + px * 3 + i % 3 for py in range(9) for px in range(14) if graph.area(px, py) == k for i in range(9)]

    def test_sizes(self):
        self.assertEqual([self.c.sizes(i) for i in range(3)], [LONGEST, SAYS, PLACE])
        self.assertLess(self.c.size(), 6000)                                     # a board has room for it

    def test_seven_boards_have_the_map_of_the_simulation_and_say_the_same_about_erg(self):
        keep, w.SENSORS = w.SENSORS, self.sensors
        self.addCleanup(setattr, w, "SENSORS", keep)
        wd = P.Person(1, 21, around=True, film=True, furniture=True)
        b, readings = [self.board(k) for k in range(7)], wd._ranges
        said = []
        for step in range(110):
            at = (C.c_float * 2)(*wd.erg[0].tolist())
            place = self.sent(self.c.rb_place, PLACE, step, True, at)
            for x in b:
                self.assertTrue(self.c.rb_hear(x, place, len(place)))
            got = readings()
            wd._ranges = lambda: got
            wd.sense(wd.erg)
            W, y = correct.statements(got, wd.erg[:, None].expand(-1, 7, -1))
            messages = []
            for k, x in enumerate(b):
                self.c.rb_frame(x, *frame(got[2][0, k].tolist(), got[3][0, k].tolist()))
                messages += [(o, self.sent(self.c.rb_evidence_for, LONGEST, x, o)) for o in range(6)]
                says = self.sent(self.c.rb_says, SAYS, x)
                v = (C.c_float * 7).from_buffer_copy(says[8:])
                said.append(all(abs(a - e.item()) < 0.02 * abs(e.item()) + 1.0 for a, e in zip(v, (W[0, k, 0, 0], W[0, k, 0, 1], W[0, k, 1, 1], *y[0, k], *wd.erg[0]))))
            random.Random(step).shuffle(messages)
            for o, m in messages:
                if m:
                    self.assertTrue(self.c.rb_hear(b[o], m, len(m)))
            for x in b:
                self.c.rb_tick(x)
            wd.step_time()
        # readings come in whole mm; one that lies just at the limit of what is taken for erg can fall to either side
        self.assertGreater(sum(said) / len(said), 0.97)
        theirs, off, n = (torch.sigmoid(wd.logodds[0] - 1.386) * 255).round(), 0, 0
        for k in range(6):
            mine, want = self.cells(b[k]), theirs[self.order(k)].tolist()
            self.assertEqual(len(mine), len(want))
            off += sum(abs(p - q) > 2 for p, q in zip(mine, want))
            n += len(mine)
            self.assertTrue(all(0 <= v <= 255 and v == int(v) for v in mine))
        self.assertEqual(n, 1134)
        self.assertLess(off, 0.01 * n)                                           # cells whose border a point meets exactly
        self.assertGreater((theirs > 128).sum().item(), 10)
        self.assertEqual(self.cells(b[6]), [])
        self.assertEqual([self.c.count(x, i) for x in b for i in (1, 2, 3)], [0] * 21)

    def test_what_is_late_damaged_or_for_others_is_left_out(self):
        a, b = self.board(1), self.board(4)                                      # opposite each other
        self.c.rb_frame(a, *frame([1.9] * 8, [False] * 8))
        m = self.sent(self.c.rb_evidence_for, LONGEST, a, 4)
        self.assertEqual(len(m), 8 + 36)                                         # 16 patches, 2 bits a cell
        self.assertEqual(self.sent(self.c.rb_evidence_for, LONGEST, a, 1), b"")  # not to itself
        other = self.sent(self.c.rb_evidence_for, LONGEST, a, 3)
        for bad in (b"", m[:-1], m + b"\0", b"X" + m[1:], m[:1] + b"x" + m[2:], m[:2] + b"\x07" + m[3:], m[:2] + b"\x04" + m[3:], other):
            self.assertFalse(self.c.rb_hear(b, bad, len(bad)), bad[:8])
        nan = self.sent(self.c.rb_place, PLACE, 1, True, (C.c_float * 2)(math.nan, 1))
        self.assertFalse(self.c.rb_hear(b, nan, len(nan)))
        self.c.rb_tick(b)
        self.assertEqual(set(self.cells(b)), {51.0})                             # nobody has seen anything: 0.2
        self.assertTrue(self.c.rb_hear(b, m, len(m)))
        self.assertFalse(self.c.rb_hear(b, m, len(m)))                           # twice
        self.assertEqual([self.c.count(b, i) for i in range(4)], [1, 1, 9, 0])
        self.c.rb_tick(b)
        self.assertGreater(max(self.cells(b)), 120)

    def test_another_area_of_the_same_size_and_a_message_overtaken_by_a_later_one(self):
        a, b = self.board(6), self.board(5)
        early, late = [], []
        for out in (early, late):
            self.c.rb_frame(a, *frame([3.4] * 8, [False] * 8))
            out += [self.sent(self.c.rb_evidence_for, LONGEST, a, o) for o in (3, 5)]
        self.assertEqual(len(early[0]), len(early[1]))                           # 20 patches each
        self.assertFalse(self.c.rb_hear(b, early[0], len(early[0])))
        self.assertTrue(self.c.rb_hear(b, late[1], len(late[1])))
        self.assertFalse(self.c.rb_hear(b, early[1], len(early[1])))

    def test_a_board_that_starts_again_is_heard_again(self):
        a, b = self.board(1), self.board(4)
        for _ in range(200):
            self.c.rb_frame(a, *frame([1.9] * 8, [False] * 8))
        m = self.sent(self.c.rb_evidence_for, LONGEST, a, 4)
        self.assertTrue(self.c.rb_hear(b, m, len(m)))
        again = self.board(1)
        self.c.rb_frame(again, *frame([1.9] * 8, [False] * 8))
        m = self.sent(self.c.rb_evidence_for, LONGEST, again, 4)
        self.assertTrue(self.c.rb_hear(b, m, len(m)))

    def test_without_erg_nothing_is_said_about_it_and_its_place_is_a_thing(self):
        b = self.board(1)
        at = (C.c_float * 2)(2.0, 1.2)
        seen = []
        for erg in (False, True):
            p = self.sent(self.c.rb_place, PLACE, 5 + erg, erg, at)
            self.assertTrue(self.c.rb_hear(b, p, len(p)))
            mm, status = frame([0.70] * 8, [False] * 8)                          # erg's edge, seen from y = 0.35
            for z in range(64):
                if z % 8 not in (3, 4):
                    status[z] = 255
            self.c.rb_frame(b, mm, status)
            self.c.rb_tick(b)
            self.assertEqual(len(self.sent(self.c.rb_says, SAYS, b)), SAYS if erg else 0)
            seen.append(max(self.cells(b)))
        self.assertGreater(seen[0], 120)
        for _ in range(3):
            self.c.rb_tick(b)
        self.assertLess(max(self.cells(b)), 60)

    def test_nobody_is_told_that_erg_is_a_thing(self):
        b, at = self.board(1), (C.c_float * 2)(2.0, 1.75)                        # in the area of board 4
        mm, status = frame([1.20] * 8, [False] * 8)
        for z in range(64):
            if z % 8 not in (3, 4):
                status[z] = 255
        for erg in (False, True):
            p = self.sent(self.c.rb_place, PLACE, 5 + erg, erg, at)
            self.assertTrue(self.c.rb_hear(b, p, len(p)))
            self.c.rb_frame(b, mm, status)
            m = self.sent(self.c.rb_evidence_for, LONGEST, b, 4)
            self.assertEqual(any(v & 0xAA for v in m[8:]), not erg)


if __name__ == "__main__":
    unittest.main()
