# Experiment 2: how erg knows where it is

Date: 2027-01-01. Issue: #1. Written by an AI assistant (Claude Code). Status: hypotheses, committed before any counted run (#1); the methods are in
`sim/pose.py` (#7), tried out on seed 900 only.

Tokens belong to places in the room, so an error in erg's position or heading makes it read the wrong tokens. erg has no sensor for the
room and no compass.

## Tolerated error, stated before measuring

| Stage of the demo | Position | Heading | Why |
|---|---|---|---|
| Entering and walking to the mark while things move | 5 cm | 5 degrees | the controller keeps 10 cm more than erg's radius |
| Walking in an empty lane beside the box | 10 cm | 10 degrees | a third of a patch; 10 degrees are 9 cm at the 0.5 m it looks ahead |
| Reaching the mark | 15 cm | - | the mark is drawn with a radius of 20 cm |

These are guesses from the geometry. Part 1 tests them.

## Part 1: what the chain bears

Constant errors per episode, drawn with one standard deviation of 2.5, 5, 10 and 20 cm with the same number of degrees. **A
level is bearable** if collisions rise by at most 5 points (upper end of the 95 % interval, paired, 1000 episodes).
Hypothesis P1: 5 cm and 5 degrees are bearable; P2: 20 cm and 20 degrees are not.

## Part 2: three ways to know the position

| Name | How |
|---|---|
| `track` | the room's devices fit erg's outline to their own distance readings near its last position; heading from the direction walked |
| `reckon` | from a marked start, the walked distance from the legs and the turning from the gyroscope |
| `both` | `reckon` carried on between readings and corrected by `track` |

Assumed errors of `reckon`, **not measured** (erg has not walked yet): start 2 cm and 2 degrees; walked distance wrong by a constant
factor with a standard deviation of 10 %, one factor forward and one sideways; gyroscope drift 0.1 degrees/s. It is also run
with these doubled.

On the robot, `reckon` gets its input from erg's `leg_state` message, ten times a second and leg (erg#250): the mean forward and sideways velocity and the mean yaw rate since
the message before, with the gyroscope's offset while standing taken off, and a mark that says whether they are valid. Written and tested in erg without a robot; the errors
above stay assumptions until erg walks.

Measures: error of position and heading at the end and its 90th percentile over the walk; collisions against the
same chain with the true position.

| | Hypothesis | Passes if |
|---|---|---|
| P3 | `both` is good enough for the walk while things move | 90th percentile within the first line of the table, and collisions at most 5 points above the true position |
| P4 | `reckon` alone is good enough for a short walk in an empty lane (up to 1.5 m) | 90th percentile within the second line |
| P5 | `track` alone is not enough | its heading misses the first line, because erg also stands still and turns on the spot |

If P3 fails, the demo walks in a lane, or the room gets more sensors; both are decided with these numbers.

## Noted while building it (seed 900 and single frames, not counted)

- All six sensors look across the room. One frame corrects an error of 6 cm across the room almost fully, along the room by a quarter to a half.
  A seventh sensor on a short wall, looking along the room, would help; not part of this experiment.
- At the entrance (0.35 m from the door side) the sensors see erg in about a third of the starting places only; from 0.7 m on
  nearly everywhere. The demo's entrance should be placed in front of a sensor.
