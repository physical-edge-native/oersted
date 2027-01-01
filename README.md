# oersted

[日本語](README.ja.md)

A robot that cannot see enters a room, and the room tells it where things are and where they are going.

Six cheap distance sensors, each on its own microcontroller, stand along the walls. Together they keep a live map of the
room, predict where moving things will be one and two seconds from now, and send this by radio to the four-legged robot
[erg](https://github.com/physical-edge-native/erg). erg uses it to get past a moving thing to its goal. No single
computer holds all of it: every device runs a small model of its own area and talks to its neighbours, and one further model
with an overview corrects them.

This is a demo in preparation, to be shown on 2027-02-21.

## Status

| Part | State |
|---|---|
| The chain from the sensors to the robot's velocity command | being built, in a two-dimensional simulation on a CPU; the robot is a disc |
| The robot's body and legs in the room | not started here |
| The models on microcontrollers, the radio, the real room, the real robot | not started here |

There will be two versions of the demo: one with the real robot, and one with the real room and sensors and a simulated robot.

## Parts from other repositories

- [dyne](https://github.com/physical-edge-native/dyne) splits the models over the devices.
- [biot](https://github.com/physical-edge-native/biot) makes the map of the room.
- [erg](https://github.com/physical-edge-native/erg) is the robot and its controllers.

## Licence

MIT or Apache-2.0, at your option ([LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE)).

*This text was written by an AI assistant (Claude Code).*
