/* See room_board.h. tests/test_room_board.py runs seven of them against the simulation. */
#include "room_board.h"

#include <math.h>
#include <string.h>

#define PC RB_BOARDS                   /* as a sender */
#define EVIDENCE 'e'
#define PLACE 'p'
#define SAYS 's'

static const int AT[3] = {0, 5, 9}, WIDE[3] = {5, 4, 5}, DOWN[2] = {0, 5}, DEEP[2] = {5, 4};

/* The cells of an area, in the order of rb_cells. */
static int area(int owner, uint16_t which[RB_CELLS])
{
    int n = 0;
    for (int py = 0; py < DEEP[owner / 3]; py++)
        for (int px = 0; px < WIDE[owner % 3]; px++)
            for (int c = 0; c < 9; c++)
                which[n++] = (uint16_t)(((DOWN[owner / 3] + py) * 3 + c / 3) * OCC_NX + (AT[owner % 3] + px) * 3 + c % 3);
    return n;
}

static void head(uint8_t *m, char kind, int sender, int owner, uint32_t number)
{
    m[0] = 'R';
    m[1] = (uint8_t)kind;
    m[2] = (uint8_t)sender;
    m[3] = (uint8_t)owner;
    for (int i = 0; i < 4; i++)
        m[4 + i] = (uint8_t)(number >> (8 * i));
}

/* Every board and the PC are little-endian with IEEE floats. */
static void put(uint8_t *m, const float *v, int n) { memcpy(m, v, (size_t)n * 4); }

bool rb_init(rb_board *b, int board, float x, float y, float height, float yaw)
{
    memset(b, 0, sizeof *b);
    if (board < 0 || board >= RB_BOARDS)
        return false;
    b->board = board;
    b->low = 0.04f;
    b->high = 0.40f;
    occ_init(&b->sensor, x, y, height, yaw);
    if (board < RB_OWNERS)
        b->n = area(board, b->which);
    return true;
}

void rb_frame(rb_board *b, const int16_t mm[64], const uint8_t status[64])
{
    float range[OCC_ZONES];
    uint8_t nothing[OCC_ZONES];
    occ_columns(&b->sensor, mm, status, b->low, b->high, range, nothing);
    memset(b->seen, 0, sizeof b->seen);
    occ_evidence(&b->sensor, range, nothing, b->erg ? b->at : NULL, b->seen);
    for (int i = 0; i < b->n; i++)
        b->heard[b->which[i]] |= b->seen[b->which[i]];
    memset(&b->says, 0, sizeof b->says);
    if (b->erg)
        b->says = find_look(&b->sensor, range, nothing, b->at);
    b->number++;
}

int rb_evidence_for(const rb_board *b, int owner, uint8_t out[RB_MESSAGE])
{
    uint16_t which[RB_CELLS];
    if (owner < 0 || owner >= RB_OWNERS || owner == b->board)
        return 0;
    int n = area(owner, which), bytes = RB_HEAD + (n + 3) / 4, any = 0;
    memset(out, 0, (size_t)bytes);
    for (int i = 0; i < n; i++) {
        uint8_t v = b->seen[which[i]] & 3;
        any |= v;
        out[RB_HEAD + i / 4] |= (uint8_t)(v << (2 * (i % 4)));
    }
    head(out, EVIDENCE, b->board, owner, b->number);
    return any ? bytes : 0;
}

int rb_says(const rb_board *b, uint8_t out[RB_SAYS])
{
    if (!b->erg)
        return 0;
    head(out, SAYS, b->board, PC, b->number);
    const float v[7] = {b->says.xx, b->says.xy, b->says.yy, b->says.x, b->says.y, b->at[0], b->at[1]};
    put(out + RB_HEAD, v, 7);
    return RB_SAYS;
}

int rb_place(uint32_t number, bool erg, const float at[2], uint8_t out[RB_PLACE])
{
    head(out, PLACE, PC, erg ? 1 : 0, number);
    const float none[2] = {0.0f, 0.0f};
    put(out + RB_HEAD, erg ? at : none, 2);
    return RB_PLACE;
}

bool rb_hear(rb_board *b, const uint8_t *m, int n)
{
    bool evidence = n >= RB_HEAD && m[0] == 'R' && m[1] == EVIDENCE && m[2] < RB_BOARDS && m[2] != b->board && m[3] == b->board && b->n > 0
                    && n == RB_HEAD + (b->n + 3) / 4;
    bool place = n == RB_PLACE && m[0] == 'R' && m[1] == PLACE && m[2] == PC && m[3] <= 1;
    float at[2] = {0.0f, 0.0f};
    if (place) {
        memcpy(at, m + RB_HEAD, 8);
        place = isfinite(at[0]) && isfinite(at[1]);
    }
    if (!evidence && !place) {
        b->bad++;
        return false;
    }
    uint32_t number = (uint32_t)m[4] | (uint32_t)m[5] << 8 | (uint32_t)m[6] << 16 | (uint32_t)m[7] << 24;
    int from = m[2];
    uint32_t ahead = number - b->last[from];
    /* a board that was started again begins with small numbers: far behind is taken as a new start, a little behind as late */
    if (b->any[from] && (ahead == 0 || ahead > UINT32_MAX - 50)) {
        b->old++;
        return false;
    }
    if (place && b->any[from] && ahead < 1000)
        b->missed += ahead - 1;        /* evidence has gaps by itself: nothing is sent when nothing is seen */
    b->last[from] = number;
    b->any[from] = true;
    b->taken++;
    if (place) {
        b->erg = m[3] == 1;
        b->at[0] = at[0];
        b->at[1] = at[1];
    } else {
        for (int i = 0; i < b->n; i++)
            b->heard[b->which[i]] |= (uint8_t)((m[RB_HEAD + i / 4] >> (2 * (i % 4))) & 3);
    }
    return true;
}

void rb_tick(rb_board *b)
{
    occ_update(b->logodds, b->which, b->n, b->heard, b->erg ? b->at : NULL);
    memset(b->heard, 0, sizeof b->heard);
}

int rb_cells(const rb_board *b, double values[RB_CELLS])
{
    for (int i = 0; i < b->n; i++)
        values[i] = (double)(int)(occ_probability(b->logodds[i]) * 255.0f + 0.5f);
    return b->n;
}
