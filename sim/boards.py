"""The prediction as the boards compute it: dyne's solver for boards (crates/motion-actor), six boards per episode, 10 steps per second.

    cargo build --release --manifest-path sim/boards/Cargo.toml        once; needs Rust
Written by an AI assistant (Claude Code), 2027-01-01."""
import ctypes as C
import os
import sys
from pathlib import Path

import numpy as np
import torch

import person as P

NAME = {"win32": "oersted_boards.dll", "darwin": "liboersted_boards.dylib"}.get(sys.platform, "liboersted_boards.so")
CELLS = 42 * 27


def library():
    target = Path(os.environ.get("CARGO_TARGET_DIR", Path(__file__).parent / "boards" / "target"))
    c = C.CDLL(str(target / "release" / NAME))
    c.boards_new.argtypes, c.boards_new.restype = [C.c_size_t, C.c_int32, C.c_size_t, C.c_uint32, C.c_uint32, C.c_uint32, C.c_bool, C.c_uint32], C.c_void_p
    c.boards_step.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p]
    c.boards_step.restype = None
    c.boards_step_lossy.argtypes = [C.c_void_p] * 5
    c.boards_step_lossy.restype = None
    c.boards_count.argtypes = [C.c_void_p, C.c_void_p]
    c.boards_count.restype = None
    return c


class OnBoards:
    """What walk.run takes as a prediction. The boards step every 0.1 s with the newest picture of the sensors' 0.065 s; between steps the last
    prediction stands. rows: the limit of the search per board and step (0xffffffff: none). whole: one board for the whole room. late: share of
    the neighbours' cells that come too late for their step and are used in the next."""

    def __init__(self, rows=700, whole=False, every=0.1, late=1.0):
        self.whole, self.every, self.late = whole, every, late
        self.rows, self.c, self.h, self.t, self.next = rows, library(), None, 0.0, 0.0

    def maps(self, pictures, dwell):
        if self.h is None:
            self.h = self.c.boards_new(len(pictures[-1]), round(1000 * self.every), round(0.5 / self.every), 10, 3, self.rows, self.whole, round(1000 * self.late))
            self.out = np.zeros((len(pictures[-1]), 4, CELLS), np.uint8)
        if self.t >= self.next - 1e-9:
            cells = np.ascontiguousarray((pictures[-1] * 255).round().numpy().astype(np.uint8))
            self.c.boards_step(self.h, cells.ctypes.data, self.out.ctypes.data)
            self.next += self.every
        self.t += P.DT
        ahead = torch.tensor(self.out, dtype=torch.float32) / 255
        return [ahead[:, h] for h in range(4)]

    def counted(self):
        """Board steps, without the first five, in which there is no earlier picture; those that left a patch over; those with a patch whose shift was too old; such patches."""
        n = np.zeros(4, np.uint64)
        self.c.boards_count(self.h, n.ctypes.data)
        return [int(x) for x in n]
