# Experiment 8: a corner board is switched off in the middle of a push

Date: 2027-01-01. Status: counted; sections 1 and 2 were written before the runs. Written by an AI assistant (Claude Code). Simulated.

## 1. What happens

The film is to show a board switched off while the others go on. `radio.Off`: 0.3 to 1.3 s after the person begins to push (where nothing is pushed: 1.3 to 2.3 s after the person has come) one board goes off, with its sensor and its area.

- For 1 s the other boards and the PC use the last cells they heard of that area. After that it contributes nothing, and the PC takes it for unknown: erg does not enter it.
- **Nobody takes over**: it stays so. **Taken over**: after 1.5 s another board has the area and begins with an empty map; the sensor of the board that is off stays gone. 1.5 s are assumed; a board that can do two areas in time is not shown yet (dyne#656).

Corners: erg walks along one long wall, from the area of `room2` into that of `room1`. `room0` is ahead on the same side and is not reached within an episode; `room3` and `room5` are across. The person pushes from the far side. No radio messages are lost here.

## 2. Hypotheses and pass conditions

Furniture room, film's distances, 0.10 m/s, erg a point that has to be found, seeds 161 to 164, 1000 episodes per case, against all boards on, 95 % intervals. Without the waiting rule, where contacts are frequent enough to show a difference; the same with the rule beside it.
Tried before: 20 episodes of four cases with seed 78, to see how long it takes. In them erg stood 3 s longer with `room2` off.

| | Hypothesis | Passes if |
|---|---|---|
| O1 | `room0`, `room3` or `room5` off, nobody takes over: erg goes on, safely | for each: contact at most 3 points more (upper end), standing at most 0.5 s more (upper end), place known in at least 95 % of the time |
| O2 | `room2` off (erg walks in its area), nobody takes over: erg stops, safely | contact at most 3 points more (upper end) |
| O3 | `room2` off, its area taken over: erg walks on | contact at most 3 points more (upper end), standing at most 2.5 s more (upper end) |

For the film a corner is chosen that passes O1.

## 3. Results

1000 episodes, 255 pushes into erg's way per case, **without the waiting rule**:

| off | contact | against all on, points | standing, difference | place known within 5 cm |
|---|---:|---|---|---:|
| none | 3.5 % | - | - (1.49 s) | 98.1 % |
| `room0`, either way | 3.5 % | 0.0 | 0.00 s | 98.1 % |
| `room3`, either way | 3.5 % | 0.0 | 0.00 s | 98.1 % |
| `room5`, nobody takes over | 6.3 % | **+2.7 (+0.8 to +5.1)** | -0.16 s (-0.22 to -0.10) | **83.8 %** |
| `room5`, taken over | 6.3 % | +2.7 (+0.8 to +4.7) | -0.16 s | 83.8 % |
| `room2`, nobody takes over | 4.3 % | +0.8 (0.0 to +2.0) | +3.98 s (+3.81 to +4.14) | 89.5 % |
| `room2`, taken over | 4.3 % | +0.8 (0.0 to +2.0) | +0.13 s (+0.10 to +0.15) | 93.0 % |

- **O1 passes for `room0` and `room3` and fails for `room5`.** Its sensor is the one that sees erg and the person's push best; another board taking over the area does not bring the sensor back.
- **O2 passes**: erg stops, safely. **O3 passes**: with the area taken over erg walks on.

**With the waiting rule** the same: contacts 0 of 255 with all boards on and with `room0` or `room3` off; 1 with `room2` off; 3 with `room5` off (+1.2 points, 0.0 to +2.8). Standing: at most +0.05 s (upper end) for `room0` and `room3`, +2.71 s for
`room2` with nobody taking over and +0.71 s taken over, -0.35 s for `room5`.

**For the film: `room0` or `room3`.** They do almost nothing at that moment: not one push ends differently. So the film may say that the others go on, not that the system bears the loss of any board.
All of this is with erg as a disc for the sensors; how well erg is found has to be measured again with its real shape (experiment 9).
