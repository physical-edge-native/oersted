/* Where erg is, found by all boards together: the global model of experiment 9 (docs/design/2027-01-01-experiment-9-legs.md), the same as
 * `statements` and `Told` in sim/correct.py. Every board sends five numbers from its own readings; the global model adds them up, moves the one
 * place that all boards use, and lets it walk on with the speed that erg was told. Plain C, 32-bit floats, no allocation.
 * Written by an AI assistant (Claude Code), 2027-01-01. */
#ifndef OERSTED_FIND_ERG_H
#define OERSTED_FIND_ERG_H
#include "occupancy.h"

typedef struct { float xx, xy, yy, x, y; } find_says;  /* weights (1/m^2), and weighted corrections of the place believed (1/m) */
typedef struct { float at[2], speed[2]; } find_erg;    /* m; m/s, what is left beside the speed told */

/* One board: what its frame says about erg, believed to be at `at`. Each reading says that erg's middle is 7.5 cm behind the point measured:
 * surely along the ray, less surely across it. Readings that would put it more than 20 cm from `at` are of something else. */
find_says find_look(const occ_sensor *s, const float range[OCC_ZONES], const uint8_t nothing[OCC_ZONES], const float at[2]);

/* The same as measured from `to` instead of `from`: for a board that did not hear the newest place. */
find_says find_from(find_says says, const float from[2], const float to[2]);

/* The global model: one step with what the boards say that were heard; n may be less than all, or 0. told: the speed erg was told to walk, in the
 * room's directions (m/s), times the share of it that erg really walks. dt: s since the last step; the gains are set for 0.065. */
void find_step(find_erg *e, const find_says *says, int n, const float told[2], float dt);
#endif
