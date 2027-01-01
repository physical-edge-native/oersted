"""Tests of the simulated chain (sim/). Written by an AI assistant (Claude Code), 2027-01-01."""
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch

SIM = Path(__file__).resolve().parent.parent / "sim"
sys.path.insert(0, str(SIM))
import chain  # noqa: E402
import places  # noqa: E402
import world as w  # noqa: E402

torch.set_num_threads(1)   # many small tensors: more threads only wait for each other


class Tokens(unittest.TestCase):
    def test_clearance_equals_a_plain_loop_over_all_cells(self):
        g = torch.Generator().manual_seed(3)
        for share in (0.0, 0.002, 0.05):
            o = (torch.rand(3, w.NX * w.NY, generator=g) < share).float()
            got = chain.clearance(o)
            for n in range(3):
                for k, (x, y) in enumerate(w.PATCHES.tolist()):
                    d = [math.hypot(x - a, y - b) for (a, b), full in zip(w.CELLS.tolist(), o[n].tolist()) if full]
                    want = min(max(min(d, default=9.0) - w.CELL / 2, 0.0), chain.CAP) / chain.CAP
                    self.assertAlmostEqual(got[n, k].item(), want, places=5)

    def test_cells_and_patches_are_the_same_cells(self):
        c = torch.arange(w.NX * w.NY).float()[None]
        p = w.to_patches(c)
        self.assertTrue(torch.equal(w.to_cells(p), c))
        centre = w.CELLS[p[0, :, 4].long()]
        self.assertLess((centre - w.PATCHES).abs().max().item(), 1e-5)


class World(unittest.TestCase):
    def test_same_seed_same_episode(self):
        def run(seed):
            wd = w.World(8, seed)
            for _ in range(20):
                wd.sense()
                wd.move(torch.tensor([[0.1, 0.0, 0.1]]).expand(8, 3))
            return wd.logodds, wd.erg, wd.discs(wd.t)

        for a, b in zip(run(5), run(5)):
            self.assertTrue(torch.equal(a, b))
        self.assertFalse(torch.equal(run(5)[2], run(6)[2]))

    def test_the_twin_finds_the_box_and_not_the_free_floor(self):
        wd = w.World(50, 11)
        for _ in range(30):
            wd.sense()
            wd.t += w.DT
        now, seen = wd.twin()
        true = wd.occupied(wd.t)
        found = (now > 0.5).float()
        free = seen * (1 - true)
        self.assertGreater((found * true * seen).sum() / (true * seen).sum(), 0.3)   # only its sides can be seen
        self.assertLess((found * free).sum() / free.sum(), 0.06)

    def test_erg_leaves_nothing_beside_itself(self):
        wd = w.World(60, 13)
        wd.a = wd.b = wd.a + 50                                 # an empty room
        wd.box = wd.box + 50
        wd.len = torch.ones_like(wd.len)
        for _ in range(60):
            wd.sense()
            wd.move(torch.tensor([[0.15, 0.0, 0.0]]).expand(60, 3))
        self.assertEqual((wd.twin()[0] > 0.5).sum().item(), 0)

    def test_cells_under_erg_hold_no_evidence(self):
        wd = w.World(20, 12)
        for _ in range(10):
            wd.sense()
        under = (w.CELLS - wd.erg[:, None]).norm(dim=-1) < w.ERG_R
        self.assertEqual(wd.logodds[under].abs().max().item(), 0.0)


class Model(unittest.TestCase):
    """SnModel against a plain loop over dyne's formulas (crates/dyne-split/src/sn/model.rs), on random weights in the
    files' form."""

    def test_forward(self):
        r = random.Random(1)
        ci, co, h, dim, n = 3, 2, 4, 2, 6
        num = lambda k: [r.uniform(-1, 1) for _ in range(k)]
        text = lambda v: [repr(x) for x in v]
        dense = lambda a, b, act: {"n_in": a, "n_out": b, "act": act, "w": text(num(a * b)), "bias": text(num(b))}
        phi, psi = [dense(2 * ci + 3, h, 1)], [dense(h + ci + co + 2, h, 1), dense(h, co, 0)]
        proj, glob = text(num(dim * ci)), {k: text(num(m)) for k, m in (("own", h * dim), ("mean", h * dim), ("bias", h), ("out", h))}
        pos = [[0.3 * (k % 3), 0.3 * (k // 3), 0.1] for k in range(n)]
        near = [[j for j in range(n) if j != i and abs(pos[i][0] - pos[j][0]) < 0.4] for i in range(n)]
        edge = [1, 0, 1, 1, 0, 1]
        part = [0, 0, 1, 0, 1, 1]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "parts").mkdir()
            put = lambda name, v: (d / name).write_text(json.dumps(v))
            put("plan.json", {"parts": [{"id": 0, "units": [[0, 1], [3, 3]]}, {"id": 1, "units": [[2, 2], [4, 5]]}]})
            put("layout.json", {"rounds": 1, "inputs_without_place": 0, "weights_shared_because": "trained", "positions": [text(p) for p in pos], "boundary": edge})
            put("global.json", {"summary_dimension": dim, "hidden": h, **glob})
            put("neighbors.json", {"places": near})
            for k in range(2):
                put(f"parts/part-{k:04d}.weights.json", {"values_out": co, "summary": proj, "local": {"weights": {"rel_scale": "0.3", "phi": phi, "psi": psi}}})
            m = chain.SnModel(d)
        x = [num(ci) for _ in range(n)]

        def layer(ly, v):
            z = [sum(float(ly["w"][o * ly["n_in"] + i]) * v[i] for i in range(ly["n_in"])) + float(ly["bias"][o]) for o in range(ly["n_out"])]
            return [math.tanh(a) for a in z] if ly["act"] else z

        f = lambda name, k: float(glob[name][k])
        sums = []
        for p in range(2):
            own = [i for i in range(n) if part[i] == p]
            sums.append([sum(float(proj[k * ci + c]) * x[i][c] for i in own for c in range(ci)) / len(own) for k in range(dim)])
        mean = [(sums[0][k] + sums[1][k]) / 2 for k in range(dim)]
        g = [sum(f("out", a) * math.tanh(sum(f("own", a * dim + k) * s[k] + f("mean", a * dim + k) * mean[k] for k in range(dim)) + f("bias", a)) for a in range(h)) for s in sums]
        got = m.forward(torch.tensor([x]))[0]
        for i in range(n):
            total = [0.0] * h
            for j in near[i]:
                total = [a + b for a, b in zip(total, layer(phi[0], x[i] + x[j] + [(pos[j][c] - pos[i][c]) / 0.3 for c in range(3)]))]
            want = layer(psi[1], layer(psi[0], x[i] + total + [float(edge[i])] + [0.0] * co + [g[part[i]]]))
            for o in range(co):
                self.assertAlmostEqual(got[i, o].item(), want[o], places=4)


class Commands(unittest.TestCase):
    def run_it(self, *args):
        r = subprocess.run([sys.executable, str(SIM / "run.py"), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_closed_loop_repeats_and_tokens_matter(self):
        first = self.run_it("none", "--n", "40", "--seed", "3")
        self.assertEqual(first, self.run_it("none", "--n", "40", "--seed", "3"))
        share = lambda text: float(text.split("collision")[1].split("%")[0])
        self.assertLess(share(self.run_it("true", "--n", "40", "--seed", "3")), share(first) - 20)

    def test_perfect_sensors_give_what_the_true_state_gives(self):
        figures = lambda text: text.split("collision")[1]
        perfect = self.run_it("twin-last-plain", "--perfect", "--n", "15", "--seed", "3")
        self.assertEqual(figures(perfect), figures(self.run_it("true-last", "--n", "15", "--seed", "3")))

    def test_without_any_token_erg_does_not_move(self):
        out = self.run_it("twin-last-plain", "--n", "10", "--seed", "3", "--loss", "1.0")
        self.assertIn("goal   0.0 %", out)

    def test_the_places_file_is_current(self):
        self.assertEqual((SIM / "places.txt").read_text().splitlines(), places.lines())


if __name__ == "__main__":
    unittest.main()
