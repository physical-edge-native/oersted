# Experiment 5: erg's walking body in the chain

Date: 2027-01-01. Status: counted; sections 1 and 2 were written before the runs. Written by an AI assistant (Claude Code).

Until now erg was a point in the simulation: it followed its command exactly and the devices knew where it was. Here erg's own base controller walks in MuJoCo (physical-edge-native/erg at 3d7c867), and the devices have to find it.
This is version B of the demo (`2027-01-01-demo.md`) without real sensors.

## 1. The chain

Every 0.065 s:

1. seven simulated sensors see the room, the person, the thing, and erg as a disc of 18 cm radius at the place of its torso;
2. the global model adds up what they see of erg and returns its place (`correct.Finder`, the same as `device/find_erg.c`);
3. the devices' map leaves erg out at that place; constant velocity, at most 1.2 m, says where things will be;
4. forward speed 0.10 m/s or 0, by the rule and the prediction, 0.1 s old as before. It is decided from erg's place **as found**, never from the true one;
5. a steering step keeps erg on its line: sideways at most 0.05 m/s from the place found, turning at most 0.3 rad/s from erg's gyroscope, whose heading drifts by up to 0.1 degrees per second (assumed);
6. erg's four leg controllers take that command, 50 times a second; they know nothing of the room.

Not in it: the radio and its losses, the servo's model, erg's legs as the sensors see them, pushes against erg (a contact is counted from the disc, and nothing happens to the body).

**Place of the seventh sensor.** Experiment 4 had it at (0.35, 0.70) m, looking straight along erg's line. In the first trial here erg then stood 5 s and more in the furniture room: a zone is 20 cm wide at 2 m, so the piece of furniture beside
the way was put into the way. Tried before counting (furniture room, seeds 74 and 76, without the rule, 120 and 200 episodes):

| place, direction | standing where nothing came | erg known within 5 cm |
|---|---:|---:|
| no seventh | 1.40 s | 93.1 % |
| (0.35, 0.70), straight | 5.15 s | 99.0 % |
| **(0.35, 1.35), straight** | 1.32 s | 98.3 % |
| (0.35, 1.35), turned 15 degrees towards erg's line | 5.42 s (80 episodes) | 90.4 % |
| (0.35, 1.00), straight | not tried | 94.6 % |
| (0.35, 1.00), turned 8 degrees | not tried | 99.1 % |

It stands at **(0.35, 1.35)**, as in experiment 3. Experiment 4's comparison of ways to find erg (G4) stays as counted, with the sensor at 0.70; B2 below counts the new place.

## 2. Hypotheses and pass conditions

Three forms of erg in the same episodes: a point whose place is known, a point that is found, a walking body that is found. Film's distances, with the rule, 0.10 m/s, furniture room and open room, seeds 121 to 124, 1000 episodes per room.
Tried before this was written: 3 episodes of walking alone, 40 in an empty room (seed 74: no stop, no fall, place known 99.7 % of the time, 2.5 cm off the line on average at most), and 60 in each room
(seed 74, seventh sensor still at 0.70: no fall, no contact in 11 pushes each, place known 98 % of the time).

| | Hypothesis | Passes if |
|---|---|---|
| B1 | erg does not fall | no fall in 2000 episodes |
| B2 | the devices find a walking erg | its place known within 5 cm in at least 95 % of the time, in both rooms |
| B3 | it keeps its line | at most 5 cm off in at least 95 % of the episodes |
| B4 | it is as safe as the point | contacts of the body minus those of the point whose place is known: upper end of the 95 % interval at most 3 points |
| B5 | it does not stand for itself | empty room, 200 episodes, seed 125: no stop |

The body walks about 12 % slower than commanded (0.94 m against 1.07 m in the empty room). That alone changes when it meets a thing; the comparison includes it.

## 3. Results

Simulated, seeds 121 to 124, 1000 episodes and 247 pushes into erg's way per room.

| | furniture room: contact / standing / way | open room: contact / standing / way | place known within 5 cm, furniture / open |
|---|---:|---:|---:|
| a point, place known | 0.4 % / 3.22 s / 0.72 m | 0.0 % / 1.40 s / 0.92 m | - |
| a point, found | 0.4 % / 3.19 s / 0.73 m | 0.0 % / 1.38 s / 0.92 m | 97.6 / 98.1 % |
| **a walking body, found** | 0.0 % / 2.92 s / 0.68 m | 0.0 % / 1.17 s / 0.84 m | 96.1 / 96.6 % |

- **B1 passes**: no fall in 2000 episodes.
- **B2 passes**: 96.1 and 96.6 %, at least 95.6 % on every seed. In 4.4 and 2.6 % of the episodes it was under 80 %.
  **This holds for a disc of 18 cm radius in the place of erg, not for erg's real shape (experiment 9).**
- **B3 passes**: at most 5 cm off its line in 96.9 and 98.8 % of the episodes, never more than 6.2 cm.
- **B4 passes**: -0.4 points (-1.2 to 0.0) and 0.0 points. None of 247 pushes per room does not mean never: up to about 1.2 % would still be likely to show none (95 %).
- **B5 passes**: no stop in 200 episodes in the empty room (only the 0.13 s in which it starts to walk).

The body stands less than the point (0.24 to 0.30 s), probably because it walks slower and comes later to where things happen. In this scene the contacts are so few, with the rule, that it cannot tell good predictions from bad ones; experiments 3 and 4 do that without the rule.
What this shows is that erg's real walking and being found by the sensors do not break the chain.

## 4. How often the boards compute

The demo does not wait for late messages, so its plan is made with `dyne partition --mode realtime`. At 15.4 steps/s a board could not take over a second area when a board is lost (0.093 s per step by the estimated count of operations, against 0.065 s; found by the
session that works on dyne). **The boards therefore compute 10 steps per second.** ~~Then dyne has a plan for each of the 8 possible losses.~~ (**rests on the 0.093 s**, which are wrong, see below) Predicting every 0.1 s is enough (T1), and erg is found as well as before (98.5 and 98.6 %, 200 episodes each, seed 76). **Correction, 2027-01-01:** the 0.093 s rest
on a count of operations and are far too low: the boards' session estimates about 1.4 s per step for the full search of shifts (dyne#656, no board ran it). 10 steps per second need the short search of experiment 4, G8. Whether a board can then
also take over a second area is open again. Not done yet:
the whole closed loop at 10 steps/s, and the time of a step on a real board. Traffic, computed: 50.4 kB/s divided, 8.6 kB/s gathered on one device.


## 5. A film of one episode

`sim/film.py` draws one episode in real time: the room with erg's walking body, and beside it what the boards know. Every picture says that it is a simulation. Seed 132, episode 46, was **picked** because erg touches the chair in it without prediction and
without the rule, and not with them. On seeds 130 to 133 (60 episodes each, walking body, furniture room) that version touched something in 6 of 67 pushes into erg's way, the full one in 0 of 67. In the pictures things can pass through each other
(the chair and the piece of furniture): the simulation does not let them collide.
"""
