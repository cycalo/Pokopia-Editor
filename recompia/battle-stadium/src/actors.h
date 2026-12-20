/* The Pokemon on the field: copies the mod makes of residents and opponents.
 * The game has 15 places for Pokemon that do not live in the town (numbers 0x400 to 0x40E, five groups of three). A copy uses one of them,
 * so the real resident stays where it is. Two copies of one species need different groups: each place on the field has its own. */
#pragma once
#include "game.h"

#define FANS        3
#define PLACES      (4 + FANS)   /* 0, 1 the player's side, 2, 3 the opponent's, then those who watch: they share the fifth group */
#define TEMP_FIRST  0x400
#define TEMP_COUNT  15
#define FORMS_MAX   512

typedef struct {
    uint64_t ptr;            /* the character, 0: nobody */
    uint16_t handle, form, number, set;
    int shown;               /* its model and animations are loaded */
    V3f home, at;            /* where it stands, where it is now (a lunge moves it) */
    float yaw;
    uint64_t since, shown_at;
    uint16_t act;            /* the action last started */
    uint64_t act_at;
} Actor;
static Actor g_actor[PLACES];
static _Atomic uint64_t g_frozen[PLACES];   /* the same pointers, for the AI hook on other threads */
static uint8_t g_next_number[PLACES];              /* which of a group's three numbers is next */

/* ---------------------------------------------------------------- which Pokemon a form is */
#define ROWS_MAX 0x400
static uint16_t g_row_of[FORMS_MAX], g_row_form[ROWS_MAX];
static int g_rows_known;
static int rows_load(void) {
    static uint16_t number[FORMS_MAX];
    if (g_rows_known) return 1;
    for (uint32_t i = 1; i < ROWS_MAX; i++) {
        uint64_t d = table_row(T_RESIDENTS, i, ROW_DEFAULT);
        uint16_t f = d && d != MAIN + ROW_DEFAULT ? r16(d + 6) : 0, n = f ? r16(d + 0x12) : 0;
        if (!f || f >= FORMS_MAX) continue;
        g_row_form[i] = f;
        if (!g_row_of[f]) g_rows_known++;
        if (!g_row_of[f] || n < number[f]) g_row_of[f] = (uint16_t)i, number[f] = n;      /* a few have more rows, for the story: the lowest number is the plain one */
    }
    LOG("%d Pokemon in the game's table", g_rows_known);
    return g_rows_known > 0;
}
/* Has the player befriended it (in any town, also a special one of its kind)? */
static int befriended(uint16_t form) {
    uint64_t s = save_root(), who[2] = {0};
    for (uint32_t n = 1; s && form && n < ROWS_MAX; n++) if (g_row_form[n] == form && rd(s + S_FRIENDS + (n + 4ull) * 0x180 + 8, who, 16) && (who[0] | who[1])) return 1;
    return 0;
}

/* ---------------------------------------------------------------- the save's rows of the 15 places, kept and put back
 * Every table of the save root with a row for each number (0x41A rows, number n at row n + 4), found by their vtables: the game writes to
 * most of them when a Pokemon appears, moves or goes. A row begins with its table's vtable, so a table in another place is noticed. */
static const struct { uint32_t at, size; } KEEP[] = {
    {S_FRIENDS, 0x180}, {S_MET, 0x40}, {0x72EA0, 0x38}, {0x81450, 0x10}, {0x855F0, 0x18}, {0x8B860, 0x20}, {0x93BA0, 0x38}, {0xA2150, 0x610}, {0x22FEF0, 0x30}, {0x23C3D0, 0x10},
    {0x240570, 0x20}, {0x2488B0, 0x10}, {0x24CA50, 0x10}, {0x250BF0, 0x20}, {S_HOME, 0x10}, {0x75FB58, 0x48}, {0x7722A8, 0x48}, {0x7849F8, 0x48}, {0x797148, 0x48}, {0x7A9898, 0x80},
    {0x7CA598, 0x20}, {S_AI, 0x1E0}, {0x84D998, 0x10}, {0x851B38, 0x10}, {S_STATUS, 0x30}, {0x8621C0, 0x10}, {0x867020, 0x10}, {0x86B1C0, 0x10},
};
#define KEEPS (int)(sizeof KEEP / sizeof KEEP[0])
#define KEEP_ROW 0x610                  /* the largest row */
static uint8_t g_kept[TEMP_COUNT * 0x1000];
static int g_kept_ok;
static uint64_t keep_row(uint64_t s, int k, int i) { return s + KEEP[k].at + (uint64_t)(TEMP_FIRST + 4 + i) * KEEP[k].size; }
static int rows_keep(void) {            /* 1: kept; 0: the save is not as expected, or the game itself uses one of the places */
    uint64_t s = save_root();
    size_t at = 0;
    g_kept_ok = 0;
    if (!s) return 0;
    for (int k = 0; k < KEEPS; k++)
        for (int i = 0; i < TEMP_COUNT; i++, at += KEEP[k].size) {
            uint64_t vt = r64(s + KEEP[k].at);
            if (at + KEEP[k].size > sizeof g_kept || !rd(keep_row(s, k, i), g_kept + at, KEEP[k].size)) return 0;
            if (vt < MAIN || vt >= MAIN + 0x4000000 || memcmp(g_kept + at, &vt, 8)) { WARN("the save's table at 0x%X is not as expected", KEEP[k].at); return 0; }
        }
    for (int i = 0; i < TEMP_COUNT; i++) {
        uint16_t who = r16(s + S_STATUS + (uint64_t)(TEMP_FIRST + 4 + i) * 0x30 + 0x24);
        if (who) { WARN("the game uses place 0x%X itself: Pokemon %u", TEMP_FIRST + i, who); return 0; }
    }
    return g_kept_ok = 1;
}
static int rows_put_back(void) {        /* the number of rows that had changed, -1: failed */
    uint64_t s = save_root();
    const uint8_t *p = g_kept;
    uint8_t now[KEEP_ROW];
    int n = 0;
    if (!g_kept_ok || !s) return -1;
    for (int k = 0; k < KEEPS; k++)
        for (int i = 0; i < TEMP_COUNT; i++, p += KEEP[k].size) {
            uint64_t a = keep_row(s, k, i);
            if (!rd(a, now, KEEP[k].size)) return -1;
            if (memcmp(now, p, KEEP[k].size)) { n++; if (!wr(a, p, KEEP[k].size)) return -1; }
        }
    return n;
}

/* ---------------------------------------------------------------- one copy */
static int actor_there(const Actor *a) {
    return a->ptr && r64(a->ptr) == MAIN + VT_RESIDENT && r16(a->ptr + C_ID) == a->handle && r8(a->ptr + C_MODE) != 8;
}
static void actor_remove(int i) {
    Actor *a = &g_actor[i];
    if (actor_there(a)) FN(FN_REMOVE, chars(), a->ptr, 0, 0);
    atomic_store(&g_frozen[i], 0);
    memset(a, 0, sizeof *a);
}
/* action: what it appears with (864: out of its Poke Ball), 0 none */
static int actor_spawn(int i, uint16_t form, V3f p, float yaw, uint16_t action) {
    Actor *a = &g_actor[i];
    uint16_t row = form < FORMS_MAX ? g_row_of[form] : 0, number = (uint16_t)(i < 4 ? TEMP_FIRST + i * 3 + g_next_number[i] : TEMP_FIRST + 12 + i - 4), none = 0;
    uint64_t s = save_root(), mgr = chars(), me[2] = {0}, zero = 0;
    float pos[4] = {p.x, p.y, p.z, 1.0f};
    uint8_t owner = 0xFF;
    if (a->ptr) actor_remove(i);
    if (!row || !s || !mgr) return 0;
    g_next_number[i] = (uint8_t)((g_next_number[i] + 1) % 3);
    wr(s + S_STATUS + (number + 4ull) * 0x30 + 0x24, &none, 2);      /* the place counts as free */
    uint64_t x3 = scratch(pos, 16), x5 = scratch(me, 16), x6 = scratch(&owner, 1), o = scratch(&owner, 1), home = scratch(&zero, 8);
    uint64_t empty = r64(MAIN + PP_ZERO_HOME), vec = r64(MAIN + PP_ZERO_VEC);
    args((const uint64_t[]){action, 0, 0, o, empty ? empty : home, vec ? vec + 0x30 : x5, 0, 0}, 8);
    Ret r = CALL(MAIN + FN_CREATE, yaw, mgr, 0, row, x3, number, x5, x6, 0);
    if (!r.ok || !r.x0) { WARN("form %u (Pokemon %u, place 0x%X) was not created", form, row, number); return 0; }
    a->ptr = r.x0, a->handle = r16(r.x0 + C_ID), a->form = form, a->number = number, a->home = a->at = p, a->yaw = yaw, a->since = ms_now(), a->set = 0xFFFF;
    atomic_store(&g_frozen[i], r.x0);
    LOG("place %d: form %u, Pokemon %u, number 0x%X, handle 0x%X at %llx (asked for action %u)", i, form, r16(r.x0 + C_ROW), r16(r.x0 + C_ROW + 2), a->handle, (unsigned long long)r.x0, action);
    return 1;
}
static int package_ready(uint16_t pkg) {
    uint64_t g = r64(MAIN + P_PACKAGES);
    return g && pkg && FN(FN_PKG_READY, g + 0x8E040, pkg).x0 & 1;
}
static int actor_loaded(Actor *a) {
    uint64_t d = table_row(T_FORMS, a->form, DEF_DEFAULT), g = r64(MAIN + P_PACKAGES);
    if (!d || !g) return 0;
    uint16_t anim = r16(g + 0x8E040 + 0x6458 + 2ull * r16(d + 0xE6));
    return package_ready(r16(d + 0xD4)) && package_ready(anim);
}
static uint16_t actor_body(Actor *a) {
    uint64_t s = r64(a->ptr + C_BODY);
    uint16_t v = s ? r16(s + 0x18) : 0xFFFF;
    return v < BODIES ? v : 0xFFFF;
}
static uint64_t body_ptr(uint16_t n) { uint64_t t = r64(MAIN + P_BODIES); return t && n < BODIES ? r64(t + 0x58 + 8ull * n) : 0; }
static uint16_t action_motion(uint16_t act) {
    uint64_t db = r64(MAIN + P_DB), t = db ? r64(r64(db + 0x10 + 8ull * T_ACTIONS) + 0x10) : 0, recs = t ? r64(t + 0x10) : 0;
    uint64_t rec = recs && act && act < 1100 ? r64(recs + 8ull * act) : 0, d = rec ? r64(rec + 8) : 0;
    uint16_t m = d ? r16(d) : 0;
    return m < 2000 ? m : 0;
}
static int actor_has(Actor *a, uint16_t act) {  /* is the action's motion among its own? Not known while its body loads: 1 */
    uint64_t b = body_ptr(actor_body(a)), set = b ? r64(b + B_MOTIONS) : 0, list = set ? r64(set + 0xC8) : 0;
    uint32_t n = set ? r32(set + 0xD0) : 0;
    uint16_t m = action_motion(act);
    if (!m || !list || !n || n > 2000) return m != 0;
    static uint64_t recs[2000];
    if (!rd(list, recs, n * 8)) return 1;
    for (uint32_t i = 0; i < n; i++) { uint64_t d = recs[i] ? r64(recs[i] + 8) : 0; if (d && r16(d + 0x3A) == m) return 1; }
    return 0;
}
static void actor_break_off(Actor *a, uint16_t act) {   /* most motions cannot be broken off at first, and the next would be refused: back to standing (its motion 1) */
    uint16_t n = actor_body(a), m = action_motion(act);
    uint64_t b = body_ptr(n), set = b ? r64(b + B_MOTIONS) : 0, list = set ? r64(set + 0xC8) : 0, rec, d;
    if (!list || r32(set + 0xD0) < 2 || (FN(FN_MAY_PLAY, n, m, 0).x0 & 1)) return;
    if (!(rec = r64(list + 8)) || !(d = r64(rec + 8))) return;
    uint16_t key = r16(d + 0x28);
    if (key < 2000 && r16(set + 0xD4 + 2ull * key) == 1) FN(FN_PLAY, b + B_PLAYER, key, 0);
}
static uint16_t actor_action(Actor *a) { uint64_t c = r64(a->ptr + C_ACTIONS); return c ? r16(c + 0x984) : 0; }
static int actor_act(int i, uint16_t act) {   /* ends what it does and starts this: 1 started */
    Actor *a = &g_actor[i];
    if (!actor_there(a)) return 0;
    uint16_t cur = actor_action(a);
    uint64_t c = r64(a->ptr + C_ACTIONS);
    if (c && cur && cur != 100 && cur != 101 && cur != 103 && cur != 318) FN(FN_END_ACTION, c, 1);
    actor_break_off(a, act);
    int ok = (int)(CALL(vfn(a->ptr, V_ACTION), 0, a->ptr, act, 0, 0, 1, 0, 0, 0).x0 & 1);
    if (ok) a->act = act, a->act_at = ms_now();
    return ok;
}
static void actor_move(int i, V3f p, int at_once) {
    Actor *a = &g_actor[i];
    float pos[4] = {p.x, p.y, p.z, 1.0f};
    if (!actor_there(a)) return;
    CALL(vfn(a->ptr, V_SET_POS), 0, a->ptr, scratch(pos, 16), (uint64_t)at_once);
    a->at = p;
}
static void actor_face(int i, float yaw) {
    Actor *a = &g_actor[i];
    if (!actor_there(a)) return;
    CALL(vfn(a->ptr, V_SET_YAW), yaw, a->ptr);
    a->yaw = yaw;
}
static void actors_tick(void) {
    for (int i = 0; i < PLACES; i++) {
        Actor *a = &g_actor[i];
        if (!a->ptr) continue;
        if (!actor_there(a)) {
            WARN("place %d: form %u is gone", i, a->form);
            atomic_store(&g_frozen[i], 0);
            memset(a, 0, sizeof *a);
            continue;
        }
        if (!a->shown && actor_loaded(a)) {
            a->shown = 1, a->shown_at = ms_now();
            LOG("place %d: form %u loaded after %llu ms, body %u, action %u", i, a->form, (unsigned long long)(a->shown_at - a->since), actor_body(a), actor_action(a));
        }
    }
}
/* The copies have no will of their own: their AI does not run */
static int h_ai(MtHookCtx *c, void *u) {
    (void)u;
    for (int i = 0; i < PLACES; i++) {
        uint64_t p = atomic_load_explicit(&g_frozen[i], memory_order_relaxed);
        if (p && r64(H->reg_get(c, 0) + 8) == p) return MT_HANDLED;
    }
    return MT_CONTINUE;
}
