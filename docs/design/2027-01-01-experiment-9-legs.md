# Experiment 9: erg as the distance sensors see it

Date: 2027-01-01. Status: trials only; the closed loop and the pass conditions come next. Written by an AI assistant (Claude Code). Simulated.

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
