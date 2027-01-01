# Experiment 9: erg as the distance sensors see it

Date: 2027-01-01. Status: counted; sections 1 to 3 were written before the runs. Written by an AI assistant (Claude Code). Simulated.

## 1. The question

In experiments 1 to 8 the simulated sensors saw erg as a disc of 18 cm radius. The real erg is a torso of 13 x 10 cm with four thin legs. `sim/looks.py` casts rays from every sensor (7 sensors, 8 x 8 zones, 6 x 6 rays per zone) against the collision shapes of erg's
model in MuJoCo while it walks. A zone reports erg if at least a given share of its rays meets it. **How large that share has to be for the real sensor is not known**, so three values were tried.

## 2. Trials: the way of finding erg does not carry over from the disc

*Before the rays were made denser* (3 x 3 per zone, 4 episodes in an empty room) the method of experiments 4 and 5, which fits a circle to the readings, knew erg's place within 5 cm in at most 55 % of the time, for the best radius; on the disc it was 98 %.
The readings lie 5 to 20 cm from erg's middle, depending on which leg or which part of the torso a zone meets. About five of the 56 zones see erg at a time.

**So the 96 to 99 % of experiments 4 and 5 hold for a disc and not for erg.** That the global model helps (G4) was measured with the disc and has to be measured again.

Another way, chosen on the recordings of 24 episodes (furniture room, seeds 82 and 83): every reading says "erg's middle is 7.5 cm behind this point"; that is taken as sure along the ray and as unsure across it, as a zone is wide. The global model adds up these
statements from all boards (5 numbers per board instead of 3). And it knows **how fast erg was told to walk**, since the PC itself gives the command: erg's place moves on at 0.88 of it, and the readings only correct that slowly.

| a zone reports erg if this share of its rays meets it | readings alone, best of 30 settings | with the commanded speed, best of 30 settings | the same, within 8 cm |
|---:|---:|---:|---:|
| 3 % | 58.5 % | 92.0 % | 100 % |
| 10 % | 46.3 % | 91.0 % | 100 % |
| 25 % | 39.8 % | 91.8 % | 100 % |

These are the best settings on the same episodes on which they were chosen, so they are too good to be expected again.

**If erg really walks at another speed than assumed** (one setting for all: 7.5 cm, 20 cm band, gains 0.03 and 0.0005), within 5 / 8 cm:

| share | 0.70 | 0.80 | 0.88 | 0.96 | 1.06 |
|---:|---:|---:|---:|---:|---:|
| 3 % | 54 / 94 | 80 / 100 | 92 / 100 | 100 / 100 | 100 / 100 |
| 10 % | 49 / 97 | 67 / 100 | 85 / 100 | 99 / 100 | 100 / 100 |
| 25 % | 81 / 95 | 87 / 100 | 92 / 100 | 99 / 100 | 70 / 100 |

0.96 is the better assumption (0.88 had counted the start in). Between 0.88 and 0.96 of the commanded speed the place stays within 5 cm in at least 85 % of the time and within 8 cm always; if erg walks a quarter slower than assumed, that is lost.
The real erg's speed is not known. It has to be measured before filming, and the setting made from it.

**A light tube of paper on erg's back** (5 cm radius, 10 cm high; or 6 and 15 cm) as a target for the sensors was tried too: 91.4 to 93.1 %. It gains next to nothing once the commanded speed is used, so erg stays as it is.

## 3. Hypotheses and pass conditions

`correct.Told`: the statements above, and erg's place moved on with the speed it was told, forward and to the side. In the closed loop (56 episodes, seeds 85 to 87) the sideways command had to be used too: erg is steered by the place found, and without it the place was known only
77 to 96 % of the time. Assumed there: erg walks 0.88, 0.96 or 1.04 of what it is told; known 74 to 82, 91 to 96 and 94 to 98 %. **Set to 1.0.** The place found lies 1.5 cm too near to the far wall in all of them; left as it is.

erg's walking body, seven sensors, 0.10 m/s, film's distances. Seeds 171 to 174.

| | Hypothesis | Passes if |
|---|---|---|
| L1 | erg's real shape is found | place known within 5 cm in at least 90 % of the time and within 8 cm in at least 98 %, furniture room, 500 episodes, a zone reports erg from 10 % of its rays; the same for 3 % and 25 %, 200 episodes each |
| L2 | The global model helps (G4 again) | at least 10 points more of the time within 5 cm than with the own and the neighbours' statements; all are told erg's speed; 200 episodes of walking |
| L3 | erg does not stand for itself | empty room, 100 episodes: no stop |
| L4 | It is as safe as with the disc | contact against the same episodes with the disc at most 3 points more (upper end), without the waiting rule, 500 episodes |

With a wrong assumption (0.8), and with the waiting rule, the figures are reported beside it. **Until real figures exist, the share of rays and erg's speed are assumptions.** 8 cm is allowed because the real shape reaches 3 to 4 cm less far than the disc that is left out of the map.

## 4. Results

Furniture room, without the waiting rule unless said otherwise. erg's place known within 5 and 8 cm, in the closed loop:

| case | episodes | within 5 cm | within 8 cm | contact | standing against the disc |
|---|---:|---:|---:|---:|---|
| a disc, method of experiment 5 | 500 | 96.8 % | - | 1 of 113 | - |
| **real shape, seen from 10 % of a zone's rays** | 500 | 96.0 % | 99.6 % | 1 of 113 | 0.00 s (-0.03 to +0.03) |
| from 3 % | 200 | 96.8 % | 99.6 % | 0 of 58 | +0.01 s |
| from 25 % | 200 | **85.7 %** | 99.6 % | 0 of 58 | +0.09 s (+0.04 to +0.14) |
| 10 %, erg wrongly thought to walk at 0.8 of its command | 200 | **58.5 %** | 98.6 % | 0 of 58 | -0.09 s |
| 10 %, with the waiting rule | 500 | 93.2 % | 99.3 % | 0 of 113 | -0.09 s (-0.21 to +0.01) |

- **L1 fails at 25 %** (85.7 % where 90 % were asked for) and passes at 3 and 10 %. Within 8 cm it passes for all three.
- **L2 passes**: with the global model 98.4 %, with the own and the neighbours' statements 82.6 %, alone 51.9 %: **+15.8 points** (+14.1 to +17.6), 200 episodes, all told erg's speed. So the global model helps with erg's real shape too, less than with the
  disc (+50), because knowing the speed already does much. One computer with all readings could do the same sum.
- **L3 passes**: no stop in 100 episodes in the empty room. No fall anywhere.
- **L4 passes**, 0.0 points (0.0 to 0.0), but says little: the walking body has one contact in 113 pushes, too few to show a difference.

**What follows.** The method may be used. Two things have to be measured on the real erg: how well the sensors see its legs (one printed leg in front of a sensor is enough for a first answer), and how fast it walks for a given command.
