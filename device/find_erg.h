/* Where erg is, found by all boards together: the global model of experiment 4 (docs/design/2027-01-01-experiment-4-correction.md), the same
 * as `erg` in sim/correct.py. Every board sends three numbers from its own readings; the global model adds them up and moves the one position
 * that all boards use. Plain C, 32-bit floats, no allocation. Written by an AI assistant (Claude Code), 2027-01-01. */
#ifndef OERSTED_FIND_ERG_H
#define OERSTED_FIND_ERG_H
#include "occupancy.h"

typedef struct { float x, y, count; } find_share;      /* sums over the zones that saw erg's outline (m), and how many did */
typedef struct { float at[2], speed[2]; } find_erg;    /* m, m/s */

/* One board: what its frame says about erg, believed to be at `at`. Only readings within 10 cm of the outline count. */
find_share find_look(const occ_sensor *s, const float range[OCC_ZONES], const uint8_t nothing[OCC_ZONES], const float at[2]);

/* The global model: one step with the shares of the boards that were heard (n may be less than all, or 0: erg is then expected to walk on,
 * slower and slower). dt: s since the last step; the gains are set for 0.065. */
void find_step(find_erg *e, const find_share *shares, int n, float dt);
#endif
