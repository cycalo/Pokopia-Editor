/* The stadium: blocks high above the town (build/arena_blocks.h, drawn by tools/make_arena.py), put there before a battle and taken away after it.
 * Only where every cell is empty, so there is nothing to put back but air. */
#pragma once
#include "game.h"
#include "arena_blocks.h"

static int g_ax, g_ay, g_az;        /* the middle of the pitch, in cells */
static int g_arena;                 /* it is there */

static V3f arena_pos(float x, float y, float z) { return cell_pos((float)g_ax + 0.5f + x, (float)g_ay + 1.0f + y, (float)g_az + 0.5f + z); }   /* from the middle, y 0 = on the pitch */

/* Is the room for it empty? Reads whole rows; margin: cells around it that must be empty too */
static int arena_room(int cx, int cy, int cz, int margin) {
    uint64_t w = r64(MAIN + P_WORLD), map = w ? r64(w + 0x6000030) : 0, cells = w ? r64(w + 0x6000018) : 0;
    int x0 = cx + ARENA_X0 - margin, x1 = cx + ARENA_X1 + margin, z0 = cz + ARENA_Z0 - margin, z1 = cz + ARENA_Z1 + margin, y0 = cy + ARENA_Y0 - margin, y1 = cy + ARENA_Y1;
    if (!map || !cells || x0 < 0 || z0 < 0 || x1 > 2047 || z1 > 2047 || y0 < 1 || y1 > 126) return 0;
    for (int zc = z0 >> 5; zc <= z1 >> 5; zc++) for (int xc = x0 >> 5; xc <= x1 >> 5; xc++) {
        uint16_t slot = 0xFFFF;
        uint8_t row[96];
        if (!rd(map + 2ull * (uint64_t)(xc + zc * 64), &slot, 2) || slot > 0xFF) return 0;   /* not loaded: cannot build there */
        int a = xc * 32 < x0 ? x0 & 31 : 0, b = xc * 32 + 31 > x1 ? x1 & 31 : 31;
        for (int z = zc * 32 < z0 ? z0 & 31 : 0; z <= (zc * 32 + 31 > z1 ? z1 & 31 : 31); z++)
            for (int y = y0; y <= y1; y++) {
                if (!rd(cells + slot * 0x60000ull + 3ull * (uint64_t)((y << 10) | (z << 5)), row, 96)) return 0;
                for (int x = a * 3; x < b * 3 + 3; x++) if (row[x]) return 0;
            }
    }
    return 1;
}
/* A place for it near a spot (cells), as close as possible, inside the island */
static int arena_find(int px, int pz) {
    for (int ring = 0; ring <= 14; ring++)
        for (int dz = -ring; dz <= ring; dz++) for (int dx = -ring; dx <= ring; dx++) {
            if (abs(dx) != ring && abs(dz) != ring) continue;
            int x = px + dx * 12, z = pz + dz * 12;
            if (x < 848 + 30 || x > 1215 - 30 || z < 848 + 24 || z > 1215 - 24) continue;
            for (int y = 112; y >= 100; y -= 4) if (arena_room(x, y, z, 3)) { g_ax = x, g_ay = y, g_az = z; return 1; }
        }
    return 0;
}
static int arena_build(void) {
    int n = 0;
    if (g_arena) return 1;
    g_arena = 1;
    for (size_t i = 0; i < sizeof ARENA / sizeof ARENA[0]; i++)
        for (int k = 0; k < ARENA[i].n; k++) n += cell_set(g_ax + ARENA[i].x + k, g_ay + ARENA[i].y, g_az + ARENA[i].z, ARENA[i].block);
    LOG("stadium built at %d %d %d: %d of %d blocks", g_ax, g_ay, g_az, n, ARENA_CELLS);
    return n == ARENA_CELLS;
}
/* How many of its cells are still not empty: 0 when it is gone */
static int arena_remove(void) {
    int left = 0;
    if (!g_arena) return 0;
    for (size_t i = 0; i < sizeof ARENA / sizeof ARENA[0]; i++)
        for (int k = 0; k < ARENA[i].n; k++) {
            int x = g_ax + ARENA[i].x + k, y = g_ay + ARENA[i].y, z = g_az + ARENA[i].z;
            if (cell_clear(x, y, z)) left++;
        }
    LOG("stadium removed, %d cells left", left);
    if (!left) g_arena = 0;
    return left;
}
