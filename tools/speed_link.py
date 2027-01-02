"""Gives the speed decided from the room's sensors to erg's command client, which holds the stop (erg#258). Standard library only.

    link = SpeedLink(port)
    while ...:                               # 10 times per second
        link.send(forward, sideways, turning)        m/s, m/s, rad/s, in erg's directions: forward, left, left
        told = link.told()                           what the client really sent to erg; (0, 0, 0) if that is not known

The client decides, not this program: it uses a speed only while its operator has armed it, a pressed key always wins, and if no new speed comes for
0.3 s it sends zero, after 1.0 s a stop. So this side never repeats an old speed: if nothing new was decided, nothing is sent.

    python tools/speed_link.py --port P [--forward 0.05] [--seconds 5]       to try it: one speed for some seconds, then nothing
Written by an AI assistant (Claude Code), 2027-01-02.
"""
import argparse
import json
import math
import socket
import time

FRESH = 0.5                     # s: an answer older than this says nothing about now


class SpeedLink:
    def __init__(self, port, clock=time.monotonic):
        self.to, self.clock = ("127.0.0.1", port), clock
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(("127.0.0.1", 0))
        self.socket.setblocking(False)
        # goes on rising if this program is started again: the client takes only numbers newer than the last
        self.seq = int(time.time() * 20) % 2 ** 32
        self.answer, self.at = None, -math.inf

    def send(self, vx, vy=0.0, wz=0.0):
        """False if nothing was sent: not finite, or the client is not there. Nothing sent means that erg stops."""
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (vx, vy, wz)):
            return False
        self.seq = (self.seq + 1) % 2 ** 32
        try:
            self.socket.sendto(json.dumps({"seq": self.seq, "vx": float(vx), "vy": float(vy), "wz": float(wz)}).encode(), self.to)
        except OSError:
            return False
        return True

    def state(self):
        """The newest answer of the client, or None if there is no fresh one: armed, legs, sent, last_stop."""
        for _ in range(1000):
            try:
                data, sender = self.socket.recvfrom(4096)
            except BlockingIOError:
                break
            except OSError:                 # Windows reports here that nobody listened to the last datagram
                continue
            if sender != self.to:
                continue
            try:
                a = json.loads(data)
                good = isinstance(a["armed"], bool) and len(a["sent"]) == 3 and all(math.isfinite(v) for v in a["sent"])
            except (ValueError, KeyError, TypeError):
                continue
            if good:
                self.answer, self.at = a, self.clock()
        return self.answer if self.clock() - self.at <= FRESH else None

    def told(self):
        """What erg is walking by: only what the client says it sent, never what was asked of it, and nothing unless all four legs say that they
        walk. The client sends a speed also while erg lies or stands up."""
        a = self.state()
        legs = a.get("legs") if a else None
        walks = isinstance(legs, list) and len(legs) == 4 and all(x == "walking" for x in legs)
        return tuple(float(v) for v in a["sent"]) if walks and a["armed"] else (0.0, 0.0, 0.0)

    def close(self):
        self.socket.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--forward", type=float, default=0.05)
    p.add_argument("--seconds", type=float, default=5.0)
    a = p.parse_args()
    link, end, shown = SpeedLink(a.port), time.monotonic() + a.seconds, None
    while time.monotonic() < end + 2:
        if time.monotonic() < end:
            link.send(a.forward)
        time.sleep(0.1)
        s = link.state()
        line = f"armed {s['armed']}, sent {s['sent']}, legs {s.get('legs')}, last stop {s.get('last_stop')!r}" if s else "no answer from the client"
        if line != shown:
            print(f"{time.monotonic() - end + a.seconds:5.1f} s  {line}", flush=True)
            shown = line


if __name__ == "__main__":
    main()
