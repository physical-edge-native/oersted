"""Does chain.SnModel compute what dyne computes? The measure dyne recorded in the plan (1 - relative L2 over the last eighth
of the data) against the same measure from SnModel; beside it the mean squared errors against simple answers.

    python check_model.py MODEL_DIR DATA.npy [prediction]

Written by an AI assistant (Claude Code), 2027-01-01.
"""
import sys

import numpy as np
import torch

import chain
import world as w

torch.set_num_threads(1)
m = chain.SnModel(sys.argv[1])
d = np.load(sys.argv[2], mmap_mode="r")
held = len(d) // 8
n_in = m.w1.shape[1] // 2 - 1                                  # two places and three coordinates
x = torch.tensor(np.array(d[-held:, :w.N_PATCH * n_in])).reshape(held, w.N_PATCH, n_in)
y = torch.tensor(np.array(d[-held:, w.N_PATCH * n_in:])).reshape(held, w.N_PATCH, -1)
train = torch.tensor(np.array(d[:-held:5, w.N_PATCH * n_in:])).reshape(-1, *y.shape[1:]).mean(0)
q = torch.cat([m.forward(b) for b in x.split(100)])
mine = 1 - float(((q - y).double() ** 2).sum().sqrt() / (y.double() ** 2).sum().sqrt())
theirs = float(m.plan["guarantees"]["equivalence"]["value"])
print(f"measure: dyne {theirs:.6f}, here {mine:.6f}")
assert abs(mine - theirs) < 1e-4, "SnModel does not compute what dyne computed"
mse = lambda a, b: float(((a - b) ** 2).mean())
if sys.argv[3:] == ["prediction"]:
    for name, s in (("+1 s", slice(0, 9)), ("+2 s", slice(9, 18))):
        last = x[..., :9]
        print(f"{name}: mean squared error model {mse(q[..., s], y[..., s]):.5f}, last value {mse(last, y[..., s]):.5f}, "
              f"last value as 0 or 1 {mse((last > 0.5).float(), y[..., s]):.5f}, constant {mse(train[:, s], y[..., s]):.5f}")
else:
    now, one, two, seen = (w.to_cells(x[..., k * 9:k * 9 + 9]) for k in range(4))
    plain = chain.plain_tokens(now, one, two, seen)[..., :3]
    for k, name in enumerate(("now", "+1 s", "+2 s")):
        print(f"clearance {name}: mean squared error model {mse(q[..., k].clamp(0, 1), y[..., k]):.5f}, plain computation {mse(plain[..., k], y[..., k]):.5f}, constant {mse(train[:, k], y[..., k]):.5f}")
