# Experiment 7: what the distance sensors do not see, and their errors

Date: 2027-01-01. Status: trials only, nothing counted yet; hypotheses follow before the counted runs. Written by an AI assistant (Claude Code). Simulated unless said otherwise.

## 1. What is known about the sensor

- **Data sheet** (VL53L5CX, DS13754): **from search results with garbled tables, not read in the document**, until the hands-on day of 2027-01-12 has measured it: 90 % of the readings come back up to these distances. 15 readings per second, white target (88 %), middle zones: 3.5 m in
  the dark, 1.1 m at 5,000 lux. Dark target (17 %), from the table for 30 per second: 2.4 m in the dark, 1.0 m at 5,000 lux. Error at long distances about 5 % in the dark, 8 to 11 % at 5,000 lux.
- **Measured** (biot, `measured/2026-10-11-vl53l5cx/`, 450 frames, a wall 0.9 m away): 99.8 % of the readings valid; from frame to frame 5 to 10 mm in the zones where nothing moved, under 1 % of the distance.
- Not known: how far this project's sensors see trousers and cardboard in the room of the film. The recording of 2027-01-12 shows it.

Until now every simulated reading came back up to 3.5 m, with 2 cm of noise and no lasting error.

## 2. Trials

- **A zone from which nothing came back must not count as free.** The code for the boards (`device/occupancy.c`) does count it as free up to 3.5 m. With dark trousers that declares the place where a person stands free. `world.Eyes` has both ways, so that they can be compared. *Mended since (issue #11):* a column from which nothing came back leaves no free cells, and one that sees only the
  floor or something high is free only as far as it saw.
- **Lasting errors are worse than missing returns.** With a lasting error of up to 5 % in every zone, drawn on its own, erg's place was known within 5 cm in only 69 % of the time, also in the empty room: at 3 m such an error is 15 cm. Seed 79, 120 episodes, furniture room:

| largest lasting error | all readings count the same, 10 cm band (as now) | weight 1 / distance, 15 cm band |
|---:|---:|---:|
| 0 % | 98.1 % | 98.4 % |
| 1 % | 97.1 % | 98.3 % |
| 2 % | 92.2 % | 97.3 % |
| 5 % | 64.9 % | 77.9 % |

So two things are needed: near readings count more, **and the sensors have to be calibrated to 2 % when they are set up**, for instance against the walls of the empty room, whose distances are measured with a tape.
