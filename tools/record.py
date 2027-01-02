#!/usr/bin/env python3
"""実機の記録: 人が箱や椅子を動かす・動かさない場面を、距離センサー(最大3台)で同時に記録する。

マイコンには biot の vl53-eval を書き込んでおく(このファイルは何も書き込まない)。

    python tools/record.py ports                                 つながっているマイコンの一覧
    python tools/record.py wall  --ports COM5 COM6 COM7          壁に向けた確認(1 回 20 秒)
    python tools/record.py distance --ports COM5 COM6 COM7       明るい面と暗い面を、決まった距離で測る(6 か所、1 か所 5 秒)
    python tools/record.py trial --ports COM5 COM6 COM7          動作の記録。途中で止めても、同じコマンドで続きから
    python tools/record.py marks --ports COM5 COM6               床の印に置いた箱の位置の記録(1 か所 5 秒)
    python tools/record.py leg   --ports COM5                    erg の脚 1 本が見えるか(4 回、1 回 5 秒)
    python tools/record.py check                                 記録の確認
    (どれにも --fake を付けると、マイコンなしで練習できる)

センサーの名前は、ポートを書いた順に A、B、C。保存先は recordings/ (git に入らない)。
必要なもの: pyserial(--fake では要らない)。AI アシスタント(Claude Code)が書いた、2027-01-01。
"""
import argparse
import csv
import json
import math
import random
import sys
import threading
import time
from pathlib import Path

BAUD = 921600
FIELDS = ["d", "st", "sg", "sp", "nt", "am"]   # mm, status (5 and 9 are valid), sigma, signal, targets, ambient
# the line: a tape on the floor, 1 m in front of the thing; erg would walk on it. The number: how often in 60 trials, half of them without a move
KINDS = {
    "push-across": (10, "箱まで歩く → 止まる → かがむ → 箱を、線を**越える**まで押す(1.5 m)"),
    "push-short": (6, "箱まで歩く → 止まる → かがむ → 箱を線の方へ押し、線の**手前 30 cm で止める**"),
    "push-along": (6, "箱まで歩く → 止まる → かがむ → 箱を、線と**平行に** 1 m 押す"),
    "carry": (4, "箱まで歩く → 止まる → かがむ → 箱を持ち上げ、線を越えて運び、置く"),
    "chair": (4, "椅子まで歩く → 止まる → 手をかける → 椅子を、線を越えるまで動かす"),
    "pass": (8, "箱のそばを歩いて通り過ぎる(止まらない)"),
    "touch": (16, "箱まで歩く → 止まる → かがむ → 箱に触る → **動かさずに**離れる"),
    "chair-touch": (6, "椅子まで歩く → 止まる → 手をかける → **動かさずに**離れる"),
}
MOVES = ("push-across", "push-short", "push-along", "carry", "chair")
SPEEDS = ("ゆっくり(1 m を 3 秒)", "ふつう(1 m を 2 秒)")     # 0.33 and 0.5 m/s


def order(trials, seed):
    """(kind, speed) for every trial, in an order drawn from the seed; fewer trials are the first of the same order."""
    draw = random.Random(seed)
    out = [(k, SPEEDS[i % 2] if k in MOVES else "") for k, (n, _) in KINDS.items() for i in range(n)]
    draw.shuffle(out)
    return out[:trials]


DISTANCES = [(t, mm) for mm in (500, 1500, 2500) for t in ("light", "dark")]
TARGET = {"light": "**白い紙**をはった面", "dark": "**黒っぽいズボン(布)**をかけた面"}


def line(points):
    """Least squares through (measured with the tape, median of the sensor): factor and offset (mm) that turn a reading into the tape's distance,
    and the largest error that is left, as a share of the distance."""
    n, mx, my = len(points), sum(y for _, y in points) / len(points), sum(x for x, _ in points) / len(points)
    var = sum((y - mx) ** 2 for _, y in points)
    factor = sum((y - mx) * (x - my) for x, y in points) / var if n > 1 and var > 0 else my / mx
    offset = my - factor * mx
    return factor, offset, max(abs(factor * y + offset - x) / x for x, y in points)


class Fake:
    """Answers as the boards' program does: a wall 2 m away, a box that leaves halfway."""
    target = None
    leg = None                      # mm: a thin leg stands there, in two zones; from 1.5 m it is seen in every second frame

    def __init__(self, name, speed):
        self.r, self.speed, self.left, self.k, self.lines = random.Random(name), speed, 0, 0, []

    def send(self, cmd):
        if cmd == "info":
            self.lines += ["#INFO fw=fake", "#CFG nz=64 hz=15 mode=auto it_ms=10 sharp=14 order=strongest"]
        elif cmd.startswith("start"):
            self.left, self.k = int(cmd.split()[1]), 0
            self.total = self.left
            self.lines.append("#OK " + cmd)
        elif cmd == "stop":
            self.left = 0
            self.lines.append("#OK stop")
        else:
            self.lines.append("#OK " + cmd)

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        if not self.left:
            time.sleep(0.01 / self.speed)
            return None
        time.sleep(0.065 / self.speed)
        self.left -= 1
        self.k += 1
        d = [int(self.r.gauss(1000 if z % 8 in (3, 4) and self.k < self.total / 2 else 2000, 8)) for z in range(64)]
        back = 5
        if self.target:                                     # 3 % and 10 mm off; dark cloth comes back up to 2 m
            d, back = [int(self.r.gauss(self.target[1] * 1.03 + 10, 5)) for _ in d], 255 if self.target[0] == "dark" and self.target[1] > 2000 else 5
        if self.leg is not None:
            d = [int(self.r.gauss(2600, 8)) for _ in range(64)]
            for z in (27, 35) if self.leg and (self.leg < 1500 or self.k % 2) else ():
                d[z] = int(self.r.gauss(self.leg, 8))
        v = d + [back] * 64 + [6] * 64 + [900] * 64 + [1] * 64 + [2] * 64
        if not self.left:
            self.lines.append(f"#DONE frames={self.k}")
        return f"F,{self.k * 65},{self.k - 1},64,40," + ",".join(map(str, v))

    def close(self):
        pass


class Board:
    def __init__(self, port):
        import serial
        s = self.s = serial.Serial()
        s.port, s.baudrate, s.timeout, s.dtr, s.rts = port, BAUD, 0.2, False, False
        s.open()

    def send(self, cmd):
        self.s.write((cmd + "\n").encode())
        self.s.flush()

    def readline(self):
        b = self.s.readline()
        return b.decode("utf-8", "replace").rstrip("\r\n") if b else None

    def close(self):
        self.s.close()


def wait_for(link, starts, seconds, again=None):
    end, nxt = time.time() + seconds, 0.0
    while time.time() < end:
        if again and time.time() >= nxt:
            link.send(again)
            nxt = time.time() + 2
        ln = link.readline()
        if ln and ln.startswith("#ERR"):
            raise RuntimeError(ln)
        if ln and ln.startswith(starts):
            return ln
    raise RuntimeError("応答がありません")


def connect(a):
    links = {}
    for name, port in zip("ABC", a.ports or "ABC"):
        try:
            links[name] = Fake(name, a.speed) if a.fake else Board(port)
            links[name].send("stop")                       # 前の記録の途中で止めたとき
            wait_for(links[name], "#CFG", 20, again="info")
            for c in ("res 8", "hz 15"):
                links[name].send(c)
                wait_for(links[name], "#OK " + c, 5)
        except Exception as e:
            sys.exit(f"センサー {name}({port})とつながりません: {e}\n"
                     "→ USB ケーブル、ポートの番号、センサーの配線(青=21、黄=22)を確かめて、同じコマンドをもう一度。")
        print(f"センサー {name}({port}): つながりました")
    return links


def record(links, seconds):
    """All sensors at once. {name: rows}, a row = PC time, board time, index, zones, temperature, then the fields."""
    frames, rows, errors = math.ceil(seconds * 15.4), {n: [] for n in links}, {}

    def one(name, link):
        try:
            link.send(f"start {frames}")
            end = time.time() + 2 * seconds + 10
            while time.time() < end:
                ln = link.readline()
                if ln is None:
                    continue
                if ln.startswith("#DONE"):
                    return
                if ln.startswith("#ERR"):
                    raise RuntimeError(ln)
                if ln.startswith("F,"):
                    try:
                        v = [int(x) for x in ln.split(",")[1:]]
                    except ValueError:
                        continue                            # a damaged line: seen later as a gap in the index
                    if len(v) >= 4 and len(v) == 4 + 6 * v[2]:
                        rows[name].append([f"{time.time():.3f}"] + v)
            raise RuntimeError("終わりの合図が来ません")
        except Exception as e:
            errors[name] = str(e)

    threads = [threading.Thread(target=one, args=x) for x in links.items()]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return rows, errors


def quality(rows, seconds):
    """What is wrong with one sensor's recording, or '' if nothing is."""
    if len(rows) < 0.8 * 15 * seconds:
        return f"フレームが少ない({len(rows)})"
    idx = [r[2] for r in rows]
    lost = idx[-1] - idx[0] + 1 - len(idx)
    if lost > 0.05 * len(idx):
        return f"抜けたフレームが多い({lost})"
    valid = sum(s in (5, 9) for r in rows for s in r[5 + r[3]:5 + 2 * r[3]]) / sum(r[3] for r in rows)
    return f"測れた区画が少ない({valid:.0%})" if valid < 0.2 else ""


def save(path, rows):
    nz = rows[0][3]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pc_time", "t_ms", "idx", "nz", "temp_c"] + [f"{n}{i}" for n in FIELDS for i in range(nz)])
        w.writerows(rows)


def ask(text, a):
    return "" if a.fake and a.yes else input(text).strip().lower()


def count_down(a):
    for k in (3, 2, 1):
        print(f"  {k}", end=" ", flush=True)
        time.sleep(1 / a.speed)
    print("\a  始め!", flush=True)


def wall(a):
    links = connect(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    distance = ask("壁までの距離をメジャーで測り、mm で入力して Enter: ", a) or "2000"
    rows, errors = record(links, 20 if not a.seconds else a.seconds)
    bad = False
    for name, r in rows.items():
        why = errors.get(name) or quality(r, a.seconds or 20)
        mid = sorted(x[5 + z] for x in r for z in (27, 28, 35, 36))
        print(f"センサー {name}: " + (f"やり直し: {why}" if why else f"よい。フレーム {len(r)}、中央の距離 {mid[len(mid) // 2]} mm(メジャー {distance} mm)"))
        bad |= bool(why)
        if r:
            save(out / f"wall-{distance}mm-{time.strftime('%H%M%S')}-{name}.csv", r)
    [x.close() for x in links.values()]
    sys.exit("同じコマンドで、もう一度。" if bad else 0)


def distance(a):
    """How far off is each sensor, would one factor and one offset mend it, and from how far does dark cloth come back?"""
    links, out, got = connect(a), Path(a.out), {}
    out.mkdir(parents=True, exist_ok=True)
    seconds = a.seconds or 5
    for k, (target, mm) in enumerate(DISTANCES):
        while True:
            text = ask(f"\n[{k + 1}/{len(DISTANCES)}] {TARGET[target].replace('**', '')}を、センサーから {mm / 1000:g} m の所に、まっすぐ向けて置く。"
                       f"\n  人は横へ離れる。メジャーで測った距離(mm)を入力して Enter({mm} ちょうどなら、そのまま Enter。やめるときは q): ", a)
            if text == "q":
                break
            if text and not (text.isdigit() and 100 <= int(text) <= 4000):
                print("  mm の数字だけを入力してください(例: 1495)。")
                continue
            tape = int(text or mm)
            for x in links.values() if a.fake else ():
                x.target = (target, tape)
            rows, errors = record(links, seconds)
            why = {n: errors.get(n) or ("" if len(r) >= 0.8 * 15 * seconds else f"フレームが少ない({len(r)})") for n, r in rows.items()}
            why = {n: w for n, w in why.items() if w}
            if not why:
                break
            print("  記録に失敗しました: " + "、".join(f"{n}: {w}" for n, w in why.items()) + "。もう一度。")
            if a.fake and a.yes:
                sys.exit(1)
        if text == "q":
            break
        for n, r in rows.items():
            save(out / f"distance-{target}-{mm}-tape{tape}-{n}.csv", r)
            nz = r[0][3]
            mid = [(x[5 + z], x[5 + nz + z]) for x in r for z in (27, 28, 35, 36)]
            good = sorted(d for d, s in mid if s in (5, 9) and abs(d - tape) < 0.15 * tape)      # farther off: something behind or before the target
            share = len(good) / len(mid)
            got.setdefault(n, []).append((target, tape, good[len(good) // 2] if share >= 0.5 else None, share))
            print(f"  センサー {n}: " + (f"{good[len(good) // 2]} mm({(good[len(good) // 2] - tape) / tape:+.1%})" if good else "測れない") + f"、測れた割合 {share:.0%}")
    [x.close() for x in links.values()]
    print("\nまとめ(統括のセッションに、この表ごと渡してください)")
    for n, rows in got.items():
        points = [(tape, d) for target, tape, d, _ in rows if target == "light" and d]
        dark = [tape for target, tape, _, share in rows if target == "dark" and share >= 0.9]
        text = "白い面: 測れた距離が足りない"
        if len(points) >= 2:
            f, o, left = line(points)
            text = f"いちばん大きいずれ {max(abs(d - t) / t for t, d in points):.1%}、補正 ×{f:.3f} {o:+.0f} mm のあと {left:.1%}"
        print(f"センサー {n}: {text}。暗い布が9割以上見えた距離: " + (f"{max(dark)} mm まで" if dark else "なし"))


LEG = (500, 1000, 1500)             # mm
NEARER = 150                        # mm: a zone sees the leg if it reads at the leg's distance and that much nearer than without the leg


def zones(rows):
    """Per zone: the share of frames with a valid reading, and the median of those (None if there are none)."""
    nz, out = rows[0][3], []
    for z in range(nz):
        d = sorted(r[5 + z] for r in rows if r[5 + nz + z] in (5, 9))
        out.append((len(d) / len(rows), d[len(d) // 2] if d else None))
    return out


def sees(rows, empty, mm):
    """(share of the frames in which at least one zone sees the leg, zones that see it in at least half of the frames)"""
    nz, before = rows[0][3], zones(empty)

    def on(r, z):
        share, was = before[z]
        d = r[5 + z]
        return r[5 + nz + z] in (5, 9) and abs(d - mm) <= 0.12 * mm + 30 and (share < 0.5 or d < was - NEARER)

    each = [[on(r, z) for z in range(nz)] for r in rows]
    return sum(any(x) for x in each) / len(each), sum(sum(x[z] for x in each) >= len(each) / 2 for z in range(nz))


def leg(a):
    """One printed leg of erg on the floor: from which distance does the sensor see it?"""
    links, out, got, empty = connect(a), Path(a.out), {}, {}
    out.mkdir(parents=True, exist_ok=True)
    seconds = a.seconds or 5
    for k, mm in enumerate((0, *LEG)):
        what = ("脚を置かず、センサーの前を空ける。うしろの壁や物は、2 m 以上離す" if mm == 0
                else f"脚を床から立てて、センサーの正面 {mm / 1000:g} m に置く(手でさわらず、テープや粘土で立てる)")
        while True:
            if ask(f"\n[{k + 1}/{1 + len(LEG)}] {what}。人は横へ離れて、Enter(やめるときは q): ", a) == "q":
                [x.close() for x in links.values()]
                return
            for x in links.values() if a.fake else ():
                x.leg = mm
            rows, errors = record(links, seconds)
            why = {n: errors.get(n) or ("" if len(r) >= 0.8 * 15 * seconds else f"フレームが少ない({len(r)})") for n, r in rows.items()}
            why = {n: w for n, w in why.items() if w}
            if not why:
                break
            print("  記録に失敗しました: " + "、".join(f"{n}: {w}" for n, w in why.items()) + "。もう一度。")
            if a.fake and a.yes:
                sys.exit(1)
        for n, r in rows.items():
            save(out / f"leg-{mm}-{n}.csv", r)
            if mm == 0:
                empty[n] = r
                print(f"  センサー {n}: よい")
            else:
                share, many = sees(r, empty[n], mm)
                got.setdefault(n, []).append(f"{mm / 1000:g} m {share:.0%}({many} 区画)")
                print(f"  センサー {n}: 脚が見えた割合 {share:.0%}、いつも見えた区画 {many}")
    [x.close() for x in links.values()]
    print("\nまとめ(統括のセッションに、この表ごと渡してください)")
    for n, x in got.items():
        print(f"センサー {n}: 脚が見えた割合  " + "、".join(x))


def trial(a):
    plan, out = order(a.trials, a.seed), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seconds = a.seconds or 12
    done = lambda k: list(out.glob(f"t{k:03d}-*.json"))
    todo = [k for k in range(len(plan)) if not done(k)]
    if not todo:
        print("全部終わっています。次は: python tools/record.py check")
        return
    links = connect(a)
    print(f"\n全部で {len(plan)} 回、残り {len(todo)} 回。1 回 {seconds} 秒。「始め!」のあとに動き始めます。")
    for k in todo:
        while True:
            kind, speed = plan[k]
            print(f"\n[{k + 1}/{len(plan)}] {KINDS[kind][1].replace('**', '')}" + (f"\n  速さ: {speed}" if speed else ""))
            if ask("  物を元の場所に戻し、準備ができたら Enter(やめるときは q): ", a) == "q":
                print("ここまでを保存しました。同じコマンドで続きから始まります。")
                [x.close() for x in links.values()]
                return
            count_down(a)
            start = time.time()
            rows, errors = record(links, seconds)
            why = {n: errors.get(n) or quality(r, seconds) for n, r in rows.items()}
            why = {n: w for n, w in why.items() if w}
            if why:
                print("  記録に失敗しました: " + "、".join(f"{n}: {w}" for n, w in why.items()) + "。この回をやり直します。")
                if a.fake and a.yes:
                    sys.exit(1)
                continue
            if ask("  終わり。言われたとおりに動けましたか? はい=Enter、やり直し=r: ", a) == "r":
                continue
            break
        stem = f"t{k:03d}-{kind}"
        for n, r in rows.items():
            save(out / f"{stem}-{n}.csv", r)
        # written last: a trial counts as done only when its frames are on the disk
        (out / f"{stem}.json").write_text(json.dumps({"trial": k, "kind": kind, "speed": speed, "moves": kind in MOVES, "started": start, "seconds": seconds, "seed": a.seed, "sensors": list(rows), "fake": a.fake}), encoding="utf-8")
    [x.close() for x in links.values()]
    print("\n全部終わりました。次は: python tools/record.py check")


def marks(a):
    """A box of erg's size at marks on the floor: how well can the sensors tell where it is?"""
    links = connect(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seconds = a.seconds or 5
    for k in range(a.marks + 1):
        what = "箱をどけて、センサーの前に何もない状態にする" if k == 0 else f"箱の中心を、印 {k} の真上に置く"
        while True:
            if ask(f"\n[{k}/{a.marks}] {what}。人は離れて、Enter(やめるときは q): ", a) == "q":
                [x.close() for x in links.values()]
                return
            rows, errors = record(links, seconds)
            why = {n: errors.get(n) or quality(r, seconds) for n, r in rows.items()}
            why = {n: w for n, w in why.items() if w}
            if not why:
                break
            print("  記録に失敗しました: " + "、".join(f"{n}: {w}" for n, w in why.items()) + "。もう一度。")
            if a.fake and a.yes:
                sys.exit(1)
        for n, r in rows.items():
            save(out / f"mark{k}-{n}.csv", r)
        print("  よい。")
    [x.close() for x in links.values()]
    print("\n印の記録が終わりました。")


def check(a):
    out, count, bad = Path(a.out), {}, 0
    for j in sorted(out.glob("t*.json")):
        m = json.loads(j.read_text(encoding="utf-8"))
        count[m["kind"]] = count.get(m["kind"], 0) + 1
        for n in m["sensors"]:
            f = out / f"{j.stem}-{n}.csv"
            lines = len(f.read_text(encoding="utf-8").splitlines()) - 1 if f.exists() else 0
            if lines < 0.8 * 15 * m["seconds"]:
                print(f"足りない: {f.name}({lines} フレーム)")
                bad += 1
    for k, (n, text) in KINDS.items():
        print(f"{count.get(k, 0):3d} / {n:2d} 回  {text.replace('**', '')}")
    print(f"合計 {sum(count.values())} 回。" + (f"問題のあるファイル {bad} 個。" if bad else "問題なし。"))
    sys.exit(1 if bad or not count else 0)


def ports(a):
    if a.fake:
        print("COM5  (練習)\nCOM6  (練習)\nCOM7  (練習)")
        return
    from serial.tools import list_ports
    found = [p for p in list_ports.comports() if p.vid is not None]
    for p in found:
        print(f"{p.device}  {p.description}")
    if not found:
        sys.exit("見つかりません。USB ケーブル(データ通信対応)を確かめてください。")


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["ports", "wall", "distance", "leg", "trial", "marks", "check"])
    p.add_argument("--ports", nargs="+")
    p.add_argument("--out", default="recordings/day1")
    p.add_argument("--trials", type=int, default=40, help="回数(60 まで)")
    p.add_argument("--marks", type=int, default=6, help="床の印の数")
    p.add_argument("--seed", type=int, default=12)
    p.add_argument("--seconds", type=float, default=0)
    p.add_argument("--fake", action="store_true", help="マイコンなしの練習")
    p.add_argument("--yes", action="store_true", help="--fake のとき、質問に自動で答える(テスト用)")
    p.add_argument("--speed", type=float, default=1.0, help="--fake を速くする倍率(テスト用)")
    a = p.parse_args()
    if a.fake and a.out == "recordings/day1":
        a.out = "recordings/practice"                       # 練習を本物に混ぜない
    if a.what in ("wall", "distance", "leg", "trial", "marks") and not a.fake and not a.ports:
        sys.exit("--ports が要ります。例: --ports COM5 COM6 COM7(番号は python tools/record.py ports で分かります)")
    if a.ports and len(a.ports) > 3:
        sys.exit("センサーは 3 台までです。")
    {"ports": ports, "wall": wall, "distance": distance, "leg": leg, "trial": trial, "marks": marks, "check": check}[a.what](a)


if __name__ == "__main__":
    main()
