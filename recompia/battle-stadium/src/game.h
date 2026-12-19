/* The game as this mod sees it: memory, calls, the places in main (game 3.0.0, build 24b7f2793553d9d2).
 * Addresses come from docs/mappings of Modtopia (2.0.1) lined up with 3.0.0, and from reading the 3.0.0 code; see README.md. */
#pragma once
#include <modtopia/modtopia.h>

#include <math.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const MtHost *H;
static MtMod *M;
static uint64_t MAIN;
#define LOG(...) mt_logf(H, M, MT_LOG_INFO, __VA_ARGS__)
#define WARN(...) mt_logf(H, M, MT_LOG_WARN, __VA_ARGS__)

enum {
    /* pointers in main */
    PP_CHARS      = 0x35FA538,   /* [[main + this]] + 0x10 = the character manager */
    PP_SAVE       = 0x35FA568,   /* [[main + this]] = the save root */
    PP_ZERO_HOME  = 0x35FA540,   /* [main + this] = an empty u16[3] (no habitat) */
    PP_ZERO_VEC   = 0x35F9820,   /* [main + this] + 0x30 = (0, 0, 0, 1) */
    P_FIND_MGR    = 0x36E3E70,   /* [main + this] = what FN_FIND wants; + 0x38 = the player */
    P_DB          = 0x36E3E38,   /* [main + this] = the data tables: + 0x2E50 how many, table i at + 0x10 + 8 * i */
    P_GAME        = 0x36E3C50,   /* [main + this] = the game manager */
    P_WORLD       = 0x3671FD8,   /* [main + this] = the blocks */
    P_PACKAGES    = 0x36E3C78,   /* [main + this] + 0x8E040 = the animation package manager */
    P_RESOURCES   = 0x3732800,   /* [main + this] = the resource manager */
    PP_MENUS      = 0x35FA898,   /* [[main + this]] = the menu manager */
    PP_TWO_COPIES = 0x35FAB00,   /* [[main + this]] u8 1 = the blocks are kept twice */
    PP_MUSIC      = 0x35FAA00,   /* [[main + this]] + 0x10 = the music: 16 layers of 0x20 at + 0x88, the highest one in use plays */
    PP_EFFECTS    = 0x35FA930,   /* [[main + this]] = the effects: 2048 places of 0x90 at + 0xA0A0; + 0x52 u16 which, + 0x70 bit 31 in use */
    P_TALK        = 0x36E7FF8,   /* [main + this] = the talk controller */
    ROW_DEFAULT   = 0x373AC30,   /* main + this: the data of a record that has none of its own */
    DEF_DEFAULT   = 0x373B9BC,
    GFX_POOL_VT   = 0x350CCF0,
    /* functions */
    FN_CREATE     = 0x2EC940,    /* creates a creature; see actor_spawn */
    FN_REMOVE     = 0x2B58A8,    /* (character manager, actor, 0, 0) */
    FN_PUT_AT     = 0x29BF00,    /* (s0 yaw, character, x1 position, 1, 1, 1, 0, 0, 0; 0 on the stack) */
    FN_SET_BLOCK  = 0x14A5A0,    /* (world, x, y, z, id, colour, x6 how, 0) */
    FN_EFFECT     = 0xAE338,     /* (x0 its handle goes here, effect, x2 position, x3 rotation, x4 size, 0, 0, 0; three bytes on the stack) */
    FN_EFFECT_END = 0xAEE10,     /* (x0 its handle, w1 1 = at once, 0 = it fades) */
    FN_EFFECT_PUT = 0xAEF10,     /* (x0 its handle, x1 position, x2 rotation, x3 size) */
    FN_END_ACTION = 0x2A5724,    /* (action controller, 1) */
    FN_MAY_PLAY   = 0x7A0260,    /* (u16 body, u32 motion) -> 1: it may start now (0 also while the one playing cannot be broken off yet) */
    FN_PLAY       = 0x758D9C,    /* (body + B_PLAYER, w1 the motion's key, 0): starts it at once */
    FN_PKG_READY  = 0x98C530,    /* (package manager, w1 package) -> 1 */
    FN_COINS_SET  = 0x6C00DC,    /* (_, w1 amount) */
    FN_MUSIC_CUE  = 0xEEA18,     /* (track) -> the hash of its state */
    FN_MUSIC_SET  = 0x109900,    /* (music, layer, track and how, 0) */
    FN_MUSIC_PICK = 0x105B94,    /* (s0 -1, s1 -1, music, 0, 0): plays what the layers say now */
    FN_SOUND      = 0xEEF64,     /* (w0 its number): plays one of the game's sounds, the same wherever the player is */
    /* tables */
    T_RESIDENTS   = 0x53,        /* per town Pokemon (its number in the save = the row): + 6 u16 its form, + 0x12 u16 a number of its own */
    T_FORMS       = 0x111,       /* per form: + 0xD4 u16 model package, + 0xE6 u16 animation resource */
    T_ACTIONS     = 0x11F,       /* per action: u16 + 0 its first motion */
    /* the save root */
    S_FRIENDS     = 0x120,       /* + (n + 4) * 0x180: what the player knows of Pokemon n; + 8 = who befriended it (16 bytes, 0: nobody) */
    S_MET         = 0x62820,     /* + (n + 4) * 0x40: + 0x38 when it was last met */
    S_AI          = 0x7D28D8,    /* + (n + 4) * 0x1E0 */
    S_STATUS      = 0x855CE0,    /* + (n + 4) * 0x30: + 0x10 position, + 0x20 yaw, + 0x24 u16 which Pokemon it is */
    S_HOME        = 0x258F30,    /* + (n + 4) * 0x10 */
    S_COINS       = 0x75F794,    /* u32 Life Coins */
    /* a character */
    C_ID          = 0x2A10,      /* u16 its handle */
    C_ACTIONS     = 0x19D8,      /* [..] = its action controller; + 0x984 u16 the action playing */
    C_BODY        = 0x19D0,      /* [..] + 0x18 u16 the number of its body */
    C_MODE        = 0x1FF1,      /* u8: 8 = being removed */
    C_FORM        = 0x3BFC,      /* u16 a resident's form */
    C_ROW         = 0x3C68,      /* u16 which Pokemon; + 2 its number (0x400 and up: not a resident) */
    /* a body: what moves a character's model */
    P_BODIES      = 0x36EE2A8,   /* [main + this] + 0x58 + 8 * n = body n, 0 while it loads */
    BODIES        = 0x8F,
    B_PLAYER      = 0x1B0,
    B_MOTIONS     = 0x260,       /* [..] + 0xC8 its motions, + 0xD0 u32 how many, + 0xD4 u16 the place of each key; a motion: [+ 8] + 0x28 u16 its key, + 0x3A u16 its number for all */
    P_FORM_NOW    = 0x6874,      /* the player: u16 0 = human */
    V_POSITION    = 0x10,        /* vfuncs: -> x0 the position (3 floats) */
    V_YAW         = 0x18,        /* -> s0 */
    V_SET_POS     = 0x130,       /* (x1 position, w2 1 = at once) */
    V_SET_YAW     = 0x150,       /* (s0) */
    V_ACTION      = 0x350,       /* (x1 action, 0, 0, 1, 0, 0, 0) -> 1 started */
    VT_RESIDENT   = 0x3399840,
};

/* ---------------------------------------------------------------- memory */
static int rd(uint64_t a, void *out, size_t n) { return a && H->mem_read(a, out, n) == MT_OK; }
static int wr(uint64_t a, const void *in, size_t n) { return a && H->mem_write(a, in, n) == MT_OK; }
static uint64_t r64(uint64_t a) { uint64_t v = 0; return rd(a, &v, 8) ? v : 0; }
static uint32_t r32(uint64_t a) { uint32_t v = 0; return rd(a, &v, 4) ? v : 0; }
static uint16_t r16(uint64_t a) { uint16_t v = 0; return rd(a, &v, 2) ? v : 0; }
static uint8_t r8(uint64_t a) { uint8_t v = 0; return rd(a, &v, 1) ? v : 0; }
static uint64_t vfn(uint64_t obj, uint32_t off) { uint64_t vt = r64(obj); return vt ? r64(vt + off) : 0; }
static uint64_t ms_now(void) { return H->time_ns() / 1000000; }
static float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

/* ---------------------------------------------------------------- calls
 * Only inside the player's update hook (tick_begin .. tick_end). The guest stack pointer is moved down for that time, so that the space
 * below it holds arguments passed on the stack (args) and small structures (scratch): nothing of the game's lives there. */
#define SCRATCH_SIZE 0x1000
static MtHookCtx *g_ctx;
static uint64_t g_sp, g_sp_was, g_scratch;
static int tick_begin(MtHookCtx *c) {
    g_sp_was = H->reg_get(c, MT_REG_SP);
    g_sp = (g_sp_was - SCRATCH_SIZE) & ~15ull;
    if (H->reg_set(c, MT_REG_SP, g_sp) != MT_OK) return 0;
    g_ctx = c, g_scratch = g_sp + 0x80;
    return 1;
}
static void tick_end(MtHookCtx *c) { H->reg_set(c, MT_REG_SP, g_sp_was); g_ctx = NULL; }
static uint64_t scratch(const void *v, size_t n) {   /* a copy in guest memory, until the end of this tick */
    uint64_t a = g_scratch;
    if (a + n + 16 > g_sp + SCRATCH_SIZE) a = g_sp + 0x80;
    g_scratch = (a + n + 15) & ~15ull;
    wr(a, v, n);
    return a;
}
static void args(const uint64_t *v, int n) { wr(g_sp, v, (size_t)n * 8); }   /* the arguments after the eighth */
typedef struct { uint64_t x0; float s0, s1, s2; int ok; } Ret;
static Ret callx(uint64_t addr, const uint64_t *x, int n, float s0) {
    MtCall c;
    Ret r = {0};
    memset(&c, 0, sizeof c);
    for (int i = 0; i < n; i++) c.x[i] = x[i];
    memcpy(c.v[0], &s0, 4);
    if (!g_ctx || !addr || H->call_guest(addr, &c) != MT_OK) return r;
    r.x0 = c.x[0], r.ok = 1;
    memcpy(&r.s0, c.v[0], 4), memcpy(&r.s1, c.v[0] + 4, 4), memcpy(&r.s2, c.v[0] + 8, 4);
    return r;
}
#define CALL(addr, s0, ...) callx(addr, (const uint64_t[]){__VA_ARGS__}, (int)(sizeof((const uint64_t[]){__VA_ARGS__}) / 8), s0)
#define FN(fn, ...) CALL(MAIN + (fn), 0.0f, __VA_ARGS__)

/* ---------------------------------------------------------------- the player, tables */
static uint64_t player(void) { uint64_t g = r64(MAIN + P_FIND_MGR); return g ? r64(g + 0x38) : 0; }
static uint64_t chars(void) { uint64_t g = r64(r64(MAIN + PP_CHARS)); return g ? g + 0x10 : 0; }
static uint64_t save_root(void) { return r64(r64(MAIN + PP_SAVE)); }
static int online(void) { uint64_t g = r64(MAIN + P_GAME); return g ? r8(g + 0xB0) & 7 : 0; }
static int world_up(void) { uint64_t g = r64(MAIN + P_GAME); return g && r32(g + 0xAC) != 0; }
static int game_menu_open(void) {
    uint64_t m = r64(r64(MAIN + PP_MENUS)), x = m ? r64(m + 0x10F8) : 0;
    return m && ((x && r64(x + 8)) || r64(m + 0x1248));
}
static uint64_t table_row(uint32_t table, uint32_t row, uint32_t fallback) {   /* a record's data */
    uint64_t db = r64(MAIN + P_DB), t, sub;
    if (!db) return 0;
    t = r64(db + (r32(db + 0x2E50) <= table ? 0 : 8ull * table) + 0x10);
    if (!t) return 0;
    sub = CALL(vfn(t, 0x38), 0, t, 0).x0;
    if (!sub) return 0;
    uint64_t rec = CALL(vfn(sub, 0x30), 0, sub, row).x0;
    if (!rec) return 0;
    uint64_t d = r64(rec + 8);
    return d ? d : MAIN + fallback;
}

/* ---------------------------------------------------------------- places: cells of 100, the middle of the world at 1024 */
typedef struct { float x, y, z; } V3f;
static V3f cell_pos(float x, float y, float z) { V3f p = {x * 100.0f - 102400.0f, y * 100.0f, z * 100.0f - 102400.0f}; return p; }
static int char_pos(uint64_t ch, V3f *p, float *yaw) {
    uint64_t a = CALL(vfn(ch, V_POSITION), 0, ch).x0;
    if (!a || !rd(a, p, 12)) return 0;
    Ret r = CALL(vfn(ch, V_YAW), 0, ch);
    if (yaw) *yaw = r.s0;
    return r.ok;
}
static int player_put(uint64_t P, V3f p, float yaw) {
    float v[4] = {p.x, p.y, p.z, 1.0f};
    args((const uint64_t[]){0}, 1);
    return CALL(MAIN + FN_PUT_AT, yaw, P, scratch(v, 16), 1, 1, 1, 0, 0, 0).ok;
}

/* ---------------------------------------------------------------- blocks */
static uint32_t cell_get(int x, int y, int z) {   /* the 3 bytes of a cell: block id in bits 0..10. All ones: not loaded */
    uint64_t w = r64(MAIN + P_WORLD), map = w ? r64(w + 0x6000030) : 0, cells = w ? r64(w + 0x6000018) : 0;
    if (!map || !cells || (x | z) & ~2047 || y & ~127) return 0xFFFFFFFF;
    uint16_t slot = 0xFFFF;
    if (!rd(map + 2ull * (uint64_t)((x >> 5) + (z >> 5) * 64), &slot, 2) || slot > 0xFF) return 0xFFFFFFFF;
    uint8_t c[3];
    if (!rd(cells + slot * 0x60000ull + 3ull * (uint64_t)((y << 10) | ((z & 31) << 5) | (x & 31)), c, 3)) return 0xFFFFFFFF;
    return c[0] | (uint32_t)c[1] << 8 | (uint32_t)c[2] << 16;
}
static int cell_set(int x, int y, int z, uint16_t block) {   /* block: its number, the paint colour in bits 11..15; 0 = air */
    uint8_t how[0x18] = {0};
    const float none = -1.0f;
    const uint16_t flags = 0x1B | 1 << 13, breaker = 0xFF;   /* bit 13: no drops, no rewards, nothing sent to other players */
    memcpy(how, &none, 4), memcpy(how + 0xE, &flags, 2), how[0x12] = 0xFF, memcpy(how + 0x16, &breaker, 2);
    uint64_t w = r64(MAIN + P_WORLD);
    return w && FN(FN_SET_BLOCK, w, (uint32_t)x, (uint32_t)y, (uint32_t)z, block & 0x7FF, block >> 11, scratch(how, sizeof how), 0).ok;
}

/* Empties a cell. The game leaves the paint of a painted block there: that goes too */
static uint32_t cell_clear(int x, int y, int z) {      /* what is left: 0 */
    static const uint8_t NONE[3];
    uint32_t v = cell_get(x, y, z);
    if (!v || v == 0xFFFFFFFF) return v;
    if (v & 0x7FF) cell_set(x, y, z, 0), v = cell_get(x, y, z);
    if (v && !(v & 0xFF07FF)) {
        uint64_t w = r64(MAIN + P_WORLD), map = r64(w + 0x6000030), part, cells, at = 3ull * (uint64_t)((y << 10) | ((z & 31) << 5) | (x & 31));
        uint16_t slot = 0xFFFF;
        if (!rd(map + 2ull * (uint64_t)((x >> 5) + (z >> 5) * 64), &slot, 2) || slot > 0xFF) return v;
        part = w + 0x6001038 + slot * 0xC040ull, cells = r64(part);
        if (cells != r64(w + 0x6000018) + slot * 0x60000ull) return v;
        wr(cells + at, NONE, 3);
        if (r8(r64(MAIN + PP_TWO_COPIES)) && (cells = r64(part + 8))) wr(cells + at, NONE, 3);
        v = cell_get(x, y, z);
    }
    return v;
}

/* ---------------------------------------------------------------- effects, coins */
/* Every effect gets an end: many of the game's go on until they are stopped */
#define FX_MAX 64
static struct { uint16_t handle, id; uint64_t end; } g_fx[FX_MAX];
static int effect_there(int i) {        /* the place may be somebody else's by now */
    uint64_t m = r64(r64(MAIN + PP_EFFECTS)), e = m + 0xA0A0 + g_fx[i].handle * 0x90ull;
    return m && g_fx[i].handle < 0x800 && r16(e + 0x52) == g_fx[i].id && r32(e + 0x70) >> 31;
}
static void effect_stop(int i, int at_once) {
    if (g_fx[i].end && effect_there(i)) FN(FN_EFFECT_END, scratch(&g_fx[i].handle, 4), at_once);
    g_fx[i].end = 0;
}
static void effects_tick(int all) {
    uint64_t now = ms_now();
    for (int i = 0; i < FX_MAX; i++) if (g_fx[i].end && (all || now >= g_fx[i].end)) effect_stop(i, all);
}
typedef struct { float pos[4], rot[4], scale[4]; } FxPlace;
static FxPlace fx_place(V3f p, float yaw, float size) { return (FxPlace){{p.x, p.y, p.z, 1.0f}, {0, sinf(yaw / 2), 0, cosf(yaw / 2)}, {size, size, size, 1.0f}}; }
static int effect(uint32_t id, V3f p, float yaw, float size, int ms) {     /* its number + 1 for effect_move, 0: not made */
    FxPlace a = fx_place(p, yaw, size);
    args((const uint64_t[]){0, 0, 0}, 3);
    uint32_t h = 0xFFFF;
    int k = 0;
    for (int i = 0; i < FX_MAX; i++) { if (!g_fx[i].end) { k = i; break; } if (g_fx[i].end < g_fx[k].end) k = i; }
    if (g_fx[k].end) effect_stop(k, 1);
    uint64_t out = scratch(&h, 4);
    if (!FN(FN_EFFECT, out, id, scratch(a.pos, 16), scratch(a.rot, 16), scratch(a.scale, 16), 0, 0, 0).ok) return 0;
    g_fx[k].handle = r16(out), g_fx[k].id = (uint16_t)id;
    if (g_fx[k].handle >= 0x800) return 0;
    g_fx[k].end = ms_now() + (uint64_t)ms;
    return k + 1;
}
static void effect_move(int n, V3f p, float yaw, float size) {
    FxPlace a = fx_place(p, yaw, size);
    if (n > 0 && g_fx[n - 1].end && effect_there(n - 1)) FN(FN_EFFECT_PUT, scratch(&g_fx[n - 1].handle, 4), scratch(a.pos, 16), scratch(a.rot, 16), scratch(a.scale, 16));
}
/* ---------------------------------------------------------------- music: a layer over the town's own, nothing of it is saved */
#define MUSIC_LAYER 13
static int g_music;                     /* the track that plays for us, 0 none */
static uint64_t music_player(void) { uint64_t o = r64(r64(MAIN + PP_MUSIC)); return o ? o + 0x10 : 0; }
static void music_stop(void) {
    static const uint8_t EMPTY[0x1D] = {[0x12] = 0x80, [0x13] = 0xBF};
    uint64_t m = music_player(), a = m + 0x88 + MUSIC_LAYER * 0x20;
    if (!g_music || !m) { g_music = 0; return; }
    if (r16(a) == g_music) {
        const float end = -1.0f;
        MtCall c;
        memset(&c, 0, sizeof c);
        wr(a, EMPTY, sizeof EMPTY);
        c.x[0] = m, memcpy(c.v[0], &end, 4), memcpy(c.v[1], &end, 4);
        if (g_ctx) H->call_guest(MAIN + FN_MUSIC_PICK, &c);
    }
    g_music = 0;
}
static void music_play(uint16_t track) {
    struct { uint16_t id, no; float out, in, from, to; uint32_t kind, cue; uint8_t a, pad[3], how, more, b, pad2; } q = {.id = track, .out = 0.6f, .in = 0.2f, .from = 0, .to = -1.0f, .how = 5};
    uint64_t m = music_player();
    _Static_assert(offsetof(__typeof__(q), cue) == 0x18 && offsetof(__typeof__(q), how) == 0x20, "a music request");
    if (!m || g_music == track) return;
    q.cue = (uint32_t)FN(FN_MUSIC_CUE, track).x0;
    if (FN(FN_MUSIC_SET, m, MUSIC_LAYER, scratch(&q, sizeof q), 0).ok) g_music = track;
}
static uint32_t coins_get(void) { uint64_t s = save_root(); return s ? r32(s + S_COINS) : 0; }
static int coins_add(uint32_t n) {
    uint32_t was = coins_get();
    return save_root() && FN(FN_COINS_SET, 0, was + n).ok && coins_get() != was;
}

/* ---------------------------------------------------------------- graphics memory (see "room" in Play as Pokemon): MB that textures of 1.4 MB find free, -1 not known */
static int gfx_room_mb(void) {
    uint64_t m = r64(MAIN + P_RESOURCES), dev = m ? r64(r64(m + 0xF0) + 0x18) : 0, pool = dev ? dev + 0x48B8 : 0;
    if (!pool || r64(pool) != MAIN + GFX_POOL_VT) return -1;
    uint64_t n = r64(pool + 0x30), pieces = 0;
    struct { uint64_t at, size, next; } b;
    int k = 0;
    for (; n && k < 0xC400 && rd(n, &b, sizeof b); k++, n = b.next) pieces += b.size / 1399296ull;
    return n ? -1 : (int)(pieces * 1399296ull >> 20);
}
static int loader_stuck(void) { uint64_t m = r64(MAIN + P_RESOURCES); return m && r32(m + 0x2C0) & 0x80000000u; }
