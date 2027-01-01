"""Tests of tools/record.py without boards. Written by an AI assistant (Claude Code), 2027-01-01."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "record.py"
sys.path.insert(0, str(TOOL.parent))
import record  # noqa: E402


def run(out, *args, answers=None):
    return subprocess.run([sys.executable, str(TOOL), *args, "--fake", "--speed", "50", "--out", str(out)], capture_output=True, encoding="utf-8", input=answers)


class Recorder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_half_of_the_trials_are_no_moves_and_the_order_is_fixed(self):
        plan = record.order(60, 12)
        self.assertEqual(len(plan), 60)
        self.assertEqual(sum(k in record.MOVES for k, _ in plan), 30)
        self.assertEqual(plan[:20], record.order(20, 12))
        self.assertNotEqual(plan, record.order(60, 13))
        # a day cut short after half of the trials still has of everything
        self.assertGreaterEqual(min(sum(k == kind for k, _ in plan[:30]) for kind in ("push-across", "push-short", "push-along", "touch", "pass")), 2)

    def test_stops_goes_on_and_repeats_a_trial(self):
        # one trial; the second is done again once; then stop
        r = run(self.out, "trial", "--trials", "6", "--seconds", "2", "--ports", "X", "Y", answers="\n\n\nr\n\n\nq\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(list(self.out.glob("t*.json"))), 2)
        r = run(self.out, "trial", "--trials", "6", "--seconds", "2", "--ports", "X", "Y", "--yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("残り 4 回", r.stdout)
        kinds = [json.loads(f.read_text())["kind"] for f in sorted(self.out.glob("t*.json"))]
        self.assertEqual(kinds, [k for k, _ in record.order(6, 12)])
        self.assertEqual(len(list(self.out.glob("t*.csv"))), 12)
        self.assertEqual(run(self.out, "check").returncode, 0)

    def test_check_finds_a_cut_file(self):
        run(self.out, "trial", "--trials", "6", "--seconds", "2", "--ports", "X", "--yes")
        f = next(self.out.glob("t*-A.csv"))
        f.write_text("\n".join(f.read_text().splitlines()[:5]))
        r = run(self.out, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f.name, r.stdout)

    def test_wall(self):
        r = run(self.out, "wall", "--seconds", "2", "--ports", "X", answers="2000\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("よい", r.stdout)

    def test_marks(self):
        r = run(self.out, "marks", "--marks", "2", "--seconds", "2", "--ports", "X", "Y", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(f.name for f in self.out.glob("mark*.csv")), [f"mark{k}-{n}.csv" for k in range(3) for n in "AB"])

    def test_bad_recordings_are_named(self):
        row = lambda k, st: ["0", 65 * k, k, 64, 40] + [1000] * 64 + [st] * 64 + [0] * 256
        self.assertEqual(record.quality([row(k, 5) for k in range(30)], 2), "")
        self.assertIn("少ない", record.quality([row(k, 5) for k in range(10)], 2))
        self.assertIn("抜けた", record.quality([row(2 * k, 5) for k in range(30)], 2))
        self.assertIn("区画", record.quality([row(k, 255) for k in range(30)], 2))


if __name__ == "__main__":
    unittest.main()
