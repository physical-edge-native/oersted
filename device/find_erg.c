/* See find_erg.h. tests/test_find_erg.py compares this with sim/correct.py. */
#include "find_erg.h"

#include <math.h>

#define BEHIND 0.075f
#define BAND 0.20f
#define ALONG 0.05f                    /* m, how sure a reading is along its ray */
#define WIDE 0.05f                     /* m per m, half a zone: how unsure across it */
#define STIFF 300.0f
#define GAIN 0.03f
#define GAIN_SPEED (0.0005f / 0.065f)
#define FASTEST 0.16f

find_says find_look(const occ_sensor *s, const float range[OCC_ZONES], const uint8_t nothing[OCC_ZONES], const float at[2])
{
    find_says out = {0.0f, 0.0f, 0.0f, 0.0f, 0.0f};
    for (int z = 0; z < OCC_ZONES; z++) {
        if (nothing[z])
            continue;
        float ux = s->mid[z][0], uy = s->mid[z][1];
        float dx = s->x + (range[z] + BEHIND) * ux - at[0], dy = s->y + (range[z] + BEHIND) * uy - at[1];
        if (sqrtf(dx * dx + dy * dy) >= BAND)
            continue;
        float a = 1.0f / (ALONG * ALONG), b = 1.0f / (ALONG * ALONG + WIDE * range[z] * WIDE * range[z]);
        float l = a * (dx * ux + dy * uy), q = b * (-dx * uy + dy * ux);
        out.xx += a * ux * ux + b * uy * uy;
        out.xy += (a - b) * ux * uy;
        out.yy += a * uy * uy + b * ux * ux;
        out.x += l * ux - q * uy;
        out.y += l * uy + q * ux;
    }
    return out;
}

find_says find_from(find_says says, const float from[2], const float to[2])
{
    float dx = from[0] - to[0], dy = from[1] - to[1];
    says.x += says.xx * dx + says.xy * dy;
    says.y += says.xy * dx + says.yy * dy;
    return says;
}

static float within(float v, float most) { return v > most ? most : v < -most ? -most : v; }

void find_step(find_erg *e, const find_says *says, int n, const float told[2], float dt)
{
    float xx = STIFF, xy = 0.0f, yy = STIFF, x = 0.0f, y = 0.0f;
    for (int i = 0; i < n; i++) {
        xx += says[i].xx;
        xy += says[i].xy;
        yy += says[i].yy;
        x += says[i].x;
        y += says[i].y;
    }
    float det = xx * yy - xy * xy;     /* at least STIFF squared */
    float fix[2] = {(yy * x - xy * y) / det, (xx * y - xy * x) / det};
    for (int i = 0; i < 2; i++) {
        e->speed[i] = within(e->speed[i] + GAIN_SPEED * fix[i], FASTEST) * 0.98f;
        e->at[i] += GAIN * fix[i] + (e->speed[i] + told[i]) * dt;
    }
}
