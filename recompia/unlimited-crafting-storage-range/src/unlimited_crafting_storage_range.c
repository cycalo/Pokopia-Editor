/* Unlimited Storage Range for Recompia (Modtopia code mod), called Unlimited Crafting Storage Range before 1.3.0. GPL-3.0-or-later.
 *
 * The same mod as the emulator version (mods/unlimited-crafting-storage-range: an IPS patch), rebuilt on Modtopia. Every
 * code patch of the IPS is a take_over hook point here (mod.toml). Since 1.2.0 one library runs on game
 * 2.0.1 (main build 76a489f3bd3642fa, the one the emulator version targets) and 3.0.0 (24b7f2793553d9d2): layout.h has the
 * places that differ. The addresses and offsets in the comments here are 2.0.1's.
 *
 * Crafting stations use the boxes in a 9-entry list on the player (P+0xAABC, 8 bytes each: u32 packed grid position,
 * u16 storage index, u8 storage kind, u8 flags). The game fills it with a scan of the one-block ring around the station
 * (main+0x7514E0, at most 4 boxes). After that scan this mod turns the list into "whole kind" entries:
 *   index 0xFFFE = every placed box of that kind, index 0xFFFD = nothing (a second box of a kind already covered),
 * and adds one box of a kind when none stands next to the station. The two slot-range functions the craft code uses
 * (count: main+0x5B1C84, check / take: main+0x2EE4BC) are taught those two indexes: the caller gets the slot range of
 * all boxes of the kind. Kinds 1 (20-slot boxes, chests, crates) and 2 (the big storage box) are the storage boxes.
 * Kinds 27 and 28 are the Portal Pods: shared storage, every pod opens the same 80 slots (the range functions ignore
 * the index for them), so their entries are left alone and one placed pod is added when none stands next to the station.
 *
 * Hook points:
 *   scan_local    main+0x7504F0, right after the station's own scan (station x19)
 *   scan_shared   main+0x7505E8, right after the scan for a station in use by a player (station x20, flag w21, player w19)
 *   range_count   main+0x5B1C84, entry: (x0 pool, w1 kind, w2 index, w3, x4 *start, x5 *count) -> slot array
 *   range_take    main+0x2EE4BC, entry: (w0 kind, w1 index, x2 *start, x3 *count) -> 1 for a known kind
 *
 * Cooking (1.3.0) knows no boxes at all: its ingredient menu is the bag screen in a "pick one" mode, and it takes what was
 * picked out of the bag. While that menu is open this mod shows it a list of its own instead of the bag: every cooking
 * ingredient in the bag and in the placed boxes, one slot each. Only the cooking menu sees the list, the bag itself is
 * never changed by it. Picks are kept by the game as item + slot, so the list uses slots 0, 1, 2... like a bag.
 *   cook_state    main+0xE5F340, entry: (x0 cooking menu, w1 new state): 2 = the ingredient menu opens
 *   cook_guide    main+0xE606C0, entry: (x0 cooking menu): runs after every change of state
 *   cook_first, cook_filter, cook_pick   after the menu's three bag slot reads (x0 slot, w20 number, x19 cooking menu)
 *   cook_cell     main+0xFE4AD4, after the bag screen's slot read for a cell (x0 slot, w26 number)
 *   cook_open, cook_rows, cook_pages   after the bag screen's reads of the bag's size (w0)
 *   cook_dishes   main+0xE609D4, after counting how many dishes the bag is good for (w0; the ingredients at sp+0x18)
 *   cook_take     main+0x758388, entry: (x0 station, w1 item, w2 count, w3 bag slot, w4 a guest's request): takes an ingredient
 *
 * The 3D printer (1.4.0) counts its Pokemetal in the bag at five places and takes it at one, all its own code. After each
 * count the boxes are added, and the payment comes out of the boxes before the game takes the rest from the bag.
 *   print_list    main+0xF7C6B4, after the count for a photo in the printer's list (w0): can it be printed
 *   print_ask     main+0x1024188, after the count for a photo of a thing that is being printed already
 *   print_open    main+0x10246A0, after the count when the "how many" window opens
 *   print_confirm main+0x1021E30, after the count when the number is chosen
 *   print_start   main+0x7FA514, after the last count, when the printer starts
 *   print_pay     main+0x7FA548, before the payment (x1: the item and the count to take)
 */
#include <modtopia/modtopia.h>

#include <stdatomic.h>
#include <stdint.h>
#include <string.h>

#include "layout.h"

MT_DECLARE_MOD()

#define LIST_N     9
#define ALL        0xFFFE
#define NONE       0xFFFD

static const MtHost *H;
static MtMod *M;
static uint64_t MAIN;
static _Atomic uint16_t g_extent[3];   /* per kind: highest placed instance + 1 (read by the range hooks on any thread) */

/* ---------------------------------------------------------------- guest memory */
static int rd(uint64_t a, void *out, size_t n) { return a && H->mem_read(a, out, n) == MT_OK; }
static uint64_t r64(uint64_t a) { uint64_t v = 0; return rd(a, &v, 8) ? v : 0; }
static uint16_t r16(uint64_t a) { uint16_t v = 0; return rd(a, &v, 2) ? v : 0; }
static uint8_t r8(uint64_t a) { uint8_t v = 0; return rd(a, &v, 1) ? v : 0; }
static void w16(uint64_t a, uint16_t v) { H->mem_write(a, &v, 2); }
static void w32(uint64_t a, uint32_t v) { H->mem_write(a, &v, 4); }

static uint64_t call_abs(uint64_t fn, uint64_t x0, uint64_t x1, uint64_t x2, uint64_t x3) {
    MtCall c = {{x0, x1, x2, x3}, {{0}}};
    if (!fn || H->call_guest(fn, &c) != MT_OK) return 0;
    return c.x[0];
}
static uint64_t call(uint64_t fn, uint64_t x0, uint64_t x1, uint64_t x2, uint64_t x3) {
    return call_abs(MAIN + fn, x0, x1, x2, x3);
}

/* The storage kind a gimmick reports (vfunc 0x270: the one the game's add-box function writes to the list). */
static uint32_t gimmick_kind(uint64_t g) {
    uint64_t vt = r64(g);
    return vt ? (uint32_t)call_abs(r64(vt + VF_KIND), g, 0, 0, 0) & 0xFF : 0;
}

/* The player whose list the station fills: the local one (flag bit 0), or a remote player by index. */
static uint64_t list_owner(uint64_t station, uint32_t flag, uint32_t who) {
    uint64_t holder = r64(MAIN + G_HOLDER);
    if (!holder) return 0;
    if (!(flag & 1)) return call(F_PLAYER_BY_IDX, holder, (uint64_t)(int64_t)(int8_t)who, 0, 0);
    if ((r16(station + 10) & 0x2000) && (call(F_IS_GUEST, station, flag, who, 0) & 1)) return r64(holder + H_PLAYER + 8);
    return r64(holder + H_PLAYER);
}

/* The gimmick standing at a grid position (the game's std::map of gimmicks by position), 0 if none. */
static uint64_t gimmick_at(uint64_t key) {
    uint64_t mgr = r64(MAIN + G_MGR);
    if (!mgr) return 0;
    uint64_t header = mgr + GIMMICK_MAP, node = r64(header), best = header;
    for (int depth = 0; node && depth < 64; depth++) {   /* lower_bound */
        if (r64(node + 0x20) >= key) best = node, node = r64(node);
        else node = r64(node + 8);
    }
    if (best == header || r64(best + 0x20) != key) return 0;
    return r64(best + 0x28);
}

/* ---------------------------------------------------------------- after the station's scan */
static void post(uint64_t station, uint32_t flag, uint32_t who) {
    flag &= 1;
    uint64_t P = list_owner(station, flag, who);
    if (!P) return;
    uint64_t list = P + LIST;
    static const uint8_t kinds[] = {1, 2, 27, 28};   /* boxes, big boxes, the two Portal Pod kinds */
    for (size_t k = 0; k < sizeof kinds; k++) {
        uint32_t kind = kinds[k];
        int shared = kind >= 27;
        uint32_t first = r16(MAIN + T_REGBASE + 2 * kind), n = r16(MAIN + T_NINST + 2 * kind);
        uint64_t root = r64(r64(MAIN + G_SAVE));
        if (!root) return;
        uint64_t reg = root + REGISTRY;

        int covered = 0;
        if (shared) {   /* any pod in the list already gives the shared range */
            for (int i = 0; i < LIST_N && !covered; i++) covered = r8(list + 8ull * i + 6) == kind;
        } else {
            uint32_t extent = 0;   /* highest placed instance + 1 */
            for (uint32_t i = 0; i < n; i++)
                if (r8(reg + 16ull * (first + i) + 0xE) & 1) extent = i + 1;
            atomic_store(&g_extent[kind], (uint16_t)extent);

            for (int i = 0; i < LIST_N; i++) {   /* entries of this kind: the first -> every box, the others -> nothing */
                uint64_t e = list + 8ull * i;
                if (r8(e + 6) != kind) continue;
                w16(e + 4, covered ? NONE : ALL);
                covered = 1;
            }
        }
        if (covered) continue;

        /* no box of this kind next to the station: add the first placed one the game accepts */
        for (uint32_t i = 0; i < n && !covered; i++) {
            uint64_t r = reg + 16ull * (first + i);
            if (!(r8(r + 0xE) & 1)) continue;
            uint64_t key = r16(r + 8) | (uint64_t)r16(r + 0xA) << 16 | (uint64_t)r16(r + 0xC) << 32;
            uint64_t g = gimmick_at(key);
            if (!g || gimmick_kind(g) != kind) continue;
            call(F_ADD_BOX, station, g, flag, who);
            for (int j = 0; j < LIST_N; j++) {
                uint64_t e = list + 8ull * j;
                if (r8(e + 6) != kind) continue;
                if (!shared) w16(e + 4, ALL);
                covered = 1;
                break;
            }
        }
    }
}

static int h_scan_local(MtHookCtx *c, void *u) {
    (void)u;
    post(H->reg_get(c, 19), 1, 0xFF);
    return MT_CONTINUE;
}
static int h_scan_shared(MtHookCtx *c, void *u) {
    (void)u;
    post(H->reg_get(c, 20), (uint32_t)H->reg_get(c, 21), (uint32_t)H->reg_get(c, 19));
    return MT_CONTINUE;
}

/* ---------------------------------------------------------------- the slot ranges
 * For an entry of ours the caller gets the range of every box of the kind (or none), written here. The game's own
 * function still runs, for index 0, for its result and anything else it does, but writes its range to SCRATCH. */
static int ours(uint32_t kind, uint32_t index) { return (kind == 1 || kind == 2) && (index == ALL || index == NONE); }
static void give_range(uint32_t kind, uint32_t index, uint64_t start, uint64_t count) {
    uint32_t size = r16(MAIN + T_SIZE + 2 * kind);
    w32(start, r16(MAIN + T_BASE + 2 * kind));
    w32(count, index == ALL ? size * atomic_load(&g_extent[kind]) : 0);
}
static int h_range_count(MtHookCtx *c, void *u) {
    (void)u;
    uint32_t kind = (uint32_t)H->reg_get(c, 1) & 0xFF, index = (uint32_t)H->reg_get(c, 2) & 0xFFFF;
    if ((uint32_t)H->reg_get(c, 2) > 0xFFFF || !ours(kind, index)) return MT_CONTINUE;
    give_range(kind, index, H->reg_get(c, 4), H->reg_get(c, 5));
    H->reg_set(c, 2, 0);
    H->reg_set(c, 4, MAIN + SCRATCH);
    H->reg_set(c, 5, MAIN + SCRATCH + 4);
    return MT_CONTINUE;
}
static int h_range_take(MtHookCtx *c, void *u) {
    (void)u;
    uint32_t kind = (uint32_t)H->reg_get(c, 0) & 0xFF, index = (uint32_t)H->reg_get(c, 1) & 0xFFFF;
    if ((uint32_t)H->reg_get(c, 1) > 0xFFFF || !ours(kind, index)) return MT_CONTINUE;
    give_range(kind, index, H->reg_get(c, 2), H->reg_get(c, 3));
    H->reg_set(c, 1, 0);
    H->reg_set(c, 2, MAIN + SCRATCH + 8);
    H->reg_set(c, 3, MAIN + SCRATCH + 12);
    return MT_CONTINUE;
}

/* ---------------------------------------------------------------- cooking */
#define SLOT       16        /* a bag or storage slot: +0 vtable, +8 u32 item word (ID in bits 0..12, colours above), +0xC u8 count */
#define BAG_SLOTS  130
#define VIEW_MAX   120       /* the bag screen's grid: 4 pages of 30 */
#define PICKING    2         /* the cooking menu's state while the ingredient menu is open */

typedef struct {
    uint64_t ctx;            /* the cooking menu this list is for, 0: none */
    uint64_t slots;          /* game memory: VIEW_MAX slots */
    uint32_t n;
    uint16_t use_slot;       /* the bag slot in use before: the menu's cursor writes over it */
} View;
static View g_view[2];       /* per local player; written on the game's UI thread */
static uint64_t g_heap;      /* the memory manager the lists came from */
static _Atomic int g_cooking = 1, g_printing = 1;
static _Atomic signed char g_ingredient[8192];   /* per item: 0 not looked up yet, 1 an ingredient, -1 not one */
static atomic_flag g_lock = ATOMIC_FLAG_INIT;
static uint32_t g_total[8192];                   /* under g_lock */
static uint8_t g_top[8192];                      /* under g_lock: the largest single stack */

static uint64_t save_root(void) { return r64(r64(MAIN + G_SAVE)); }

static int is_ingredient(uint32_t id) {
    if (!id || id > ITEM_MAX) return 0;
    signed char known = atomic_load(&g_ingredient[id]);
    if (known) return known > 0;
    uint64_t mgr = r64(MAIN + G_TABLES), t = mgr && (uint32_t)r64(mgr + TABLE_N) > (TABLE_ITEM - 0x10) / 8 ? r64(mgr + TABLE_ITEM) : 0;
    if (!t) return 0;
    uint64_t rows = call_abs(r64(r64(t) + 0x38), t, 0, 0, 0);
    uint64_t row = rows ? call_abs(r64(r64(rows) + 0x30), rows, id, 0, 0) : 0;
    uint64_t rec = row ? r64(row + 8) : 0;
    int yes = rec && (r16(rec + ITEM_FLAGS) >> 2 & 1);
    if (rec) atomic_store(&g_ingredient[id], (signed char)(yes ? 1 : -1));
    return yes;
}

/* Every placed box (the kinds crafting uses), one run of slots at a time. fn returns 0 to stop. */
typedef int (*SlotsFn)(uint64_t slots, uint32_t n, void *user);
static void each_box(SlotsFn fn, void *user) {
    static const uint8_t kinds[] = {1, 2, 27, 28};
    uint64_t root = save_root();
    if (!root) return;
    uint64_t reg = root + REGISTRY;
    for (size_t k = 0; k < sizeof kinds; k++) {
        uint32_t kind = kinds[k], size = r16(MAIN + T_SIZE + 2 * kind);
        uint32_t first = r16(MAIN + T_REGBASE + 2 * kind), n = r16(MAIN + T_NINST + 2 * kind);
        uint64_t store = 0, at = MAIN + SCRATCH + 0x10;
        for (uint32_t i = 0; i < n; i++) {
            if (!(r8(reg + 16ull * (first + i) + 0xE) & 1)) continue;
            if (!store) {   /* where the kind's slots are: the game's own answer for its first box */
                MtCall c = {{root + POOL, kind, 0, 0, at, at + 4}, {{0}}};
                if (H->call_guest(MAIN + F_SLOT_RANGE, &c) != MT_OK || !c.x[0]) break;
                store = c.x[0] + (uint64_t)SLOT * (uint32_t)r64(at);
            }
            if (!fn(store + (kind >= 27 ? 0 : (uint64_t)SLOT * size * i), size, user)) return;
            if (kind >= 27) break;   /* every pod holds the same slots */
        }
    }
}

typedef struct { uint8_t b[SLOT]; } SlotData;
static uint32_t slot_word(const SlotData *s) { uint32_t w; memcpy(&w, s->b + 8, 4); return w & 0x7FFFFFFF; }
#define CHUNK 32
static int add_slots(uint64_t slots, uint32_t n, void *user) {   /* adds plain (not coloured) items to g_total */
    (void)user;
    SlotData s[CHUNK];
    for (uint32_t i = 0; i < n; i += CHUNK) {
        uint32_t m = n - i < CHUNK ? n - i : CHUNK;
        if (!rd(slots + (uint64_t)SLOT * i, s, m * sizeof *s)) return 1;
        for (uint32_t j = 0; j < m; j++) {
            uint32_t id = slot_word(&s[j]), c = s[j].b[12];
            if (!id || id > ITEM_MAX || !c) continue;
            g_total[id] += c;
            if (c > g_top[id]) g_top[id] = (uint8_t)c;
        }
    }
    return 1;
}
static uint64_t bag_of(uint32_t player) { return call(F_BAG, player, 0, 0, 0); }
/* Counts the bag and every box into g_total: hold g_lock. */
static uint64_t count_all(uint32_t player) {
    memset(g_total, 0, sizeof g_total);
    memset(g_top, 0, sizeof g_top);
    uint64_t bag = bag_of(player);
    if (bag) add_slots(bag, BAG_SLOTS, NULL);
    each_box(add_slots, NULL);
    return bag;
}
static int allowed(_Atomic int *setting) { return atomic_load(setting) && !(call(F_IS_VISITOR, 0, 0, 0, 0) & 1); }
static int cooking_on(void) { return allowed(&g_cooking); }
static void lock(void) { while (atomic_flag_test_and_set_explicit(&g_lock, memory_order_acquire)) {} }
static void unlock(void) { atomic_flag_clear_explicit(&g_lock, memory_order_release); }

static uint32_t ctx_player(uint64_t ctx) { return r8(ctx + 0xF4) ? 1 : 0; }
static View *view_of(uint64_t ctx) {
    if (!ctx) return NULL;
    View *v = &g_view[ctx_player(ctx)];
    return v->ctx == ctx ? v : NULL;
}

static int view_memory(void) {
    uint64_t heap = r64(r64(MAIN + G_HEAP));
    if (!heap) return 0;
    if (g_heap == heap) return 1;
    uint64_t tag = MAIN + SCRATCH + 0x20, none = 0, kind = 0x35;   /* as the cooking menu's own lists */
    H->mem_write(tag, &kind, 8);
    H->mem_write(tag + 8, &none, 8);
    MtCall c = {{heap, 3, 2 * VIEW_MAX * SLOT, 16, tag}, {{0}}};
    if (H->call_guest(MAIN + F_ALLOC, &c) != MT_OK || !c.x[0]) return 0;
    for (int i = 0; i < 2; i++) g_view[i].slots = c.x[0] + (uint64_t)i * VIEW_MAX * SLOT;
    g_heap = heap;
    return 1;
}

static void view_open(uint64_t ctx) {
    uint32_t p = ctx_player(ctx);
    View *v = &g_view[p];
    v->ctx = 0;
    if (!cooking_on() || !view_memory()) return;
    lock();
    uint64_t bag = count_all(p), vtable = bag ? r64(bag) : 0;
    if (vtable) {
        static SlotData s[VIEW_MAX];
        memset(s, 0, sizeof s);
        uint32_t n = 0;
        for (uint32_t id = 1; id <= ITEM_MAX && n < VIEW_MAX; id++) {
            if (!g_total[id] || !is_ingredient(id)) continue;
            uint32_t most = g_top[id] > 99 ? g_top[id] : 99;
            memcpy(s[n].b + 8, &id, 4);
            s[n++].b[12] = (uint8_t)(g_total[id] < most ? g_total[id] : most);
        }
        for (uint32_t i = 0; i < VIEW_MAX; i++) memcpy(s[i].b, &vtable, 8);
        if (H->mem_write(v->slots, s, sizeof s) == MT_OK) {
            v->n = n;
            v->use_slot = r16(save_root() + USE_SLOT + 2 * p);
            v->ctx = ctx;
        }
    }
    unlock();
}

static int h_cook_state(MtHookCtx *c, void *u) {
    (void)u;
    if ((uint32_t)H->reg_get(c, 1) == PICKING) view_open(H->reg_get(c, 0));
    return MT_CONTINUE;
}
static int h_cook_guide(MtHookCtx *c, void *u) {
    (void)u;
    uint64_t ctx = H->reg_get(c, 0);
    View *v = view_of(ctx);
    if (!v || (uint32_t)r64(ctx + 8) == PICKING) return MT_CONTINUE;
    v->ctx = 0;   /* the ingredient menu has closed */
    uint64_t root = save_root();
    if (root) w16(root + USE_SLOT + 2 * (uint32_t)(v - g_view), v->use_slot);
    return MT_CONTINUE;
}

static uint64_t view_slot(const View *v, uint32_t i) { return i < v->n ? v->slots + (uint64_t)SLOT * i : 0; }
static int h_cook_slot(MtHookCtx *c, void *u) {
    (void)u;
    View *v = view_of(H->reg_get(c, 19));
    uint32_t i = (uint32_t)H->reg_get(c, 20) & 0xFFFF;
    if (v && i < VIEW_MAX) H->reg_set(c, 0, view_slot(v, i));   /* 120 to 129, the row below the grid, is the bag's own */
    return MT_CONTINUE;
}

/* The list a bag screen shows: only when the cooking menu's filter was given to it (screen +0xE8, its argument +0xF0). */
static View *view_of_screen(uint64_t screen) {
    if (!screen || r8(screen + 0x168) || r64(screen + 0xE8) != MAIN + F_INGREDIENT_OK) return NULL;
    return view_of(r64(screen + 0xF0));
}
static View *view_of_panel(uint64_t panel) { return panel && !r8(panel + 0xC0) ? view_of_screen(r64(panel + 0xB0)) : NULL; }
static int panel_reg(void) { return !strcmp(H->game_version, "3.0.0") ? 19 : 20; }
static int h_cook_cell(MtHookCtx *c, void *u) {
    (void)u;
    View *v = view_of_panel(H->reg_get(c, panel_reg()));
    if (v) H->reg_set(c, 0, view_slot(v, (uint32_t)H->reg_get(c, 26) & 0xFFFF));
    return MT_CONTINUE;
}
static int size_hook(MtHookCtx *c, View *v) {   /* as many pages of 30 as the list needs */
    if (v) H->reg_set(c, 0, v->n <= 30 ? 30 : (v->n + 29) / 30 * 30);
    return MT_CONTINUE;
}
static int h_cook_open(MtHookCtx *c, void *u) { (void)u; return size_hook(c, view_of_screen(H->reg_get(c, 19))); }
static int h_cook_rows(MtHookCtx *c, void *u) { (void)u; return size_hook(c, view_of_panel(H->reg_get(c, 20))); }
static int h_cook_pages(MtHookCtx *c, void *u) { (void)u; return size_hook(c, view_of_panel(H->reg_get(c, 19))); }

static int h_cook_dishes(MtHookCtx *c, void *u) {
    (void)u;
    uint64_t sp = H->reg_get(c, MT_REG_SP), list = r64(sp + 0x18), n = r64(sp + 0x20);
    if (!list || !n || n > 16 || !cooking_on()) return MT_CONTINUE;
    uint32_t ids[16], most = 0xFFFF;
    for (uint64_t i = 0; i < n; i++) ids[i] = (uint32_t)r64(list + SLOT * i + 8) & 0x1FFF;
    lock();
    count_all((H->reg_get(c, 19) & 0xFF) ? 1 : 0);
    for (uint64_t i = 0; i < n; i++) {
        uint32_t each = 0;
        for (uint64_t j = 0; j < n; j++) each += ids[j] == ids[i];
        if (ids[i] && g_total[ids[i]] / each < most) most = g_total[ids[i]] / each;
    }
    unlock();
    H->reg_set(c, 0, most);
    return MT_CONTINUE;
}

typedef struct { uint32_t id, left; } Take;
static int take_slots(uint64_t slots, uint32_t n, void *user) {
    Take *t = user;
    SlotData s[CHUNK];
    for (uint32_t i = 0; i < n && t->left; i += CHUNK) {
        uint32_t m = n - i < CHUNK ? n - i : CHUNK;
        if (!rd(slots + (uint64_t)SLOT * i, s, m * sizeof *s)) return 1;
        for (uint32_t j = 0; j < m && t->left; j++) {
            if (slot_word(&s[j]) != t->id || !s[j].b[12]) continue;
            uint32_t have = s[j].b[12], k = have < t->left ? have : t->left;
            uint64_t at = slots + (uint64_t)SLOT * (i + j);
            uint8_t rest = (uint8_t)(have - k);
            if (!rest) {   /* as the game empties a slot: no item, bit 31 stays */
                uint32_t w;
                memcpy(&w, s[j].b + 8, 4);
                w32(at + 8, w & 0x80000000u);
            }
            H->mem_write(at + 0xC, &rest, 1);
            t->left -= k;
        }
    }
    return t->left != 0;
}
static int h_cook_take(MtHookCtx *c, void *u) {   /* boxes first, the game takes the rest from the bag */
    (void)u;
    Take t = {(uint32_t)H->reg_get(c, 1) & 0x1FFF, (uint32_t)H->reg_get(c, 2)};
    if ((H->reg_get(c, 4) & 1) || !t.id || !t.left || t.left > 0xFFFF || !cooking_on()) return MT_CONTINUE;
    each_box(take_slots, &t);
    if (!t.left) return MT_HANDLED;
    H->reg_set(c, 2, t.left);
    return MT_CONTINUE;
}

/* ---------------------------------------------------------------- the 3D printer */
typedef struct { uint32_t id, n; } Count;
static int count_slots(uint64_t slots, uint32_t n, void *user) {
    Count *t = user;
    SlotData s[CHUNK];
    for (uint32_t i = 0; i < n; i += CHUNK) {
        uint32_t m = n - i < CHUNK ? n - i : CHUNK;
        if (!rd(slots + (uint64_t)SLOT * i, s, m * sizeof *s)) return 1;
        for (uint32_t j = 0; j < m; j++)
            if (slot_word(&s[j]) == t->id) t->n += s[j].b[12];
    }
    return 1;
}
static int add_boxes(MtHookCtx *c, uint64_t item) {   /* w0: how many of the item the bag holds (the game reads 16 bits) */
    Count t = {(uint32_t)item & 0x1FFF, (uint32_t)H->reg_get(c, 0) & 0xFFFF};
    if (!t.id || t.id > ITEM_MAX || !allowed(&g_printing)) return MT_CONTINUE;
    each_box(count_slots, &t);
    H->reg_set(c, 0, t.n < 0xFFFF ? t.n : 0xFFFF);
    return MT_CONTINUE;
}
static int h_print_list(MtHookCtx *c, void *u) { (void)u; return add_boxes(c, r16(H->reg_get(c, MT_REG_SP) + 0x10)); }
static int h_print_ask(MtHookCtx *c, void *u) { (void)u; return add_boxes(c, r16(H->reg_get(c, 29) - 8)); }
static int h_print_open(MtHookCtx *c, void *u) { (void)u; return add_boxes(c, r16(H->reg_get(c, 29) - 0x10)); }
static int h_print_confirm(MtHookCtx *c, void *u) { (void)u; return add_boxes(c, r16(H->reg_get(c, 19) + 0x40)); }
static int h_print_start(MtHookCtx *c, void *u) { (void)u; return add_boxes(c, H->reg_get(c, 22)); }
static int h_print_pay(MtHookCtx *c, void *u) {   /* with 0 left to take the game's function does nothing and reports it all taken */
    (void)u;
    uint64_t cost = H->reg_get(c, 1);
    Take t = {r16(cost + 8) & 0x1FFF, r16(cost + 0xC)};
    if (!t.id || !t.left || !allowed(&g_printing)) return MT_CONTINUE;
    each_box(take_slots, &t);
    w16(cost + 0xC, (uint16_t)t.left);
    return MT_CONTINUE;
}

static void read_config(MtMod *m, const char *key, void *u) {
    (void)m, (void)key, (void)u;
    atomic_store(&g_cooking, H->config_bool(M, "cooking") != 0);
    atomic_store(&g_printing, H->config_bool(M, "printing") != 0);
}

/* ---------------------------------------------------------------- entry */
MT_EXPORT int mod_init(const MtHost *host, MtMod *mod) {
    H = host, M = mod;
    if (!layout_set(H->game_version)) {
        mt_logf(H, M, MT_LOG_ERROR, "made for game 2.0.1 and 3.0.0, not %s", H->game_version ? H->game_version : "?");
        return MT_ERR;
    }
    MAIN = H->module_base("main");
    if (!MAIN) {
        H->log(M, MT_LOG_ERROR, "no main module");
        return MT_ERR;
    }
    read_config(M, NULL, NULL);
    H->on_config_changed(M, read_config, NULL);
    static const struct { const char *point; MtHookFn fn; } hooks[] = {
        {"scan_local", h_scan_local}, {"scan_shared", h_scan_shared},
        {"range_count", h_range_count}, {"range_take", h_range_take},
        {"cook_state", h_cook_state}, {"cook_guide", h_cook_guide}, {"cook_first", h_cook_slot}, {"cook_filter", h_cook_slot},
        {"cook_pick", h_cook_slot}, {"cook_cell", h_cook_cell}, {"cook_open", h_cook_open}, {"cook_rows", h_cook_rows},
        {"cook_pages", h_cook_pages}, {"cook_dishes", h_cook_dishes}, {"cook_take", h_cook_take},
        {"print_list", h_print_list}, {"print_ask", h_print_ask}, {"print_open", h_print_open},
        {"print_confirm", h_print_confirm}, {"print_start", h_print_start}, {"print_pay", h_print_pay},
    };
    for (size_t i = 0; i < sizeof hooks / sizeof hooks[0]; i++) {
        int rc = H->hook(M, hooks[i].point, hooks[i].fn, NULL);
        if (rc != MT_OK) {
            mt_logf(H, M, MT_LOG_ERROR, "cannot hook %s (%d)", hooks[i].point, rc);
            return MT_ERR;
        }
    }
    mt_logf(H, M, MT_LOG_INFO, "ready for game %s: crafting, cooking and 3D printing use every storage box, at any distance", H->game_version);
    return MT_OK;
}
