# oersted

[日本語](README.ja.md)

A person moves boxes and furniture in a room. A robot that cannot see walks through the same room and avoids them, because the room
tells it where things are and where they are going.

Six small devices, each a microcontroller with a cheap distance sensor, stand along the walls. Together they keep a live map of the
room, predict where moving things will be in the next seconds, and send this by radio to the four-legged robot
[erg](https://github.com/physical-edge-native/erg). Each device looks after its own area with a small model and talks to its
neighbours, and one further model with an overview corrects them.

The demo is in preparation. It will be shown as a film on 2027-02-21: uncut takes, every attempt counted, simulated parts labelled.

## Status

| Part | State |
|---|---|
| The chain from the sensors to the robot's velocity command | being built, in a two-dimensional simulation on a CPU; the robot is a disc |
| The robot's body and legs in the room | not started here |
| A person moving boxes and furniture | being designed; the simulation has simpler moving things so far |
| The models on microcontrollers, the radio, the real room, the real robot | not started here |

Two versions are prepared: one with the real robot, and one with the real room, sensors and person and a simulated robot.

## Parts from other repositories

- [dyne](https://github.com/physical-edge-native/dyne) splits the models over the devices.
- [biot](https://github.com/physical-edge-native/biot) makes the map of the room.
- [erg](https://github.com/physical-edge-native/erg) is the robot and its controllers.

## Licence

MIT or Apache-2.0, at your option ([LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE)).

*This text was written by an AI assistant (Claude Code).*
