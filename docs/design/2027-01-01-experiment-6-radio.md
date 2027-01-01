# Experiment 6: lost radio messages

Date: 2027-01-01. Status: sections 1 to 3 were written before the counted runs. Written by an AI assistant (Claude Code). Simulated.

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

With the waiting rule, 500 episodes and 117 pushes into erg's way per case. Differences against "nothing lost" with 95 % intervals:

| lost | contacts | contact, points | standing where nothing came | standing, difference | place known within 5 cm |
|---|---:|---|---:|---|---:|
| nothing | 0 | - | 3.12 s | - | 97.1 % |
| 1 % | 0 | 0.0 | 3.12 s | 0.00 s (-0.02 to +0.03) | 96.9 % |
| 5 % | 0 | 0.0 | 3.04 s | -0.08 s (-0.17 to +0.01) | 96.4 % |
| 20 % | 0 | 0.0 | 2.85 s | -0.27 s (-0.39 to -0.14) | 94.3 % |
| 5 %, 5 in a row | 0 | 0.0 | 3.24 s | +0.13 s (-0.01 to +0.26) | 94.9 % |
| 20 %, 5 in a row | 1 | +0.9 (0.0 to +2.6) | 3.23 s | +0.12 s (-0.08 to +0.31) | 87.5 % |

**R1 to R5 pass by their conditions. The test is weak**: with the rule there are so few contacts that it could hardly fail. No contact in 117 pushes still fits a true share of up to about 3 %, which is as much as the condition allows.

- With 20 % lost one by one erg stands *less*. That is not a gain: the boards notice less, so the rule holds erg back less often.
- With 20 % lost in bursts erg's place is known only 87.5 % of the time, under the 95 % asked for in experiment 5. That is the first thing to suffer.

**Without the rule**, the same episodes:

| lost | contact | against nothing lost, points | standing where nothing came | place known within 5 cm |
|---|---:|---|---:|---:|
| nothing | 6.8 % | - | 1.52 s | 98.1 % |
| 1 % | 6.0 % | -0.9 (-2.6 to 0.0) | 1.50 s | 97.9 % |
| 5 % | 4.3 % | -2.6 (-6.0 to +0.9) | 1.44 s | 97.4 % |
| 20 % | 5.1 % | -1.7 (-5.1 to +1.7) | 1.32 s | 95.4 % |
| 5 %, 5 in a row | 4.3 % | -2.6 (-6.0 to 0.0) | 1.48 s | 95.4 % |
| 20 %, 5 in a row | 4.3 % | -2.6 (-6.8 to +0.9) | 1.56 s | 88.2 % |

No case has more contacts. That all have fewer is 5 to 8 pushes out of 117 and may be chance; part of it is that erg stops when it hears nothing. **The chain bears far more loss than dyne's records show**; the first thing to suffer is erg's place, under bursts.
