"""sim/graph.py: who needs whom. Written by an AI assistant (Claude Code), 2027-01-01."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import graph  # noqa: E402


class Graph(unittest.TestCase):
    def pairs(self, reach):
        g = graph.graph(reach)
        of = {u["id"]: u["group"] for u in g["units"]}
        return g, {(of[c["src"]], of[c["dst"]]) for c in g["couplings"] if of[c["src"]] != of[c["dst"]]}

    def test_four_patches_stay_within_areas_that_touch_and_eight_do_not(self):
        g, pairs = self.pairs(4)
        self.assertEqual(len(g["units"]), 126)
        self.assertEqual([sum(u["group"] == k for u in g["units"]) for k in range(6)], [25, 20, 25, 20, 16, 20])
        ends = {(a, b) for a in (0, 3) for b in (2, 5)}
        self.assertEqual(pairs, {(a, b) for a in range(6) for b in range(6) if a != b} - ends - {(b, a) for a, b in ends})
        self.assertIn((0, 2), self.pairs(8)[1])

    def test_the_map_of_devices_links_just_those(self):
        text = (Path(__file__).resolve().parent.parent / "sim" / "devices-fallback.yaml").read_text(encoding="utf-8")
        links = {tuple(int(x.strip()[4:]) for x in row.split("devices: [")[1].split("]")[0].split(",")) for row in text.splitlines() if "id: link" in row}
        self.assertEqual(links, {(a, b) for a, b in self.pairs(4)[1] if a < b})

    def test_the_sensors_are_those_of_the_simulation_and_send_only_over_links(self):
        import walk
        self.assertEqual(graph.SENSORS, walk.SIX + [walk.SEVENTH])
        g, pairs = self.pairs(4)
        of = {u["id"]: u["group"] for u in g["units"]}
        for d in g["deliveries"]:
            k = int(d["device"][4:])
            self.assertTrue(k == 6 or k == of[d["unit"]] or (k, of[d["unit"]]) in pairs, d)
        self.assertTrue(graph.sees((0, 0, 0), 5, 0))              # straight ahead
        self.assertFalse(graph.sees((0, 0, 0), 0, 4))             # beside it
        self.assertFalse(graph.sees((0, 0, 0), 13, 0))            # too far


if __name__ == "__main__":
    unittest.main()
