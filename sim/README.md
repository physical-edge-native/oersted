# The smallest whole chain, in simulation

Distance sensors, a fast occupancy layer, a prediction model, an observation model, tokens, a controller, and erg as a disc. CPU only, two
dimensions. What is simulated and what is not: [the experiment](../docs/design/2027-01-01-experiment-1.md). Written by an AI
assistant (Claude Code).

| File | What it is |
|---|---|
| `world.py` | room, moving things, sensors, evidence per cell, erg as a disc |
| `chain.py` | tokens, the models as dyne wrote them, the stand-in controller |
| `message.py` | the radio message that carries the tokens, as proposed to erg |
| `data.py` | training pairs |
| `devices.yaml`, `places.txt` (from `places.py`) | the six room devices and the patches of the floor, both in metres, for dyne |
| `check_model.py` | the measure dyne recorded, computed again here, next to simple answers |
| `run.py`, `score.py` | closed-loop episodes; table and paired intervals |

## Without any model

    pip install -r requirements.txt
    python sim/run.py none --n 100
    python sim/run.py twin-last-plain --n 100

## With the models

They are trained and split by [dyne](https://github.com/physical-edge-native/dyne), branch `spec-2026-12-27`, commit `700a3c6`. No
weights are stored here; the same data and seed give the same weights again.

    cargo build --release -p dyne-split --example convert_recorded      # in dyne
    python sim/data.py prediction pred.npy
    convert_recorded --devices sim/devices.yaml --places-file sim/places.txt --elements-file pred.txt --data pred.npy \
        --neighbors coupling --halo 2 --metric-threshold none --max-steps 1500 -o pred/
    python sim/check_model.py pred pred.npy prediction
    python sim/data.py observation obs.npy pred
    convert_recorded ... --elements-file obs.txt --data obs.npy ... -o obs/
    python sim/run.py twin-model-model --pred pred --obs obs --out results/twin-model-model-1.npz
    python sim/score.py results
