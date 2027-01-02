"""このパソコンで、物の動きの予測 1 回に何ミリ秒かかるかを測る(部屋 1 つ分、撮影のときと同じ計算)。0.1 秒ごとに動かすので、100 ミリ秒より十分に短いこと。

    python tools/time_prediction.py            約 20 秒

必要なもの: torch と numpy(requirements.txt)。AI アシスタント(Claude Code)が書いた、2027-01-02。
"""
import platform
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import correct  # noqa: E402
import person as P  # noqa: E402
import walk  # noqa: E402
import warn as W  # noqa: E402
import world as w  # noqa: E402

LIMIT, GOOD = 100.0, 50.0       # ms


def measure(seconds):
    """Times (ms) of a whole step on the PC: the map from seven sensors, erg's place, the prediction."""
    w.SENSORS = walk.SIX + [walk.SEVENTH]
    wd, took = P.Person(1, 1, around=True, film=True, furniture=True), []
    finder, pictures, end = correct.Told(wd.erg, 1), [], time.perf_counter() + seconds
    while time.perf_counter() < end:
        start = time.perf_counter()
        frame = wd.sense(finder.at)
        finder.update(frame)
        pictures = (pictures + [wd.twin()[0]])[-16:]
        if len(pictures) == 16:
            W.constant_velocity(pictures[-1], pictures[-1 - W.BACK[0]], most=12)
            took.append(1000 * (time.perf_counter() - start))
        wd.t = (wd.t + P.DT) % P.LENGTH
    return sorted(took)


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
    t = measure(seconds)
    middle, high, most = t[len(t) // 2], t[int(0.99 * (len(t) - 1))], t[-1]
    print(f"{platform.system()} {platform.machine()}、Python {platform.python_version()}、{len(t)} 回")
    print(f"1 回: 中央 {middle:.1f} ミリ秒、100 回に 1 回はこれ以上 {high:.1f}、最大 {most:.1f}(許される時間 {LIMIT:.0f})")
    print("結果: " + ("よい" if high < GOOD and most < LIMIT else "遅い回がある。この 3 行を統括のセッションに渡してください" if high < LIMIT else "間に合わない。この 3 行を統括のセッションに渡してください"))


if __name__ == "__main__":
    main()
