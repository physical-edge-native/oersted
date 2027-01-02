"""Tests of experiment 3's scene and methods. Written by an AI assistant (Claude Code), 2027-01-01."""
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

SIM = Path(__file__).resolve().parent.parent / "sim"
sys.path.insert(0, str(SIM))
import person as P  # noqa: E402
import scene_table  # noqa: E402
import walk  # noqa: E402
import warn  # noqa: E402
import warn_score  # noqa: E402
import world as w  # noqa: E402

torch.set_num_threads(1)


class Scene(unittest.TestCase):
    def test_only_a_push_into_the_way_blocks_it(self):
        p = P.Person(800, 5, around=True)
        blocked, into = ~p.blocked_at().isinf(), p.moves & (p.along == 0)
        self.assertGreater(blocked[into].float().mean().item(), 0.9)
        self.assertEqual(blocked[~into].sum().item(), 0)

    def test_before_the_first_movement_both_halves_are_alike(self):
        p = P.Person(20000, 6)
        stops = ~p.passes
        wait = (torch.where(p.moves, p.start, p.leave) - p.arrive)
        for v in (wait, p.arrive, p.walk, p.chair.float(), (p.thing[:, 1] - p.y).abs()):
            a, b = v[stops & p.moves], v[stops & ~p.moves]
            self.assertLess((a.mean() - b.mean()).abs().item(), 0.06 * v.std().item() + 1e-3)

    def test_the_films_distances(self):
        p = P.Person(500, 7, film=True)
        self.assertGreaterEqual((p.thing[:, 1] - p.y).abs().min().item() - 0.2, 0.99)
        self.assertLessEqual(p.push.max().item(), 0.5)

    def test_a_raised_sensor_sees_the_person_over_the_box_only_when_raised(self):
        p = P.Person(200, 8)
        self.assertIsNone(p._above())
        p.raised = (0, 1, 2, 3, 4, 5)
        p.t = P.WARM + 4.0
        self.assertTrue((~p._above()[3]).any().item())


class Methods(unittest.TestCase):
    def test_constant_velocity_moves_a_box_on(self):
        a, b = torch.zeros(1, w.NY, w.NX), torch.zeros(1, w.NY, w.NX)
        b[0, 10:13, 10:14] = 1
        a[0, 10:13, 13:17] = 1                              # 0.3 m in 0.52 s, so 0.58 m in 1 s
        out = warn.constant_velocity(a.reshape(1, -1), b.reshape(1, -1))[1].reshape(w.NY, w.NX)
        self.assertEqual(sorted(set(out.nonzero()[:, 1].tolist())), [19, 20, 21, 22])
        self.assertEqual(sorted(set(out.nonzero()[:, 0].tolist())), [10, 11, 12])

    def test_an_alarm_counts_only_if_it_stands_in_time(self):
        times = np.arange(0, 10, 0.1)
        d = {"blocked": np.array([5.0, 5.0, np.inf])}
        s = np.zeros((3, 100), np.float32)
        s[0, times > 5.0 - warn_score.NEED + 0.2] = 1       # too late
        s[1, times > 5.0 - warn_score.NEED - 0.2] = 1       # in time
        s[2, 10:20] = 1                                     # a false alarm of 1 s
        warned, longest = warn_score.alarms(d, times, s, 0.5)
        self.assertEqual(warned[:2].tolist(), [False, True])
        self.assertAlmostEqual(longest[2], 1.0, places=5)


class Roll(unittest.TestCase):
    def test_a_method_is_judged_by_its_own_map(self):
        # a model that predicts nothing anywhere must score 0, whatever the twin shows today
        import tempfile
        from types import SimpleNamespace as N
        keep = warn.chain.SnModel
        warn.chain.SnModel = lambda path: N(forward=lambda x: torch.zeros(len(x), w.N_PATCH, 45))
        try:
            with tempfile.TemporaryDirectory() as d:
                warn.roll(N(n=5, seed=3, out=[d + "/r.npz"], model="x", approach_model=None, small_model=None))
                with np.load(d + "/r.npz") as r:
                    self.assertEqual(r["s:model"].max(), 0)
                    self.assertGreater(r["s:last value"].max(), 0.5)
        finally:
            warn.chain.SnModel = keep


class Table(unittest.TestCase):
    def test_outside_the_track_15_cm_are_enough(self):
        # all contacts after a stop come from places nearer to the track than the way walked until erg stands
        share = scene_table.contact(1.0, 0.5, 0.15, True, False)
        self.assertLess(share, 100 * 0.15 / 0.6)
        self.assertGreater(scene_table.contact(1.0, 0.5, 0.15, False, False), 2 * share)


class Walk(unittest.TestCase):
    def test_stopping_lowers_contacts_and_repeats(self):
        torch.set_grad_enabled(False)
        on, wd = walk.run("walks on", 60, 3, False)
        stop, _ = walk.run("the same at 0.05 m/s", 60, 3, False)
        again, _ = walk.run("the same at 0.05 m/s", 60, 3, False)
        self.assertLess(stop["hit"].sum().item(), on["hit"].sum().item())
        self.assertTrue(torch.equal(stop["walked"], again["walked"]))

    def test_an_empty_room_is_crossed_without_a_stop(self):
        torch.set_grad_enabled(False)
        for film in (False, True):
            free, _ = walk.run("walks on", 60, 9, film, empty=True)
            for policy in ("stops for what is in its way", "rule: waits before the track"):
                r, _ = walk.run(policy, 60, 9, film, empty=True)
                self.assertTrue(torch.equal(r["walked"], free["walked"]), (policy, film))

    def test_with_the_true_state_erg_stands_only_for_what_is_in_its_way(self):
        torch.set_grad_enabled(False)
        r, wd = walk.run("stops for what is in its way", 200, 9, False, perfect=True)
        nothing = ~(wd.moves & (wd.along == 0))
        self.assertLess((r["stood"][nothing] > 0.3).float().mean().item(), 0.02)

    def test_erg_does_not_stop_for_itself(self):
        # the first counted runs were wrong here: a near sensor's reading of erg's own edge stayed beside it as an occupied cell
        torch.set_grad_enabled(False)
        for film in (False, True):
            free, wd = walk.run("walks on", 60, 9, film)
            stops, _ = walk.run("stops for what is in its way", 60, 9, film)
            nothing = wd.passes                               # a person only walks past, on the far side of the thing
            self.assertGreater(stops["walked"][nothing].median().item(), 0.95 * free["walked"][nothing].median().item())

    def test_command(self):
        r = subprocess.run([sys.executable, str(SIM / "walk.py"), "--n", "2"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
