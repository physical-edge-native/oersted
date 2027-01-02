"""tools/time_prediction.py runs and says something sensible. Written by an AI assistant (Claude Code), 2027-01-02."""
import subprocess
import sys
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "time_prediction.py"


class Time(unittest.TestCase):
    def test_measures_and_ends(self):
        r = subprocess.run([sys.executable, str(TOOL), "3"], capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("結果: ", r.stdout)
        self.assertNotIn("、0 回", r.stdout)


if __name__ == "__main__":
    unittest.main()
