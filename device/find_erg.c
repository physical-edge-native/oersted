/* See find_erg.h. tests/test_find_erg.py compares this with sim/correct.py. */
#include "find_erg.h"

#include <math.h>

#define ERG_R 0.18f
#define BAND 0.10f
#define FASTEST 0.16f

find_share find_look(const occ_sensor *s, const float range[OCC_ZONES], const uint8_t nothing[OCC_ZONES], const float at[2])
{
    find_share out = {0.0f, 0.0f, 0.0f};
    for (int z = 0; z < OCC_ZONES; z++) {
        if (nothing[z])
            continue;
        float dx = at[0] - (s->x + range[z] * s->mid[z][0]), dy = at[1] - (s->y + range[z] * s->mid[z][1]);
        float far = sqrtf(dx * dx + dy * dy);
        float off = ERG_R - far;
        if (far < 1e-6f || fabsf(off) >= BAND)
            continue;
        out.x += dx / far * off;
        out.y += dy / far * off;
        out.count += 1.0f;
    }
    return out;
}

static float within(float v, float most) { return v > most ? most : v < -most ? -most : v; }

void find_step(find_erg *e, const find_share *shares, int n, float dt)
{
    float sum[2] = {0.0f, 0.0f}, count = 0.0f;
    for (int i = 0; i < n; i++) {
        sum[0] += shares[i].x;
        sum[1] += shares[i].y;
        count += shares[i].count;
    }
    for (int i = 0; i < 2; i++) {
        float fix = count >= 2.0f ? 1.5f * sum[i] / count : 0.0f;
        e->speed[i] = within(e->speed[i] + 0.3f * fix, FASTEST) * 0.98f;
        e->at[i] += 0.4f * fix + e->speed[i] * dt;
    }
}
