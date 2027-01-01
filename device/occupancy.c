/* See occupancy.h. The constants are those of sim/world.py; tests/test_occupancy.py compares the two. */
#include "occupancy.h"

#include <math.h>
#include <stddef.h>

#define CELL 0.1f
#define FOV 0.78539816f               /* 45 degrees */
#define RANGE 3.5f
#define ERG_R 0.18f
#define KEEP 0.97f
#define L_HIT 1.5f
#define L_FREE (-1.0f)
#define L_MAX 4.0f

void occ_init(occ_sensor *s, float x, float y, float height, float yaw)
{
    static const float part[OCC_RAYS] = {-0.33f, 0.0f, 0.33f};
    s->x = x;
    s->y = y;
    s->height = height;
    for (int z = 0; z < OCC_ZONES; z++) {
        float off = ((z + 0.5f) / OCC_ZONES - 0.5f) * FOV;
        s->mid[z][0] = cosf(yaw + off);
        s->mid[z][1] = sinf(yaw + off);
        s->up[z] = sinf(off);
        s->flat[z] = cosf(off);
        for (int q = 0; q < OCC_RAYS; q++) {
            float a = yaw + off + part[q] * FOV / OCC_ZONES;
            s->dir[z][q][0] = cosf(a);
            s->dir[z][q][1] = sinf(a);
        }
    }
}

void occ_columns(const occ_sensor *s, const int16_t mm[64], const uint8_t status[64], float low, float high,
                 float range[OCC_ZONES], uint8_t nothing[OCC_ZONES])
{
    for (int c = 0; c < OCC_ZONES; c++) {
        float best = RANGE, seen = 0.0f;
        nothing[c] = 1;
        for (int row = 0; row < OCC_ZONES; row++) {
            int k = row * OCC_ZONES + c;
            if ((status[k] != 5 && status[k] != 9) || mm[k] <= 0)
                continue;
            float r = mm[k] * 0.001f, z = s->height + r * s->up[row], along = r * s->flat[row];
            if (along > seen)
                seen = along;
            if (z >= low && z <= high && along < best) {
                best = along;
                nothing[c] = 0;
            }
        }
        if (nothing[c])
            best = seen;
        range[c] = best < 0.02f ? 0.02f : best > RANGE ? RANGE : best;
    }
}

static float squared(float x, float y) { return x * x + y * y; }

void occ_evidence(const occ_sensor *s, const float range[OCC_ZONES], const uint8_t nothing[OCC_ZONES], const float erg[2], uint8_t *cells)
{
    const float half = sinf(FOV / OCC_ZONES / 2);
    for (int z = 0; z < OCC_ZONES; z++) {
        float r = range[z];
        int hit = !nothing[z];
        if (hit && erg != NULL) {
            float near = ERG_R + 0.05f + r * half;
            if (squared(s->x + r * s->mid[z][0] - erg[0], s->y + r * s->mid[z][1] - erg[1]) < near * near)
                hit = 0;
        }
        for (int q = 0; q < OCC_RAYS; q++)
            for (int k = 0; k < OCC_STEPS; k++) {
                float along = (k + 0.5f) * 0.05f;
                int free_here = along < r - 0.08f, hit_here = hit && fabsf(along - r - 0.05f) < 0.05f;
                if (!free_here && !hit_here) {
                    if (along > r + 0.1f)
                        break;
                    continue;
                }
                float x = s->x + along * s->dir[z][q][0], y = s->y + along * s->dir[z][q][1];
                int ix = (int)floorf(x / CELL), iy = (int)floorf(y / CELL);
                if (ix < 0 || ix >= OCC_NX || iy < 0 || iy >= OCC_NY)
                    continue;
                cells[iy * OCC_NX + ix] |= (uint8_t)(hit_here ? OCC_HIT : OCC_FREE);
            }
    }
}

void occ_pack(const uint8_t *cells, uint8_t message[OCC_MESSAGE])
{
    for (int i = 0; i < OCC_MESSAGE; i++)
        message[i] = 0;
    for (int c = 0; c < OCC_CELLS; c++)
        message[c / 4] |= (uint8_t)((cells[c] & 3) << (2 * (c % 4)));
}

void occ_add(const uint8_t message[OCC_MESSAGE], uint8_t *cells)
{
    for (int c = 0; c < OCC_CELLS; c++)
        cells[c] |= (uint8_t)((message[c / 4] >> (2 * (c % 4))) & 3);
}

void occ_update(float *logodds, const uint16_t *which, int n, const uint8_t *cells, const float erg[2])
{
    for (int i = 0; i < n; i++) {
        int c = which[i];
        float l = logodds[i];
        if (cells[c] & OCC_HIT)
            l += L_HIT;
        else if (cells[c] & OCC_FREE)
            l += L_FREE;
        else
            l *= KEEP;
        if (erg != NULL && squared((c % OCC_NX + 0.5f) * CELL - erg[0], (c / OCC_NX + 0.5f) * CELL - erg[1]) < (ERG_R + 0.1f) * (ERG_R + 0.1f))
            l = 0.0f;
        logodds[i] = l > L_MAX ? L_MAX : l < -L_MAX ? -L_MAX : l;
    }
}

float occ_probability(float logodds) { return 1.0f / (1.0f + expf(1.386f - logodds)); }
