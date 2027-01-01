"""The reference of the `tokens` message. Written by an AI assistant (Claude Code), 2027-01-01."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import message  # noqa: E402

TOKENS = [[1.0, 0.5, 0.0, 1.0], [0.25, 0.3333, 0.75, 0.1111]]


class Message(unittest.TestCase):
    def setUp(self):
        self.data = message.pack(33, 7, 1234, 5, 2, 80, TOKENS)

    def test_fixed_example(self):
        self.assertEqual(len(self.data), 156)
        self.assertEqual(self.data[:32].hex(), "4552474d0121210007000000d2040000020502005000" + "0000" + "ff8000ff4055bf1c")
        self.assertEqual(self.data[32:152], bytes(120))
        self.assertEqual(self.data[152:].hex(), "ffd830c6")

    def test_back_within_half_a_step(self):
        m = message.unpack(self.data, 2)
        self.assertEqual((m["sender"], m["seq"], m["t_ms"], m["first"], m["age_ms"]), (33, 7, 1234, 5, 80))
        for a, b in zip(sum(TOKENS, []), sum(m["tokens"], [])):
            self.assertLessEqual(abs(a - b), 0.5 / 255 + 1e-9)

    def test_every_damaged_bit_and_another_table_are_dropped(self):
        for k in range(8 * len(self.data)):
            d = bytearray(self.data)
            d[k // 8] ^= 1 << k % 8
            self.assertIsNone(message.unpack(bytes(d), 2), k)
        self.assertIsNone(message.unpack(self.data, 3))
        self.assertIsNone(message.unpack(self.data[:-1], 2))

    def test_limits(self):
        for bad in (dict(sender=31), dict(tokens=[]), dict(tokens=TOKENS * 17)):
            with self.assertRaises(ValueError):
                message.pack(**{**dict(sender=32, seq=0, t_ms=0, first=0, table=0, age_ms=0, tokens=TOKENS), **bad})


if __name__ == "__main__":
    unittest.main()
