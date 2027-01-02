# Experiment 1: the smallest whole chain in simulation

Date: 2027-01-01. Issues: #1, #2. Written by an AI assistant (Claude Code). **Sections 1 to 4 were committed before any model was
trained or any episode counted**, in a private working repository, because this one did not exist yet; the history there
shows it, the history here cannot. Results will be section 5; changes to sections 1 to 4 are listed in section 6.

## 1. Set-up

Simulated in two dimensions, CPU only. Not MuJoCo, not erg's body: erg is a disc of radius 0.18 m that follows a
velocity command exactly, inside the range of erg's walking policy (forward 0-0.15 m/s, sideways +-0.05 m/s, turning
+-0.3 rad/s).

- Room 4.2 m x 2.7 m, walls known. Six distance sensors where they stood on 2026-11-20, looking straight into the room, 8
  zones over 45 degrees, 3.5 m range, 2 cm noise, 10 frames per second. Only one row of zones is simulated.
- Things: one box (0.4 m x 0.3 m) at an unknown random place, and two discs of radius 0.15 m that go back and forth on random
  straight lines at 0.1-0.4 m/s and sometimes pause. They do not avoid erg.
- Twin: one evidence value per 0.1 m cell, updated by every frame, fading when not seen; the cells under erg are left out.
- erg starts at the door side (right) and has 60 s to reach a mark on the left, about 3 m away.
- The controller is a stand-in, not learned and **the same in every condition**: it tries a fixed set of commands, looks up the
  tokens along each path at the time erg would be there, and takes the one that gets closest to the goal by a route around patches that
  are blocked now.

## 2. Models

Both are trained and split by dyne (`convert_recorded`, spec-2026-12-27 700a3c6) over the six room devices: one shared
small model per patch that reads neighbouring patches, one global model that reads one summary per device.

- Prediction: 27 numbers per patch (cells now, 0.5 s ago, 1 s ago) → 18 (cells at +1 s and +2 s).
- Observation: 36 numbers per patch (cells now, predicted at +1 s and +2 s, seen or not) → 3 (c0, c1, c2 of the token; the fourth
  number, `seen`, is counted, not learned).

Targets are the simulator's true state, which a real room does not give; on hardware the twin's own later state would
have to serve. Training data come from other random seeds than the evaluation.

## 3. Conditions

| Name | Occupancy from | Future | Token by |
|---|---|---|---|
| `none` | - | - | no tokens: everything reads as clear |
| `true` | true state | true future | plain computation |
| `true-last` | true state | last value | plain computation |
| `twin-last-plain` | twin | last value | plain computation |
| `twin-model-plain` | twin | prediction model | plain computation |
| `twin-last-model` | twin | last value | observation model |
| `twin-model-model` (**the chain**) | twin | prediction model | observation model |

"Plain computation": a cell counts as occupied above 0.5, then distances.

## 4. Hypotheses and pass conditions

1000 episodes per condition, the same seeds in every condition. Measure: share of episodes with a **collision** (erg's disc touches a
thing); beside it, share that reach the goal without one. Differences are paired by seed, with 95 % bootstrap
intervals.

| | Hypothesis | Passes if |
|---|---|---|
| H0 | The task needs tokens | `none` collides at least 20 points more often than `true`. If not, the scene is changed and everything is run again; the criterion stays |
| H1 | The chain is worth having | the chain closes at least half of the gap between `none` and `true` |
| H2 | The prediction model predicts | its mean squared error at +2 s over all cells is at least 20 % below last value's, and below that of a constant answer, on data set aside |
| H3 | Prediction helps erg | the chain collides less often than `twin-last-model`, interval below 0 |
| H4 | The observation model is no worse than plain computation | chain minus `twin-model-plain`: upper end of the interval at most +2 points |
| H5 | Late and lost tokens are bearable | the chain with 0.3 s more delay and 10 % of the messages lost collides at most 5 points more often than without |
| H6 | Structure | both plans have `kind: structure_native` with all four conditions true |
| H7 | Errors in erg's position are bearable | with errors of 5 cm and 5 degrees (one standard deviation, constant during an episode) at most 5 points more collisions |

What this cannot show: anything about hardware, about erg's legs, or about a comparison with a central model.

## 6. Changes to sections 1 to 4

- 2027-01-01, before any model was trained and any counted episode: `twin-last-model` uses an observation model of its own,
  trained on last values in place of predictions. With the chain's observation model it would read inputs of a kind it
  was not trained on, which would favour the chain.
- The scene and the controller were tried on 100 episodes with seed 900 before the first counted run (collisions: none 84 %,
  true-last 49 %, true 21 %, ~~twin-last-plain 63 %~~) and were not changed afterwards.
- 2027-01-01: **all runs with the simulated sensors are withdrawn** (every condition whose name starts with `twin`): erg's own edge, seen by a near sensor, stayed in the twin as
  an occupied cell beside it (`2027-01-01-experiment-3-timing.md`). `none`, `true` and `true-last` use no sensors and stand. The models are trained again and the withdrawn
  conditions counted again. The lighter pair of models (one step of reach), which did better in the withdrawn runs, becomes the chain; the other pair is reported beside it. This choice was
  made after seeing the withdrawn runs.
