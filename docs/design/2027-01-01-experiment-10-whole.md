# Experiment 10: everything together

Date: 2027-01-01. Status: written before the counted runs (section 3 is filled in after them). Written by an AI assistant (Claude Code). Simulated; nothing of it has run on a board or on the real erg.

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

To be filled in.
