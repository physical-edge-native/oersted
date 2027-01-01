# Experiment 3: how often, how old, how far ahead

Date: 2027-01-01. Issue: #1. Written by an AI assistant (Claude Code). Sections 1 to 3 answer from figures that exist, before any training.
Section 4 states the experiment; **nothing of it has been run**. Each figure says whether it is *measured*, a *simulation* or an *estimate*.

**The question.** Can the prediction run every 0.1 s, and is that enough to tell, from a person's preparation and the start of a
movement, that erg's path will be blocked?

**Short answer.**

- 0.1 s is enough. Going from 0.1 s to 0.05 s makes the data 0.05 s younger at worst, and erg walks less than 1 cm in that time. The
  sensor itself gives a new frame only every 0.065 s.
- On a PC the two models need under 1 ms. On the ESP32 boards, the models trained so far are far too large: about 1 to 3 s per step
  for each (estimate). Models about 20 times smaller would fit into 0.2 s, not into 0.1 s.
- What decides is the time of warning. erg needs to know about **1.6 s before** it would reach the blocked place. A box pushed at
  0.3 m/s gives that from its first movement if it starts half a metre or more away; one pushed at 1 m/s does not inside a room.
- These sensors cannot see an intention. At best they see "a person stands at this box, perhaps bent". So erg has to treat the space in
  front of such a box as possibly blocked **before** anything moves.

## 1. Time and distance erg needs

*Simulation* (erg's MuJoCo model and base controller, erg main, 5 seeds with and without its servo model, from 0.15 m/s, no fall in 40 runs):

| Action | Result |
|---|---|
| Stop, command falling by 0.2 m/s per second as erg's command path does | 8.4 cm on average, **10.7 cm at most**; still after about 2 s |
| Stop, command to zero at once | 3.2 cm on average, 5.8 cm at most |
| Step aside at 0.05 m/s | 4 cm after 1 s, 9 cm after 2 s, 19 cm after 4 s |

- **Stepping aside does not avoid a moved box.** To clear half a box of 40 cm and its own half width erg needs about 38 cm, or 8 s. erg
  can stop in time, and then go around.
- **erg cannot hurry through.** Crossing the track of a 40 cm box takes (0.40 + 0.36) / 0.15 = 5 s, longer than any horizon tested here.
- **A standing erg is still hit by a box pushed onto it.** The chain keeps erg out of a box's way; it cannot protect erg from a person who does not
  look. The film's rules for the person cover that.

## 2. Age of the data when erg acts

| Part | Typical | At worst | Kind |
|---|---:|---:|---|
| waiting for the next sensor frame, 8 x 8 zones | 33 ms | 65 ms | *measured* rate 15.4 per second (biot, `measured/2026-10-11-vl53l5cx`) |
| reading the frame out (1,360 bytes at 400 kHz) | 31 ms | 31 ms | *estimate* |
| waiting for the next step, period P | P/2 | P | |
| evidence from the boards to the PC | 2 ms | 9 ms | half of *measured* round trips over the access point: about 4 ms; 18 ms at the 95th percentile (dyne) |
| both models on the PC | 1 ms | 1 ms | *measured* on one core of a 2.1 GHz server, 0.36 + 0.40 ms |
| tokens to erg | 2 ms | 9 ms | as above, erg's radio not yet measured |
| waiting for erg's control step | 10 ms | 20 ms | erg's period |

The warning erg needs before it would reach the blocked place = age at worst + 0.71 s (10.7 cm of stopping at 0.15 m/s) + 0.67 s
(10 cm of distance kept).

| Period P | Age, typical | Age at worst | erg walks meanwhile | a box at 1 m/s moves meanwhile | **Warning needed** |
|---:|---:|---:|---:|---:|---:|
| 0.05 s | 0.10 s | 0.19 s | 2.8 cm | 19 cm | 1.57 s |
| **0.1 s** | 0.13 s | 0.24 s | 3.5 cm | 24 cm | **1.62 s** |
| 0.2 s | 0.18 s | 0.34 s | 5.0 cm | 34 cm | 1.72 s |
| 0.4 s | 0.28 s | 0.54 s | 8.0 cm | 54 cm | 1.92 s |
| 0.2 s, small models on the boards (*estimate*) | 0.28 s | 0.45 s | 6.7 cm | 45 cm | 1.83 s |

The period is a small part of the sum; stopping and the distance kept are most of it. So the horizon has to reach about **2 s**. A
longer one is of use only if the prediction is right that far ahead, which the experiment measures.

**From the first movement alone**, a box at distance d from erg's path arrives after d / speed:

| Speed of the box | Must start at least this far from the path to leave 1.62 s |
|---:|---:|
| 0.3 m/s | 0.5 m |
| 0.5 m/s | 0.8 m |
| 1.0 m/s | 1.6 m |

## 3. Can the boards compute and send it in time?

Operations and bytes are counted from dyne's plans (one multiplication with its addition = 1 operation). The speed of the ESP32 is
an **estimate**: dyne estimates 40 to 45 ms for erg's leg policy of 5,904 weights in the present interpreter with its faster way of reading weights, and
about 15 ms in the faster interpreter if the ratio seen on a PC holds (dyne `docs/STATUS.md`). That is 7.2 and 2.5 microseconds per
operation. Compiling ahead of time does not work on this chip yet (dyne `docs/research/2026-12-10-aot-on-the-pc.md`).

| Model, per step | Operations, busiest board | ESP32, faster / present interpreter | Bytes between boards | Radio messages of up to 250 bytes | Time on air at 2 ms each |
|---|---:|---:|---:|---:|---:|
| Prediction, reach 1 (trained) | 354,000 | 0.9 / 2.5 s | 8,424 | 44 | 88 ms |
| Observation, reach 1 (trained) | 428,000 | 1.1 / 3.1 s | 10,944 | 59 | 118 ms |
| Prediction, reach 2 (trained) | 828,000 | 2.1 / 6.0 s | 18,144 | 85 | 170 ms |
| Small prediction: 3 numbers in, 2 out per patch, width 8 (not trained) | about 15,000 | 0.04 / 0.11 s | about 190 | 6, broadcast | 12 ms or less |
| Small observation: 5 in, 3 out, width 8 (not trained) | about 20,000 | 0.05 / 0.14 s | about 300 | 6, broadcast | 12 ms or less |

- **0.1 s on the boards: no.** Not with any of these, and for the trained ones neither computing nor radio fits.
- **0.2 s on the boards: possible** with the two small models in the faster interpreter (about 0.09 s of computing), if the estimate holds
  and if so small a model still does the task. Both are open.
- **0.1 s on the PC: yes**, with a wide margin; the boards then send only the evidence of their cells, one message each.
- The speed is measured on hands-on day 2. A solver in the firmware's own language instead of WebAssembly would be faster; that is a question to dyne.

**Plan:** the film runs at 0.1 s with the models on the PC unless the small models pass section 4 and day 2 confirms their time. The small
models are trained in any case, as running on the boards is the aim. The film says which computer did what.

## 4. The experiment

**What the sensors can see.** A sensor stands 10 cm above the floor and looks level; its 8 rows cover 45 degrees upwards and downwards together. At 1 m it sees up to 0.5 m,
at 2 m up to 0.9 m, at 3 m up to 1.3 m; one zone is 10, 21 and 31 cm wide there (geometry). So it sees legs, boxes, and a body that bends down 2 m away; not
hands, grip or gaze. **Before the first movement the sensors can tell that a person stands at a box and perhaps that they bend, not that they
will move it.** Whether bending can be told from standing is measured with the recordings of day 1.

**Scene.** A person (two legs at the sensors' height, and a body above) walks up to a box (40 x 30 cm) or a chair (four thin legs), stops, bends, and

- *moves it* (half of the episodes): pushes or carries it across erg's path at 0.3 to 1.0 m/s, starting 0.5 to 3 s after arriving;
- *does not move it* (the other half): walks past, or stops, bends, touches it and leaves.

Arrival times, places and directions are random; approach, stopping and bending are drawn from the **same** distributions in both halves, so that
a model cannot tell them apart by how the simulation was written. That also means: any success before the first movement would be a fault of the
simulation, not foresight, and is checked as such.

**Blocked** means: a thing will be within erg's corridor (36 cm wide, plus 10 cm on each side) at the place where erg will be, at 0.15 m/s, within the horizon. **Missed**: no
alarm by the warning time of section 2. **False alarm**: erg is told "blocked" for more than 0.5 s in an episode in which its corridor stays free.

| | Values |
|---|---|
| Period | 0.05, 0.1, 0.2, 0.4 s, with the ages of section 2 |
| Horizon | 0.5, 1, 1.5, 2, 3 s |
| Methods | last value; constant velocity (the shift that best fits the last 0.5 s, per thing); the model; the model with one more input per patch: how long a person has stood within reach of the thing there |
| Added rule | "space in front of a box at which a person stands is possibly blocked", with each method and alone |

1000 episodes per cell, other seeds than in training, the alarm threshold of every method set on training data to at most 20 % false alarms.

| | Hypothesis | Passes if |
|---|---|---|
| T1 | 0.1 s is enough | missed blocks at 0.1 s at most 2 points above 0.05 s (upper end of the 95 % interval, paired) |
| T2 | 0.2 s is bearable for the boards | at most 5 points above 0.1 s |
| T3 | The model warns earlier than constant velocity | fewer missed blocks at equal false alarms, interval below 0 |
| T4 | The person's approach helps | fewer missed blocks than the model without it, interval below 0 |
| T5 | No method foresees the movement | before the first movement, alarms are as frequent in both halves (difference within 3 points); if not, the simulation is at fault |
| T6 | The rule is needed for fast pushes | at 0.7 to 1.0 m/s every method without the rule misses more than half |
| T7 | The chain with the rule keeps erg safe | collisions at most 5 %, and erg still reaches its mark in at least 70 % of the episodes |

**The cost of the rule** is reported beside T7: how often, and for how long, erg stops or goes around although nothing would have blocked its path.

**Settled while building it, before any counted run** (seeds 7, 801 and 802 only): the rule has no threshold, so the limit of 20 % false alarms is not
applied to it; its false alarms are reported as its cost. The person stands where the sensors look, not behind them. Bending is not simulated,
because it happens in both halves alike and could tell nothing. In about 80 % of the movements the way is blocked less than 1.38 s (erg's stop and the
distance kept) after the first movement: **for those no method that waits for a movement can be in time**, however good it is.

## 4b. What the scene allows, and milder rules

**Conditions of the scene, not a merit of any model** (`sim/scene_table.py`, geometry only; a 40 x 30 cm box pushed straight across erg's way; erg reacts 0.24 s
after the first movement as if everything were seen perfectly; stopping distances from erg's MuJoCo model: at most 10.7 cm from 0.15 m/s, 4.9 cm from 0.10, 1.6 cm
from 0.05).

Time from the first movement until the box is 10 cm from erg's side, if erg is in its track:

| box starts at | 0.3 m/s | 0.5 m/s | 1.0 m/s |
|---|---:|---:|---:|
| 0.5 m | 0.7 s | 0.4 s | 0.2 s |
| 1.0 m | 2.4 s | 1.4 s | 0.7 s |
| 1.5 m | 4.1 s | 2.4 s | 1.2 s |

Contact, in % of the places erg can be in when the movement starts (its edge 0 to 0.6 m before the track, or inside it):

| box starts at | pushed at | not yet in the track, walks on | stops, from 0.15 m/s | from 0.10 m/s | from 0.05 m/s | already in the track, walks on |
|---|---:|---:|---:|---:|---:|---:|
| 0.5 m | 0.3 m/s | 70 % | 24 % | 12 % | 5 % | 70 % |
| 0.5 m | 1.0 m/s | 20 % | 17 % | 11 % | 5 % | 90 % |
| 1.0 m | 0.3 m/s | 100 % | 24 % | 12 % | 5 % | 37 % |
| 1.0 m | 0.5 m/s | 66 % | 24 % | 12 % | 5 % | 62 % |
| 1.5 m | 0.3 m/s | 100 % | 24 % | 12 % | 5 % | 4 % |
| 1.5 m | 0.5 m/s | 91 % | 24 % | 12 % | 5 % | 42 % |

- **Outside the track erg is safe if it keeps 15 cm from it**: whatever the speed of the push, it stops in time. All contacts of the columns "stops" are places nearer than that.
- **Inside the track nothing helps but not being there.** Crossing takes 5 s. So the useful rule is not "stop near a person at a thing" but
  "**do not enter the track of a thing at which a person stands**".

**Closed loop** (`sim/walk.py`): erg walks on a line, slows or stops, with what the simulated sensors see, 0.26 s old. The person stands behind the thing (half of
the episodes) or beside it, and pushes away from themselves, so that only some pushes come into erg's way. Policies: walks on; stops for what is in
its way (from 0.15, 0.10, 0.05 m/s); in addition the rule with 15 or 30 cm kept, the rule only if the person is behind the thing as seen from erg's way, and slowing
down to 0.05 m/s in place of waiting. The same with the distances proposed for the film: things start 1 m or more from erg's way and are
pushed at 0.3 to 0.5 m/s. 1000 episodes each (seeds 61 to 64). Measures: contact among the pushes into the way; seconds stood in episodes in which nothing came.

Expected before the counted runs (after 100 episodes with seed 802): E1 the rule lowers contacts against stopping alone (interval below 0); E2 the rule "only
behind" costs less standing than the full rule, at no more than 5 points more contacts; E3 slower walking lowers contacts more than the rule does, because the
sensors often do not see a person behind a box; E4 with the film's distances, stopping with the rule has contacts in at most 5 % of the pushes into the way.

**Added after the first counted runs were seen** (things from 0.5 m, level sensors), on **new seeds** (65 to 68 at first, 81 to 84 after the correction below), with the film's distances as well: the rule, and the rule "only
behind", at 0.10 m/s, chosen because the rule and slow walking each halved the contacts. And the comparison the demo is about: stopping at 0.15 and at 0.10 m/s, the rule at both speeds and
"only behind" at 0.10 m/s, **each without a prediction, with constant velocity, and with the trained model**. With a prediction erg also stops if something is predicted to
be within 10 cm of where it will be in 0.5, 1, 1.5 or 2 s. ~~Thresholds from seed 71 (250 episodes, 69 pushes into the way, 0.10 m/s without the rule; contact / standing): no prediction 18.8 % /~~
~~1.8 s; model at 0.1, 0.15, 0.2, 0.3, 0.4: 15.9 / 2.1, 15.9 / 2.0, 17.4 / 1.9, 18.8 / 1.8, 18.8 / 1.8; constant velocity at 0.5: 15.9 / 2.5. Set to 0.15 for the model and 0.5 for constant~~
~~velocity.~~ **Withdrawn**, see below.
Hypothesis E6: with the best rule, the model lowers the contacts (interval below 0). Expected, before and after the correction: it does **not**.

**First counted runs withdrawn** (2027-01-01). Two faults in the simulation and the scoring, both found when results looked wrong:

- *erg stopped for itself.* A near sensor's reading of erg's own edge left an occupied cell 29 cm from erg's middle, just outside the 28 cm blanked out. At the start of
  about 15 % of the episodes erg was blocked though nothing was there; with the film's distances it walked 0.24 m and had no contacts because it stood still. Readings that erg
  explains now leave no occupied cell. The price: a real thing nearer to erg than about 5 cm plus half a zone's width is taken for erg by that sensor.
- *Every method was scored with today's map mixed in*, which drowned the predictions: three different models got the same figures to the last digit.

Withdrawn: the closed loop with seeds 61 to 64 (both distances) and the open loop with seeds 41 to 44 and 51 to 54. The models are trained again on data of the corrected
twin. Everything is counted again on new seeds: closed loop 81 to 84, open loop 91 to 94 for the thresholds and 95 to 98 for the test. Hypotheses and pass conditions stay;
E1 to E5 were written after 100 episodes of the faulty simulation, so they are guesses from wrong figures, kept as they are. Thresholds of the
predictions are set again on seed 71. Tests now cover the faults.

Three checks were added before counting again, and all pass: (1) in an empty room erg walks through without a stop, in both scenes, with and without the rule; (2) fed with the
true state in place of the sensors, the sensor path gives the same episodes as `true-last`, exactly; (3) with the true state erg stands only for what is in its way. The third
found one more flaw: a cell counted as in the way up to 33 cm from erg's middle, half a cell more than the 10 cm beside it that were meant, so that erg waited for good for some things
12 cm beside it. It is 28 cm now.

Thresholds, seed 71 with the corrected simulation and the retrained models (contact / standing where nothing came, 69 pushes into the way): no prediction 21.7 % / 0.45 s; model
at 0.03, 0.05, 0.07, 0.1: 17.4 / 1.44, 18.8 / 1.01, 20.3 / 0.74, 21.7 / 0.48, and above 0.1 as without a prediction; constant velocity at 0.3, 0.5: 18.8 / 0.50, 20.3 / 0.48 (at 0.2 erg never walks:
that is the value of a cell nobody has seen). Set to 0.05 for the model and 0.3 for constant velocity. On this seed the model is no better than constant velocity.

**How well erg's position has to be known for this** (empty room, 200 episodes per value; share in which erg stops for its own body, old scene / film's distances): 2 cm 0 / 0 %, 5 cm 0 / 0 %,
8 cm 36 / 20 %, 10 cm 58 / 32 %, 15 cm 80 / 64 %. So **within 5 cm**.

**Other places for the sensors**, with the seven at hand: every second one at 50 cm, all at 50 cm, a seventh on the short wall looking along erg's way, and both. A sensor
at 50 cm sees a person's body over a box of 30 cm, and the box itself from 0.5 m on. ~~On 120 episodes with seed 7 the person at a box was seen in 69 % of the time with all sensors
level, 83 % with every second one or all raised, 95 % with the seventh; with nobody near, the detector fired in 21, 17, 14 and 40 % of the time.~~ **Withdrawn**: erg's own ghost was in
these readings too. Same runs as above
for "stops" and for the rule (seeds 81 to 84). Expected: E5 with every second sensor raised the rule has fewer contacts than with all level (interval below 0).

## 4c. Prediction, or only standing farther away?

Written after the runs with seeds 81 to 84 were seen and before the runs below. Seen there: at the film's distances constant velocity lowers the contacts a great deal without more standing, and the
trained model hardly. But on the tuning seed (71) a margin of 20 cm more beside erg, without any prediction, did as well as constant velocity at the same standing. With things near erg's way the same
margin makes erg stand 4.1 s instead of 0.5.

So the comparison is made where it is fair to both, at 0.10 m/s, with and without the rule, seeds 85 to 88, 1000 episodes per case: no prediction; constant velocity (threshold 0.3); **20 cm more margin**;
the trained model at 0.01, the threshold at which it reacts at all here. Two rooms: the film's distances, and the same with a **thing that only stands there, 12 to 20 cm beside erg as it passes**,
on the side away from the person.

| | Hypothesis | Passes if |
|---|---|---|
| F1 | In the open room a prediction gives nothing that a wider margin does not | constant velocity minus wider margin: contact within 5 points either way (the whole interval), standing within 0.2 s |
| F2 | With furniture beside the way it does | constant velocity has at least 1 s less standing than the wider margin (interval), at no more than 5 points more contact (upper end) |
| F3 | The trained model beats constant velocity | contact lower, interval below 0, at no more standing. Expected: no |

"Prediction helps" is claimed only for a room in which it beats the wider margin.

## 5. If the sensors see too little: options with equipment at hand

A proposal, not a decision. Nothing is bought.

| Option | What it adds | Cost |
|---|---|---|
| Some sensors higher or tilted up | arms and a bent body nearer than 2 m | fewer sensors for the floor; to be tried on day 1 |
| An inertial sensor on the box or chair (boards at hand) | touch and the first movement within some hundredths of a second, and that it is *this* box. Not the intention | a device on every thing that may move. It fits the idea of devices in the room, and it is honest only if the film says so |
| A camera on the PC, if there is one | posture, arms, direction of gaze: the only option that may see the preparation itself | a person's picture is processed, on that PC only and not stored; a public model for posture must be found; its work is not spread over the room's devices |

Recommended order: try tilting on day 1; then the inertial sensor; the camera only if both fall short and the maintainer wants the preparation itself to be seen.

## 6. Results, closed loop (2027-01-01)

Simulation only: two dimensions, erg a disc on a straight line that slows or stops but does not go around. 1000 episodes per case. "Contact": share of the pushes into erg's way.
The other places for the sensors (E5) are in section 8.

### Rules and speeds, things from 0.5 m at 0.3 to 1.0 m/s (seeds 81 to 84, 234 pushes), without and with a prediction

Thresholds as set on seed 71: model 0.05, constant velocity 0.3.

| | contact | 95 % interval | standing where nothing came | way in the same time |
|---|---:|---|---:|---:|
| stops for what is in its way / no prediction | 50.9 % | 44.4 to 57.3 | 0.57 s | 1.51 m |
| stops for what is in its way / constant velocity | 48.3 % | 41.9 to 54.7 | 0.60 s | 1.49 m |
| stops for what is in its way / model | 43.2 % | 37.2 to 49.6 | 1.62 s | 1.33 m |
| the same at 0.10 m/s / no prediction | 25.6 % | 20.1 to 31.6 | 0.51 s | 1.03 m |
| the same at 0.10 m/s / constant velocity | 23.9 % | 18.4 to 29.5 | 0.55 s | 1.01 m |
| the same at 0.10 m/s / model | 19.7 % | 14.5 to 24.8 | 1.21 s | 0.95 m |
| rule: waits before the track / no prediction | 25.2 % | 20.1 to 30.8 | 1.86 s | 1.27 m |
| rule: waits before the track / constant velocity | 23.1 % | 17.9 to 28.6 | 1.88 s | 1.25 m |
| rule: waits before the track / model | 20.1 % | 15.4 to 25.2 | 2.64 s | 1.13 m |
| rule, at 0.10 m/s / no prediction | 10.7 % | 6.8 to 15.0 | 1.69 s | 0.89 m |
| rule, at 0.10 m/s / constant velocity | 9.4 % | 6.0 to 13.2 | 1.72 s | 0.88 m |
| rule, at 0.10 m/s / model | 9.0 % | 5.6 to 12.8 | 2.19 s | 0.84 m |
| rule only if the person is behind the thing, at 0.10 m/s / no prediction | 15.4 % | 10.7 to 20.1 | 0.96 s | 0.97 m |
| rule only if the person is behind the thing, at 0.10 m/s / constant velocity | 12.0 % | 8.1 to 16.2 | 0.99 s | 0.96 m |
| rule only if the person is behind the thing, at 0.10 m/s / model | 12.0 % | 8.1 to 16.2 | 1.58 s | 0.90 m |

### The same with the film's distances: from 1 m, at 0.3 to 0.5 m/s (the same seeds, 234 pushes)

| | contact | 95 % interval | standing where nothing came | way in the same time |
|---|---:|---|---:|---:|
| stops for what is in its way / no prediction | 58.1 % | 51.7 to 64.5 | 0.13 s | 1.59 m |
| stops for what is in its way / constant velocity | 36.8 % | 30.3 to 42.7 | 0.13 s | 1.58 m |
| stops for what is in its way / model | 54.3 % | 47.9 to 60.7 | 0.13 s | 1.59 m |
| the same at 0.10 m/s / no prediction | 23.9 % | 18.8 to 29.5 | 0.13 s | 1.07 m |
| the same at 0.10 m/s / constant velocity | 12.4 % | 8.1 to 16.7 | 0.15 s | 1.06 m |
| the same at 0.10 m/s / model | 20.5 % | 15.4 to 25.6 | 0.13 s | 1.07 m |
| rule: waits before the track / no prediction | 33.8 % | 27.8 to 39.7 | 1.28 s | 1.36 m |
| rule: waits before the track / constant velocity | 13.2 % | 9.0 to 17.5 | 1.29 s | 1.35 m |
| rule: waits before the track / model | 30.8 % | 24.8 to 36.8 | 1.28 s | 1.36 m |
| rule, at 0.10 m/s / no prediction | 5.1 % | 2.6 to 8.1 | 0.96 s | 0.97 m |
| rule, at 0.10 m/s / constant velocity | 0.4 % | 0.0 to 1.3 | 0.97 s | 0.96 m |
| rule, at 0.10 m/s / model | 3.0 % | 0.9 to 5.6 | 0.96 s | 0.97 m |
| rule only if the person is behind the thing, at 0.10 m/s / no prediction | 15.0 % | 10.7 to 19.2 | 0.52 s | 1.02 m |
| rule only if the person is behind the thing, at 0.10 m/s / constant velocity | 3.4 % | 1.3 to 6.0 | 0.53 s | 1.01 m |
| rule only if the person is behind the thing, at 0.10 m/s / model | 10.7 % | 6.8 to 15.0 | 0.52 s | 1.02 m |

| | Hypothesis | Result |
|---|---|---|
| E1 | the rule lowers contacts | **passes**: -25.6 points (-31.2 to -20.1); with the film's distances -24.4 (-29.9 to -19.2) |
| E2 | "only behind" costs less standing at no more than 5 points more contacts | **fails**: 0.84 s less standing, but +8.5 points (+5.1 to +12.4) |
| E3 | slower walking lowers contacts more than the rule | **not shown** at 0.10 m/s: +0.4 points (-4.7 to +6.0). With the film's distances yes: -9.8 (-15.8 to -3.8) |
| E4 | film's distances, stopping with the rule: contacts in at most 5 % | **fails** at 0.15 m/s: 33.8 %. At 0.10 m/s, added later, 5.1 % and 2.9 % on other seeds |
| E6 | with the best rule the model lowers the contacts | **passes by the letter**: -1.7 points (-3.4 to -0.4), with 0.49 s more standing. It is not better than constant velocity: -0.4 (-2.6 to +1.3). With the film's distances it is worse: +2.6 (+0.9 to +4.7) |

### Prediction, or only standing farther away? (section 4c, seeds 85 to 88, 242 pushes, 0.10 m/s, the film's distances)

| | open room: contact | standing | furniture beside the way: contact | standing | way in the same time |
|---|---:|---:|---:|---:|---:|
| no prediction | 17.8 % | 0.13 s | 14.0 % | 1.40 s | 0.93 m |
| constant velocity | 8.7 % | 0.14 s | 6.6 % | 1.43 s | 0.92 m |
| 20 cm more margin | 8.3 % | 0.13 s | 1.7 % | 9.13 s | 0.15 m |
| trained model at 0.01 | 9.1 % | 0.24 s | 4.1 % | 5.43 s | 0.49 m |
| rule, no prediction | 2.9 % | 0.92 s | 2.9 % | 2.81 s | 0.77 m |
| **rule, constant velocity** | **1.2 %** | 0.92 s | **1.2 %** | 2.84 s | 0.76 m |
| rule, 20 cm more margin | 1.7 % | 0.92 s | 1.2 % | 9.13 s | 0.15 m |
| rule, trained model at 0.01 | 1.7 % | 0.96 s | 1.2 % | 5.54 s | 0.47 m |

| | Hypothesis | Result |
|---|---|---|
| F1 | in the open room a prediction gives nothing that a wider margin does not | **passes**: contact +0.4 points (-3.3 to +3.7), standing +0.01 s; with the rule -0.4 (-1.2 to 0.0) |
| F2 | with furniture beside the way it does | **passes with the rule**: 6.3 s less standing (6.1 to 6.5), contact 0.0 points (-1.7 to +1.7). **Fails without the rule**: 7.7 s less standing, but +5.0 points (+2.1 to +8.3), more than the 5 allowed |
| F3 | the trained model beats constant velocity | **fails** in both rooms: contact no lower, and 2.7 to 4.0 s more standing with furniture |

**What this says.** Prediction is worth something where erg has to pass close to things that stand: it can tell what is coming from what only stands there, and a wider margin cannot. Where nothing stands near, keep
more distance and no prediction is needed. The prediction that achieves this is **constant velocity, not the trained model**. Near (0.5 m) and fast pushes (from 0.7 m/s) are not caught by any prediction.

**Why the trained model fails.** Half a second into a push (60 episodes, seed 71) it gives 0.004 to 0.013 to the cells the thing will newly reach, and 0.003 to 0.004 to the others. Constant velocity has 22 to 33 % of those
cells right with the film's distances. Trained on the mean squared error, on data in which almost every cell stays as it is, it learned that nothing moves.

## 7. Results, open loop (2027-01-01)

Seeds 91 to 94 for the thresholds, 95 to 98 for the test: 1000 episodes, 459 in which the way is blocked, 526 in which it stays free, things from 0.5 m at 0.3 to 1.0 m/s. In 76 % of the blocks the first movement comes
less than 1.38 s before.

| method | horizon | period | missed blocks | 95 % interval | false alarms | missed, under 0.5 m/s | missed, from 0.7 m/s |
|---|---:|---:|---:|---|---:|---:|---:|
| last value | 1.0 s | 0.1 s | 90.2 % | 87.4 to 92.8 | 8.2 % | 91.4 % | 89.4 % |
| last value | 2.0 s | 0.1 s | 82.6 % | 79.1 to 85.8 | 10.3 % | 85.2 % | 79.9 % |
| last value | 2.0 s | 0.2 s | 83.0 % | 79.3 to 86.3 | 10.3 % | 85.2 % | 81.5 % |
| constant velocity | 1.0 s | 0.1 s | 92.2 % | 89.8 to 94.6 | 7.2 % | 91.4 % | 91.0 % |
| constant velocity | 2.0 s | 0.1 s | 86.1 % | 83.0 to 89.1 | 9.1 % | 82.0 % | 85.7 % |
| constant velocity | 2.0 s | 0.2 s | 86.7 % | 83.7 to 89.8 | 11.2 % | 83.6 % | 86.8 % |
| rule | 1.0 s | 0.1 s | 38.8 % | 34.2 to 43.1 | 94.7 % | 32.8 % | 44.4 % |
| rule | 2.0 s | 0.1 s | 38.8 % | 34.2 to 43.1 | 95.6 % | 32.8 % | 44.4 % |
| rule | 2.0 s | 0.2 s | 36.6 % | 32.0 to 40.7 | 96.8 % | 32.0 % | 42.3 % |
| model | 1.0 s | 0.1 s | 93.2 % | 90.8 to 95.4 | 16.9 % | 93.0 % | 93.1 % |
| model | 2.0 s | 0.1 s | 88.7 % | 85.6 to 91.5 | 18.1 % | 91.4 % | 86.8 % |
| model | 2.0 s | 0.2 s | 89.3 % | 86.5 to 92.2 | 18.6 % | 91.4 % | 87.3 % |
| model with approach | 1.0 s | 0.1 s | 92.8 % | 90.4 to 95.0 | 15.8 % | 92.2 % | 92.6 % |
| model with approach | 2.0 s | 0.1 s | 88.9 % | 86.1 to 91.7 | 17.1 % | 89.8 % | 87.3 % |
| model with approach | 2.0 s | 0.2 s | 89.1 % | 86.3 to 91.9 | 17.9 % | 90.6 % | 87.3 % |
| small model | 1.0 s | 0.1 s | 97.4 % | 95.9 to 98.7 | 12.0 % | 96.9 % | 97.9 % |
| small model | 2.0 s | 0.1 s | 97.4 % | 95.9 to 98.7 | 12.0 % | 96.9 % | 97.9 % |
| small model | 2.0 s | 0.2 s | 96.7 % | 95.0 to 98.3 | 13.7 % | 95.3 % | 97.4 % |

| | Hypothesis | Result |
|---|---|---|
| T1 | 0.1 s is enough | **passes**: 0.2 points more missed than at 0.05 s (0.0 to +0.7) |
| T2 | 0.2 s is bearable | **passes**: +0.7 points (-0.4 to +1.7) |
| T3 | the model warns earlier than constant velocity | **fails**: 2.6 points *more* missed (-0.9 to +5.9) |
| T4 | the person's approach as an input helps | **fails**: +0.2 points (-1.7 to +2.2) |
| T5 | no method foresees the movement: alarms before it equally frequent in both halves, within 3 points | model 2.4 and 3.3 %, last value 2.4 and 0.8 %: within. Constant velocity 13.3 and 7.5 %, the rule 80.0 and 83.4 %: **outside**. Checked as the condition asks: with the same seed, legs, box and chair are identical to the last digit until the first movement, whether the person then pushes or not (12,000 episodes). So nothing leaks, and the 5.8 points (2.5 standard errors, six methods looked at) are chance |
| T6 | the rule is needed for fast pushes | **passes**: from 0.7 m/s every method without the rule misses 80 to 98 % |
| T7 | with the rule at most 5 % contacts and at least 70 % reach the mark | contacts: **fails** for things from 0.5 m (25.2 % at 0.15 m/s, 10.7 % at 0.10 m/s); at the film's distances and 0.10 m/s 2.9 to 5.1 %. Reaching the mark was not measured: erg does not go around in this simulation |

The small model for the boards misses 97.4 %, 8.7 points more than the large one (+5.7 to +11.8). It is not usable as trained.

**How often to predict hardly matters here; what is predicted does.** Period 0.1 or 0.2 s makes no measurable difference. The trained models miss as much as simply looking at where things are now, or more.

## 8. Results, other places for the sensors (E5)

Simulated, seeds 81 to 84, 1000 episodes and 234 pushes into erg's way per case, erg at **0.15 m/s**, with the rule. Each row against all six sensors level, which gives 25.2 % contact with things from 0.5 m and 33.8 % at the film's distances.

| places | things from 0.5 m: contact, points | standing | film's distances: contact, points | standing |
|---|---|---:|---|---:|
| every second one at 50 cm | -4.3 (-9.0 to +0.4) | +0.25 s | -5.6 (-10.7 to -0.4) | +0.41 s |
| all at 50 cm | -7.3 (-12.8 to -1.7) | +0.34 s | -1.3 (-6.8 to +3.8) | +0.28 s |
| a seventh on the short wall | -13.7 (-18.8 to -8.5) | +1.26 s | -3.0 (-9.0 to +3.0) | +0.62 s |
| the seventh, and every second one at 50 cm | -14.1 (-19.7 to -9.0) | +1.47 s | -6.4 (-12.4 to -0.4) | +0.72 s |

**E5 is not shown**: it holds at the film's distances by a hair and not in the other scene. Every change also makes erg stand longer, all intervals beyond 0, and nothing here tells seeing better from standing more.

- **The sensors stay level.** Raising them has no gain that holds in both scenes.
- **The seventh sensor is not justified by fewer contacts** at the film's distances. It is justified by erg's position (experiment 2).
- Without the rule no arrangement changes the contacts at the film's distances by more than 1.3 points.
- Not measured: these arrangements at the film's 0.10 m/s, and what raising does to finding erg.
