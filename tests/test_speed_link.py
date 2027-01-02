"""tools/speed_link.py against a stand-in for erg's client. Written by an AI assistant (Claude Code), 2027-01-02."""
import json
import socket
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import speed_link  # noqa: E402


class Link(unittest.TestCase):
    def setUp(self):
        self.client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client.bind(("127.0.0.1", 0))
        self.client.settimeout(2)
        self.now = 100.0
        self.link = speed_link.SpeedLink(self.client.getsockname()[1], clock=lambda: self.now)
        self.addCleanup(self.client.close)
        self.addCleanup(self.link.close)

    def heard(self):
        data, self.sender = self.client.recvfrom(4096)
        return json.loads(data)

    def answer(self, **kw):
        self.client.sendto(json.dumps({"armed": True, "legs": ["walking"] * 4, "sent": [0.1, 0, 0], "last_stop": "", **kw}).encode(), self.sender)
        time.sleep(0.05)

    def test_numbers_rise_also_after_a_new_start(self):
        self.assertTrue(self.link.send(0.1, -0.02, 0.3))
        a = self.heard()
        self.assertEqual((a["vx"], a["vy"], a["wz"]), (0.1, -0.02, 0.3))
        self.link.send(0)
        b = self.heard()
        self.assertEqual(b["seq"], a["seq"] + 1)
        time.sleep(0.15)
        again = speed_link.SpeedLink(self.link.to[1])
        self.addCleanup(again.close)
        again.send(0.1)
        self.assertGreater(self.heard()["seq"], b["seq"])

    def test_nothing_is_sent_for_a_speed_that_is_none(self):
        for bad in (float("nan"), float("inf"), None, "0.1"):
            self.assertFalse(self.link.send(bad), bad)
        self.client.settimeout(0.1)
        with self.assertRaises(TimeoutError):
            self.heard()

    def test_told_is_what_the_client_sent_and_only_while_that_is_fresh_and_armed(self):
        self.assertEqual(self.link.told(), (0.0, 0.0, 0.0))                      # no answer yet
        self.link.send(0.1)
        self.heard()
        self.answer(sent=[0.07, 0.01, 0])
        self.assertEqual(self.link.told(), (0.07, 0.01, 0.0))                    # it ramps: less than was asked
        self.now += 0.6
        self.assertEqual(self.link.told(), (0.0, 0.0, 0.0))
        self.answer(armed=False, sent=[0.07, 0, 0], last_stop="key")
        self.assertEqual(self.link.told(), (0.0, 0.0, 0.0))
        self.assertEqual(self.link.state()["last_stop"], "key")

    def test_told_is_nothing_while_erg_does_not_walk(self):
        self.link.send(0.1)
        self.heard()
        for legs in (None, ["lying"] * 4, ["walking"] * 3 + ["standing"], ["walking"] * 3 + [None], ["walking"]):
            self.answer(legs=legs)
            self.assertEqual(self.link.told(), (0.0, 0.0, 0.0), legs)

    def test_damaged_answers_and_strangers_are_left_out(self):
        self.link.send(0.1)
        self.heard()
        for data in (b"", b"{", b"[]", b'{"armed": 1, "sent": [0,0,0]}', b'{"armed": true, "sent": [0,0]}', b'{"armed": true, "sent": [NaN,0,0]}'):
            self.client.sendto(data, self.sender)
        other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(other.close)
        other.sendto(b'{"armed": true, "sent": [0.1,0,0]}', self.sender)
        time.sleep(0.05)
        self.assertIsNone(self.link.state())

    def test_no_client_is_no_error(self):
        self.client.close()
        for _ in range(3):
            self.link.send(0.1)
            time.sleep(0.02)
            self.assertIsNone(self.link.state())


if __name__ == "__main__":
    unittest.main()
