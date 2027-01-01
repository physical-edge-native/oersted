# Experiment 5: erg's walking body in the chain

Date: 2027-01-01. Status: written before the counted runs (section 3 is filled in after them). Written by an AI assistant (Claude Code).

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

To be filled in.
