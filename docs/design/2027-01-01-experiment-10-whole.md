# Experiment 10: everything together

Date: 2027-01-01. Status: counted; sections 1 and 2 were written before the runs. Written by an AI assistant (Claude Code). Simulated; nothing of it has run on a board or on the real erg.

## 1. What comes together

Each of these was tested on its own (experiments 4 to 9). Here they are in one chain, `sim/whole.py`:

- erg's walking body, seen by the sensors in its **real shape** (a zone reports it from 10 % of its rays), found with the speed it is told to walk (experiment 9);
- erg's **standing mode**: at a zero command the legs finish their step and hold (erg#254, branch `254-standing-mode` at 7295cd6, not merged, off by default there);
- the **boards' own solver** with 700 rows, 10 steps per second, neighbours' cells one step late (G11);
- **20 % of all messages lost**, one by one, each on its own (experiment 6);
- **a corner board goes off** for good in the middle of the push: `room3`, one of the two that may go off in the film (experiment 8).

The PC knows only the speed it sent, not whether it arrived. Not in it: errors and missing returns of the sensors (experiment 7, waits for the measurements of 2027-01-12), the servo's model, things that collide with each other.

## 2. Conditions

Furniture room, film's distances, 0.10 m/s. Seeds 251 to 254, 1000 episodes per case, the same for all. Reference: full computation on the PC, nothing lost, all boards on, same body and shape.
Tried before, to see that it runs and how long it takes: 16 episodes per case, seeds 241 and 242.

| | Hypothesis | Passes if, for "all at once" |
|---|---|---|
| W1 | The film's setting is safe (with the waiting rule) | the upper end of the exact 95 % interval of the contact share is at most 3 % |
| W2 | Without the rule it is no worse than the reference | contact at most 3 points more (upper end of the 95 % interval of the paired difference) |
| W3 | erg is found | within 5 cm in at least 85 % of the time and within 8 cm in at least 95 %, with the rule and without |
| W4 | erg does not fall | no fall in 2000 episodes |
| W5 | erg does not stand needlessly | with the rule at most 0.5 s longer than the reference (upper end); 100 episodes in the empty room without a stop longer than 0.5 s |

Beside it, without a condition: the boards with nothing lost; and 20 % lost, 5 in a row. **If a condition fails, the film is planned without what causes it**, and the cause is looked for in runs of their own.

## 3. Results

1000 episodes and 277 pushes into erg's way per case. Standing is counted where nothing came into the way; differences are paired, against "on the PC, nothing lost", with 95 % intervals.

| with the waiting rule (the film) | contacts | standing | against the reference | place within 5 / 8 cm | farthest off its line |
|---|---:|---:|---|---:|---:|
| on the PC, nothing lost (reference) | 0 | 2.66 s | - | 91.4 / 99.8 % | 4.1 cm |
| on the boards, nothing lost | 0 | 2.61 s | -0.05 s (-0.09 to 0.00) | 91.4 / 99.8 % | 4.1 cm |
| **all at once** | 0 | 2.43 s | -0.23 s (-0.33 to -0.13) | 94.8 / 99.9 % | 4.3 cm |
| all at once, 5 lost in a row | 0 | 3.15 s | +0.49 s (+0.33 to +0.65) | 90.5 / 98.9 % | 5.3 cm |

| without the rule | contacts | against the reference, points | standing | place within 5 / 8 cm |
|---|---:|---|---:|---:|
| on the PC, nothing lost (reference) | 2 | - | 1.34 s | 92.7 / 99.9 % |
| on the boards, nothing lost | 3 | +0.4 (0.0 to +1.1) | 1.33 s | 92.6 / 99.9 % |
| **all at once** | 3 | +0.4 (0.0 to +1.1) | 1.15 s | 95.7 / 99.9 % |

- **W1 passes**: no contact in 277 pushes; the exact upper end is 1.3 %. It does not mean never.
- **W2 passes**, but says little: the walking body touches something in only 2 or 3 of 277 pushes, so a difference between the cases can hardly show. What the boards' solver and lost messages cost is better seen in experiments 4 and 6, with erg as a point.
- **W3, W4 and W5 pass**: erg is found, no fall in 7300 episodes of all cases, no stop in the empty room (100 episodes, 0.14 s on average, at most 0.2 s, which is the start).
- With lost messages erg stands *less*. That is not a gain: the PC hears less of the person, so the rule holds erg back less often (as in experiment 6). That its place is known a little better then was not looked into; it may be because erg stops and starts less often.
- Lost in bursts is the harder case: half a second more standing, and the place known a little less well.

**What this does not show:** a real sensor, a real board, a real radio, a real erg. The errors and missing returns of the sensors are still missing here, and experiment 7 says that they matter more than lost messages.
