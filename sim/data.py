"""Training pairs from the simulator, as dyne reads them (one row per sample: inputs, then outputs; .npy, f32).

    python data.py prediction OUT.npy            cells now, 0.5 s and 1 s ago -> cells at +1 s and +2 s
    python data.py observation OUT.npy PRED_DIR  cells now, predicted +1 s and +2 s, seen -> clearance now, +1 s, +2 s
    python data.py observation OUT.npy           the same with the last value in place of the prediction

Rows are grouped by episode, so the last eighth, which dyne sets aside, comes from other episodes than the rest. Seeds 1000 and
up; the evaluation uses seeds below 1000. Written by an AI assistant (Claude Code), 2027-01-01.
"""
import sys

import numpy as np
import torch

import chain
import world as w

EPISODES, TIMES, SEED = 500, 8, 1000


def main(kind, out, pred=None):
    torch.set_num_threads(1)
    wd = w.World(EPISODES, SEED + (kind == "observation"))
    g = torch.Generator().manual_seed(SEED + 7)
    model = chain.SnModel(pred) if pred else None
    frames, rows, cmd = [], [], torch.zeros(EPISODES, 3)
    for k in range(20 + 50 * TIMES):
        wd.sense()
        now, seen = wd.twin()
        frames = (frames + [now])[-11:]
        if k % 20 == 0:                                  # erg wanders, so that it is in other places than on its way
            cmd = (torch.rand(EPISODES, 3, generator=g) - torch.tensor([0.0, 0.5, 0.5])) * torch.tensor([0.15, 0.1, 0.6])
        if k >= 20 and (k - 20) % 50 == 0:
            past = torch.cat([w.to_patches(frames[i]) for i in (-1, -6, -11)], -1)
            true = [wd.occupied(wd.t + h) for h in (0.0, 1.0, 2.0)]
            if kind == "prediction":
                x, y = past, torch.cat([w.to_patches(true[1]), w.to_patches(true[2])], -1)
            else:
                p9 = w.to_patches(now)
                x = torch.cat([p9, model.forward(past) if model else torch.cat([p9, p9], -1), w.to_patches(seen)], -1)
                y = torch.stack([chain.clearance(o) for o in true], -1)
            rows.append(torch.cat([x.reshape(EPISODES, -1), y.reshape(EPISODES, -1)], 1))
        wd.move(cmd)
    all_ = torch.stack(rows, 1).reshape(EPISODES * TIMES, -1).numpy().astype(np.float32)
    np.save(out, all_)
    n_in = x.shape[-1]
    open(out.replace(".npy", ".txt"), "w").write(f"input places 0 {w.N_PATCH} {n_in}\noutput places 0 {w.N_PATCH} {y.shape[-1]}\n")
    print(out, all_.shape)


main(*sys.argv[1:])
