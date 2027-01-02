#!/usr/bin/env python3
"""The measurements of 2027-01-23 on real boards: the demo's task (device/firmware/room_task.c) beside dyne's motion solver (dyne#618).

  python tools/room_day.py sensor --dyne <dyne's folder> --broker <PC> --nodes 56              one board with a VL53L5CX
  python tools/room_day.py radio  --dyne <dyne's folder> --broker <PC> --nodes 56,172,201      two or three boards, no sensor

`sensor`  Does a step of the prediction fit into 0.1 s beside the sensor and Wi-Fi? Frames per second, times, age of the cells used.
`radio`   First the boards' own messages, then with as many more as seven boards send: what is lost, and how late the rest is.

The boards run the solver ten times per second by the clock, with 700 rows of cells at most, and the task beside it. `sensor` runs it twice:
with its own test picture, in which the search has as much to do as it can have, and with the cells the task gives it. This program starts the time server the boards set their clocks by. The
firmware must have the task in it: dyne's node-esp32/build.ps1 -App device\\firmware,device. Nothing here says whether the prediction or the
map is right; it measures time and loss.

It writes room_day/<time>_<what>/results.md, the text to hand over, and the raw messages in messages.jsonl. Standard library only.
Written by an AI assistant (Claude Code), 2027-01-02.
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import time

PERIOD_MS, WAIT_MS, ROWS = 100, 25, 700
TIME_PORT = 12300
# where the sensors are said to stand (m, degrees): each looks along the wall into another board's area, so that all have something to tell
PLACES = [dict(board=0, x=0.5, y=0.3, yaw=30), dict(board=2, x=3.7, y=0.3, yaw=150), dict(board=1, x=2.1, y=0.3, yaw=30)]


def percentile(values, part):
    v = sorted(values)
    return v[min(len(v) - 1, int(part * len(v)))] if v else None


class Day:
    def __init__(self, a):
        self.a = a
        sys.path.insert(0, os.path.join(a.dyne, "scripts"))
        import hwday_parts
        self.hp = hwday_parts
        a.pc_ip = a.pc_ip or hwday_parts.guess_host(a.broker)
        self.obs = hwday_parts.Observer(hwday_parts.dyne_mqtt_lite.pick("auto"), a.broker, a.mqtt_port)
        self.obs.cl.subscribe([("dyne/node/+/room", 1), ("dyne/node/+/room/ack", 1), ("dyne/node/+/step", 1), ("dyne/node/+/tsync", 0)])
        self.server = self.clock = None
        self.out = a.out or os.path.join("room_day", time.strftime("%Y%m%d-%H%M%S") + "_" + a.what)
        os.makedirs(self.out)

    def close(self):
        for n in self.a.nodes:
            self.obs.publish(f"dyne/ctl/{n}", {"cmd": "room", "on": False, "load": 0})
        with open(os.path.join(self.out, "messages.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps([round(t, 3), topic, d]) + "\n" for t, topic, d in self.obs.since(0)[0])
        self.obs.close()
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.clock:
            self.clock.kill()
            self.clock.wait()

    def stop(self, why):
        raise self.hp.Stop(why)

    def last(self, t0, topic):
        return self.hp.newest(self.obs.since(t0)[0], topic)

    def ready(self):
        a, hp = self.a, self.hp
        hp.wait_for(self.obs, 0, 5, lambda _: True if all(n in self.obs.status for n in a.nodes) else None)
        for n in [n for n in a.nodes if n not in self.obs.online]:
            self.obs.publish(f"dyne/ctl/{n}", {"cmd": "reboot"})
        hp.wait_for(self.obs, 0, 60, lambda _: True if all(n in self.obs.online for n in a.nodes) else None)
        missing = [n for n in a.nodes if n not in self.obs.online or self.obs.status[n].get("state") == "offline"]
        if missing:
            self.stop(f"boards {missing} are not online")
        self.server = hp.open_ports(a)
        if not a.rehearsal:
            self.clock = subprocess.Popen([sys.executable, os.path.join(a.dyne, "scripts", "dyne_ntp_server.py"), "--port", str(TIME_PORT), "--quiet"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)
            if self.clock.poll() is not None:
                self.stop(f"the time server did not start: is UDP port {TIME_PORT} in use?")
            t0 = time.time()
            for n in a.nodes:
                self.obs.publish(f"dyne/ctl/{n}", {"cmd": "timesync", "server": a.pc_ip, "port": TIME_PORT})
            for n in a.nodes:
                if not hp.wait_for(self.obs, t0, 60, lambda ev, n=n: True if (hp.newest(ev, f"dyne/node/{n}/tsync") or {}).get("synced") else None):
                    self.stop(f"board {n} has no common time after 60 s")
        print(f"ready: boards {a.nodes} are online and have the common time", flush=True)

    def room(self, n, **settings):
        t0 = time.time()
        self.obs.publish(f"dyne/ctl/{n}", dict(settings, cmd="room"))
        ack = self.hp.wait_for(self.obs, t0, 10, lambda ev: self.hp.newest(ev, f"dyne/node/{n}/room/ack"))
        if ack is None:
            self.stop(f"board {n} does not know the demo's task: its firmware was built without -App")
        if not ack.get("ok"):
            self.stop(f"board {n} refused the settings {settings}")

    def files(self, live):
        """The solver's files, sent to the boards; the messages to start with. live: it takes the task's cells."""
        a, hp = self.a, self.hp
        run = os.path.join(self.out, "cells" if live else "picture")
        os.makedirs(run)
        steps = a.seconds * 1000 // PERIOD_MS
        boards = hp.prepare(a, self.obs, "motion", dict(motion=f"{steps},{ROWS}" + (",live" if live else ""), calls=1), run)
        print("sending the solver to " + ", ".join(str(b["node"]) for b in boards), flush=True)

        def send(b):
            hp.call([sys.executable, os.path.join(a.dyne, "scripts", "dyne_ota.py"), "actor", "--broker", a.broker, "--mqtt-port", str(a.mqtt_port),
                     "--nodes", str(b["node"]), "--wasm", b["file"], "--name", f"room{b['part']}", "--job", f"room-{b['node']}-{int(time.time())}",
                     "--http-host", a.pc_ip, "--http-port", str(a.http_port), "--http-root", a.http_root, "--timeout", str(a.ota_timeout)],
                    os.path.join(run, f"send-{b['node']}.log"), f"sending the file to board {b['node']}")
        with concurrent.futures.ThreadPoolExecutor(len(boards)) as pool:
            list(pool.map(send, boards))
        return boards

    def phase(self, boards, name, load):
        """One run of the solver with the task beside it: what every board said at its end."""
        a, hp = self.a, self.hp
        print(f"{name}: {a.seconds} s", flush=True)
        for b in boards:
            self.room(b["node"], load=load, zero=True)
        start = int(time.time() * 1e6) + 3_000_000
        t0 = time.time()
        for k, b in enumerate(boards):
            m = json.loads(json.dumps(b["message"]))
            m["gen"] = int(t0) + k
            m["clock"] = dict(period_ms=PERIOD_MS, wait_ms=WAIT_MS, t0_us=start, log=True)
            if "input" in m:
                m["input"]["log"] = False
            m["mode"]["rt_every"] = 1
            self.obs.publish(f"dyne/cfg/{b['node']}", m)
        for b in boards:
            ack = hp.wait_for(self.obs, t0, 15, lambda ev, b=b: hp.newest(ev, f"dyne/cfg/{b['node']}/ack"))
            if not (ack or {}).get("ok"):
                self.stop(f"board {b['node']} did not take its configuration: {(ack or {}).get('err', 'no answer')}")
        t1 = time.time()
        for b in boards:
            self.obs.publish(f"dyne/ctl/{b['node']}", {"cmd": "start"})

        def ended(ev):
            last = {b["node"]: hp.newest(ev, f"dyne/node/{b['node']}/status") for b in boards}
            bad = [f"board {n}: {d.get('err', d['state'])}" for n, d in last.items() if d and d["state"] in ("err", "offline")]
            if bad:
                self.stop("; ".join(bad))
            return last if all(d and d["state"] == "done" for d in last.values()) else None
        done = hp.wait_for(self.obs, t1, a.seconds + 30, ended)
        if done is None:
            self.stop("the run did not end in time")
        time.sleep(1.5)  # the last report
        said = []
        events = self.obs.since(t1)[0]
        for b in boards:
            rt = [d for _, t, d in events if t == f"dyne/node/{b['part']}/rt"]
            steps = [d for _, t, d in events if t == f"dyne/node/{b['part']}/step"]
            said.append(dict(node=b["node"], part=b["part"], status=done[b["node"]], room=hp.newest(events, f"dyne/node/{b['node']}/room") or {},
                             compute=[d["compute_ms"]["mean"] for d in rt], busy=[d["step_ms"]["mean"] for d in rt], steps=steps))
        return dict(name=name, load=load, boards=said)


def ms(us):
    return "-" if us is None else f"{us / 1000:.1f}"


def solver_loss(phase):
    """The solver's messages between boards: what each took, of what the other boards' steps sent it. A record names what came by link and call."""
    took = {b["part"]: {(m[0], m[1]) for s in b["steps"] for group in s["took"] for m in group} for b in phase["boards"]}
    did = {b["part"]: {s["step"] for s in b["steps"]} for b in phase["boards"]}
    sent = lost = 0
    for p, mine in took.items():
        for link in {x for x, _ in mine}:
            # the other end of a link: the part that is not this one and has the link too
            other = [q for q in took if q != p and any(x == link for x, _ in took[q])]
            for q in other:
                # (the newest message of a neighbour at the run's end may come after the last step)
                steps = sorted(did[q])[:-3]
                sent += len(steps)
                lost += sum((link, s) not in mine for s in steps)
    return sent, lost


def markdown(day, phases):
    a = day.a
    lines = [f"## The demo's task beside the prediction: {a.what}" + (" (REHEARSAL on a PC, no board took part)" if a.rehearsal else ""), "",
             f"{len(a.nodes)} board{'s' * (len(a.nodes) > 1)} ({', '.join(map(str, a.nodes))}), {time.strftime('%Y-%m-%d %H:%M')}, {a.seconds} s each, "
             f"a step every {PERIOD_MS} ms, at most {ROWS} rows per step.", ""]
    for ph in phases:
        lines += [f"### {ph['name']}", "",
                  "| board | steps, left out | prediction: middle, 99 %, largest (ms) | whole step: middle, 99 %, largest (ms) | over 100 ms |", "|---:|---|---|---|---:|"]
        for b in ph["boards"]:
            c = b["status"].get("clock", {})
            three = [" / ".join("-" if not v else f"{x:.1f}" for x in (percentile(v, 0.5) or 0, percentile(v, 0.99) or 0, max(v, default=0))) for v in (b["compute"], b["busy"])]
            lines.append(f"| {b['node']} | {c.get('steps')}, {c.get('skipped')} | {three[0]} | {three[1]} | {sum(x > PERIOD_MS for x in b['busy'])} |")
        lines += ["", "| board | frames per s, left out | frame and sending (ms) | map (ms) | cells' age when given (ms) | cells given, refused |", "|---:|---|---|---|---|---|"]
        for b in ph["boards"]:
            r = b["room"]
            t = {k: " / ".join(ms(x) for x in r.get(k, [0, None, None, None])[1:]) for k in ("frame_us", "tick_us", "age_us")}
            span = max(r.get("ticks", 0) * 0.065, 0.001)
            lines.append(f"| {b['node']} | {r.get('frames', 0) / span:.1f}, {r.get('skipped')} | {t['frame_us']} | {t['tick_us']} | {t['age_us']} | {r.get('given')}, {r.get('refused')} |")
        if len(ph["boards"]) > 1:
            lines += ["", "| from → to | evidence sent | lost | added messages sent | lost |", "|---|---:|---:|---:|---:|"]
            for x in ph["boards"]:
                for y in ph["boards"]:
                    if x is not y and x["room"] and y["room"]:
                        i, j = x["room"]["board"], y["room"]["board"]
                        cells = []
                        for kind in ("sent", "load_sent"):
                            s, h = x["room"][kind][j], y["room"]["heard" if kind == "sent" else "load_heard"][i]
                            cells += [str(s), "-" if s == 0 else f"{max(0, s - h) / s:.1%}"]
                        lines.append(f"| {x['node']} → {y['node']} | " + " | ".join(cells) + " |")
            sent, lost = solver_loss(ph)
            lines += ["", f"- The prediction's own messages: {lost} of {sent} did not come" + (f" ({lost / sent:.1%})." if sent else "."),
                      "- Under way (middle / 99 % / largest, ms): " + "; ".join(f"to {b['node']}: " + " / ".join(ms(x) for x in b["room"].get("delay_us", [0] + [None] * 3)[1:])
                                                                            for b in ph["boards"]) + ". It contains the error of the common time.",
                      f"- Added load: {ph['load']} messages of 73 bytes per second and board."]
        lines.append("")
    if a.what == "radio":
        lines += ["The third board has fewer places than the solver's trial gives it, so its cells are refused; this does not matter here."] * (len(a.nodes) == 3)
    lines += ["The counts of both sides are of their last reports, up to one second apart. Written by tools/room_day.py.", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["sensor", "radio"])
    ap.add_argument("--dyne", required=True, help="dyne's folder, with its programs built (cargo build --release -p dyne-split)")
    ap.add_argument("--broker", required=True)
    ap.add_argument("--nodes", required=True)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--load", type=int, default=290, help="radio: added messages per second and board in the second run")
    ap.add_argument("--map", type=int, default=0, help="how the sensor is mounted (room_task.c)")
    ap.add_argument("--mqtt-port", type=int, default=1883)
    ap.add_argument("--udp-port", type=int, default=7777)
    ap.add_argument("--pc-ip")
    ap.add_argument("--pc-port", type=int, default=42100)
    ap.add_argument("--http-port", type=int, default=8070)
    ap.add_argument("--ota-timeout", type=float, default=120.0)
    ap.add_argument("--programs")
    ap.add_argument("--out")
    ap.add_argument("--rehearsal", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    a.nodes = [int(n) for n in a.nodes.split(",")]
    a.programs = a.programs or os.path.join(a.dyne, "target", "release")
    if (len(a.nodes) != 1 if a.what == "sensor" else len(a.nodes) not in (2, 3)) or len(set(a.nodes)) != len(a.nodes):
        ap.error("sensor takes one board, radio two or three different ones")
    day = Day(a)
    code = 0
    try:
        day.ready()
        # a board's room number beside its part in the solver's trial; the addresses by room number
        peers = [None] * 7
        for n, place in zip(a.nodes, PLACES):
            o = day.obs.online[n]
            peers[place["board"]] = f"{o['ip']}:{o.get('udp_port', a.udp_port)}"
        for n, place in zip(a.nodes, PLACES):
            day.room(n, **place, height=0.1, map=a.map, peers=peers, made_up=a.what == "radio", on=True)
        phases = []
        if a.what == "sensor":
            phases.append(day.phase(day.files(False), "The solver's test picture: the longest search", 0))
        boards = day.files(True)
        phases.append(day.phase(boards, "The boards' own messages" if a.what == "radio" else "With the cells from the sensor", 0))
        if a.what == "radio" and a.load:
            phases.append(day.phase(boards, "With as many more messages as seven boards send", a.load))
        text = markdown(day, phases)
        with open(os.path.join(day.out, "results.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if a.what == "sensor" and not phases[0]["boards"][0]["room"].get("frames"):
            print("NO FRAMES: the sensor was not found or gives none. The other numbers are good.")
            code = 1
        print(f"Done. Hand over this file: {os.path.abspath(os.path.join(day.out, 'results.md'))}")
    except day.hp.Stop as e:
        print(f"STOPPED: {e}")
        code = 2
    finally:
        day.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
