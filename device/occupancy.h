/* The fast occupancy layer on a board: what sim/world.py does in World.sense, for one sensor at a time.
 * Plain C, 32-bit floats, no allocation. Written by an AI assistant (Claude Code), 2027-01-01. */
#ifndef OERSTED_OCCUPANCY_H
#define OERSTED_OCCUPANCY_H
#include <stdint.h>

#define OCC_NX 42                     /* cells of 0.1 m, x fastest */
#define OCC_NY 27
#define OCC_CELLS (OCC_NX * OCC_NY)
#define OCC_PX (OCC_NX / 3)           /* patches of 3 x 3 cells */
#define OCC_ZONES 8
#define OCC_STEPS 70                  /* points along a zone, 5 cm apart */
#define OCC_RAYS 3                    /* rays through a zone */
#define OCC_FREE 1                    /* evidence of one cell in one step: bits */
#define OCC_HIT 2

typedef struct {
    float x, y, height;               /* m */
    float dir[OCC_ZONES][OCC_RAYS][2];
    float mid[OCC_ZONES][2];
    float up[OCC_ZONES];              /* sine of the elevation of each row, row 0 lowest */
    float flat[OCC_ZONES];            /* cosine of it */
} occ_sensor;

void occ_init(occ_sensor *s, float x, float y, float height, float yaw_rad);

/* One frame of 8 x 8 distances (mm along the ray; row 0 lowest, column 0 first in the sense of a growing angle) and their status
 * (5 and 9 are valid) to one range (m) per column: the nearest thing between `low` and `high` above the floor. nothing[c] = 1 if there
 * is none; the range is then how far the column saw at all (the floor, something high), and 0.02 if nothing came back: dark cloth, for instance.
 * So the floor is not taken for a thing, and where nothing came back no cell counts as free. */
void occ_columns(const occ_sensor *s, const int16_t mm[64], const uint8_t status[64], float low, float high,
                 float range[OCC_ZONES], uint8_t nothing[OCC_ZONES]);

/* Adds this sensor's evidence to cells[OCC_CELLS] (bits; clear it at the start of a step). erg: where it is, m, or NULL: readings that erg
 * explains leave no occupied cell. */
void occ_evidence(const occ_sensor *s, const float range[OCC_ZONES], const uint8_t nothing[OCC_ZONES], const float erg[2], uint8_t *cells);

/* The evidence as it is sent: four cells to a byte, the first in the lowest bits. occ_add joins what another board sent to cells. */
#define OCC_MESSAGE ((OCC_CELLS + 3) / 4)
void occ_pack(const uint8_t *cells, uint8_t message[OCC_MESSAGE]);
void occ_add(const uint8_t message[OCC_MESSAGE], uint8_t *cells);

/* The owner's update of its cells with the evidence of all sensors. which: the numbers of the cells; logodds: one value per entry of it. */
void occ_update(float *logodds, const uint16_t *which, int n, const uint8_t *cells, const float erg[2]);

/* The probability that a cell is occupied; 0.2 for one nobody has seen. */
float occ_probability(float logodds);
#endif
