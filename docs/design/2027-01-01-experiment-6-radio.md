# Experiment 6: lost radio messages

Date: 2027-01-01. Status: written before the counted runs (section 4 is filled in after them). Written by an AI assistant (Claude Code). Simulated.

## 1. What is known about the radio

From dyne's records (*measured*, ESP32 boards, Wi-Fi through an access point, other rooms and other messages than the demo's):

| Record | Lost | Delay |
|---|---|---|
| 2026-11-17, clock requests of four boards, 600 s, hardly any other traffic (`measured/2026-11-17-siteA-wave2d/wave2d/tsync_rtt_oneway.csv`) | 0 of about 1,140; up to about 0.3 % would fit that too | there and back 4.2 ms (half), 5.1 ms (99 %), 5.4 ms at most |
| 2026-08, border values between two boards (`docs/research/2026-12-15-grid-split-on-the-boards.md`) | none in 2,000 exchanges | there and back 6.5 ms (half), 18 ms (95 %), about 95 ms at most |

Seven boards that send all the time, beside a person's telephone, will lose more. How much is not known; the hands-on day of 2027-01-23 measures it. So the runs go far beyond the records: up to 20 % lost, also in bursts.

## 2. What is lost, and what happens then

`sim/radio.py`. Every message of every frame (0.065 s) is lost on its own: a sensor's evidence to the owner of an area; its share of erg's place to the PC; erg's place to a board; the cells and shifts of a touching area; an area's map to the PC; the speed to erg.
The chain never waits and never sends again. A message later than one frame counts as lost; the longest delay on record (95 ms there and back) is under one frame each way.

- A board that hears nothing uses what it heard last: erg's last place, the last cells and shifts of its neighbour.
- An area of which the PC has heard nothing for 1 s is unknown, and erg does not enter it.
- erg keeps its last speed for 0.3 s, then it stops (erg's own rule).

With nothing lost, the episodes are the same as in the chain without radio, to the last digit that counts (`tests/test_radio.py`). That also confirms that 4 patches of reach and boards that only hear the areas touching theirs are enough to compute the same prediction.

## 3. Hypotheses and pass conditions

Film's distances, furniture room, 0.10 m/s, seven sensors, erg as a point that has to be found, with the waiting rule. Seeds 141 to 144, 125 episodes each, 500 per case. Each case against "nothing lost" in the same episodes, 95 % intervals.
Tried before: 20 to 30 episodes per case on seed 77, to find out how long a run takes.

| | Case | Passes if |
|---|---|---|
| R1 | 1 % lost, one by one | contact at most 3 points more (upper end), standing at most 0.3 s more (upper end) |
| R2 | 5 % lost, one by one | the same |
| R3 | 5 % lost, 5 in a row on average (0.33 s) | the same |
| R4 | 20 % lost, one by one | contact at most 3 points more (upper end); standing may grow |
| R5 | 20 % lost, 5 in a row | the same as R4 |

The same cases without the waiting rule are reported beside it, because with the rule contacts are rare. They decide nothing.

## 4. Results

To be filled in.
