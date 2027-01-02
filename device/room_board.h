/* One board's part of the room's map: between its sensor, the other boards, and the prediction on it. No sensor driver, no radio, no clock and no
 * allocation in here: the firmware reads the sensor, sends and receives the bytes, and calls this. Not safe to call from two tasks at once.
 *
 *     rb_init        once
 *     for every frame of the sensor (about 15 per second):
 *         rb_frame, then rb_evidence_for every other owner -> send what is not empty; rb_says -> send to the PC
 *     for every message received: rb_hear
 *     every 65 ms: rb_tick, then rb_cells -> dyne_input_put
 *
 * Board 0 to 5 own the areas 0 to 5 (sim/graph.py: 5, 4 and 5 patches wide, 5 and 4 deep); board 6 has a sensor and no area.
 * Written by an AI assistant (Claude Code), 2027-01-02. */
#ifndef OERSTED_ROOM_BOARD_H
#define OERSTED_ROOM_BOARD_H
#include <stdbool.h>

#include "find_erg.h"
#include "occupancy.h"

#define RB_OWNERS 6
#define RB_BOARDS 7
#define RB_PATCHES 25                  /* of the largest area */
#define RB_CELLS (9 * RB_PATCHES)
#define RB_HEAD 8                      /* bytes: 'R', kind, sender, owner, number (u32, little-endian) */
#define RB_MESSAGE (RB_HEAD + (RB_CELLS + 3) / 4)      /* the longest: 65 bytes */

typedef struct {
    int board;
    occ_sensor sensor;
    float low, high;                   /* m above the floor: what counts as a thing */
    int n;                             /* own cells, 9 per patch */
    uint16_t which[RB_CELLS];
    float logodds[RB_CELLS];
    uint8_t seen[OCC_CELLS];           /* the last frame's evidence */
    uint8_t heard[OCC_CELLS];          /* of the own cells, since the last tick, from all sensors */
    uint32_t number;                   /* of this board's frames */
    uint32_t last[RB_BOARDS + 1];      /* newest number heard, of every board and of the PC */
    bool any[RB_BOARDS + 1];
    bool erg;                          /* whether and where erg is */
    float at[2];
    find_says says;
    uint32_t taken, old, bad, missed;  /* messages: used, not newer than the last, not for this board or damaged; numbers left out */
} rb_board;

/* false if there is no such board. x, y, height (m) and yaw (rad): of its sensor. */
bool rb_init(rb_board *b, int board, float x, float y, float height, float yaw);

/* A frame: 8 x 8 distances (mm) and status, row 0 lowest, column 0 first in the sense of a growing angle. */
void rb_frame(rb_board *b, const int16_t mm[64], const uint8_t status[64]);

/* The evidence of the last frame for the area of `owner`: bytes written to out, or 0 if this board sees nothing of it in this frame. */
int rb_evidence_for(const rb_board *b, int owner, uint8_t out[RB_MESSAGE]);

/* What the last frame says about erg (find_erg.h), and the place it was measured from. 0 bytes if erg is not there. */
#define RB_SAYS (RB_HEAD + 28)
int rb_says(const rb_board *b, uint8_t out[RB_SAYS]);

/* The PC's message: where erg is, or that it is not there. Written here so that both sides have one definition. */
#define RB_PLACE (RB_HEAD + 8)
int rb_place(uint32_t number, bool erg, const float at[2], uint8_t out[RB_PLACE]);

/* A message from another board or the PC; true if it was used. Anything may be given: damaged and foreign bytes are left out. */
bool rb_hear(rb_board *b, const uint8_t *message, int n);

/* The own cells take in what was heard since the last tick. */
void rb_tick(rb_board *b);

/* The own cells for the prediction: patch by patch (row by row in the area), nine cells each (row by row), 0 to 255. Returns how many values. */
int rb_cells(const rb_board *b, double values[RB_CELLS]);
#endif
