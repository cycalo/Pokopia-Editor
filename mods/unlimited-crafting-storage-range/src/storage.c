/* Unlimited Storage Range, emulator / Switch version: crafting, cooking and the 3D printer use every storage box, at any distance.
 *
 * The same thing the Recompia mod does (recompia/unlimited-crafting-storage-range/src, where the game's side is explained), written
 * small: all of it has to fit in the unused end of main's last code page (2.5 KB). build_emulator.py compiles it, writes places.h
 * from the Recompia mod's layout.h, and points the game at it. There are no settings here: everything is always on.
 *
 *   BL places    the game's `bl` to a function of its own becomes a `bl` to ours, which takes the same arguments and calls the
 *                game's function itself. The at_ stubs at the end add a register the game has at hand there (the menu, the panel)
 *   entries      the first instruction (pacibsp) becomes a `b` to ours, which goes on at go_<name>: pacibsp and the rest
 *
 * Until 1.2 this was crafting only, in assembly (crafting.s). */
#include <stdint.h>
#include "places.h"   /* offsets in the game's structures; the F_ and G_ names are linker symbols */

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#define AT(type, base, offset) (*(type *)((u64)(base) + (offset)))
#define ALONE __attribute__((noinline))

typedef struct {     /* a bag or storage slot */
    u64 vtable;
    u32 word;        /* the item in bits 0..12, its colours above, bit 31 is the game's */
    union { u8 n; u16 cost; };   /* u8 in a slot; u16 in the stack the printer pays with */
} Slot;
typedef struct { Slot *slots; u64 n; } List;
typedef struct { u32 pos; u16 index; u8 kind, flags; } Entry;   /* the list of boxes a crafting station uses */

#define LIST_N    9
#define ALL       0xFFFE    /* as an entry's index: every placed box of the kind */
#define NONE      0xFFFD    /* none: another entry has the kind already */
#define BAG_SLOTS 130
#define VIEW_MAX  120       /* the bag screen's grid: 4 pages of 30 */
#define PICKING   2         /* the cooking menu's state while the ingredient menu is open */
typedef struct {
    u64 ctx;                /* the cooking menu this list is for, 0: none */
    u32 n;
    u16 size;               /* the bag size that gives it enough pages of 30 */
    u16 use_slot;           /* the bag slot in use before: the menu's cursor writes over it */
    Slot s[VIEW_MAX];
} View;
extern struct {             /* unused memory behind main's variables, 0 at start */
    u16 extent[4];          /* kinds 1 and 2: the last placed box + 1. The stubs know these places */
    View view[2];           /* per local player */
} ram;
_Static_assert(sizeof(View) == 1936 && __builtin_offsetof(View, size) == 12 && sizeof ram == 3880, "as in the stubs");

extern char G_SAVE[], GLOBALS[], TABLES[];
extern u32 F_IS_VISITOR(void);
extern void F_AFTER_A(void);
extern u64 F_IS_GUEST(u64 station), F_PLAYER_BY_IDX(u64 holder, int64_t index);
extern void F_ADD_BOX(u64 station, u64 gimmick, u32 flag, u32 who);
extern Slot *F_BAG(u32 player, u32, u32, u32);
extern Slot *go_count(u64 pool, u32 kind, u32 index, u32, u32 *start, u32 *count);
extern u32 F_COUNT(u64 player, Slot *item, u32, u32);
extern u32 F_PAY(u64 player, Slot *cost);
extern u32 F_DISHES(u32 player, List *, u32);
extern u64 go_state(u64 ctx, u32 state), go_guide(u64 ctx);
extern u64 go_take(u64 station, u32 item, u32 n, u32 slot, u64 guest, u32, u32);

static u64 save_root(void) { return *AT(u64 *, G_SAVE, 0); }

/* The storage kinds that count: 1 boxes, chests, crates; 2 big boxes; 27, 28 Portal Pods (every pod holds the same slots). */
#define EACH_KIND(k) (u32 k = 1; k <= 28; k = k == 2 ? 27 : k + 1)
#define POD(k) ((k) >= 27)
/* The placed containers: 16 bytes each, +8 x, y, z (u16), +0xE bit 0 placed. */
static ALONE u64 registry(u32 kind) { return save_root() + REGISTRY + 16 * AT(u16, TABLES, T_REGBASE + 2 * kind); }
static u32 registry_n(u32 kind) { return AT(u16, TABLES, T_NINST + 2 * kind); }

/* ---------------------------------------------------------------- crafting: the station's list of boxes */
static u64 gimmick_at(u64 e) {   /* what stands where a container is placed: the game's std::map by position */
    u64 key = (AT(u64, e, 8) & 0xFFFFFFFFFFFF), head = AT(u64, GLOBALS, G_MGR) + GIMMICK_MAP, best = head;
    for (u64 node = AT(u64, head, 0); node;) {
        int right = AT(u64, node, 0x20) < key;
        if (!right) best = node;
        node = AT(u64, node, 8 * right);
    }
    return best != head && AT(u64, best, 0x20) == key ? AT(u64, best, 0x28) : 0;
}
static ALONE int mark(Entry *list, u32 kind) {   /* the kind's first entry is every box of it, the others nothing. 0: has none */
    int have = 0;
    for (u32 i = 0; i < LIST_N; i++, list++)
        if (list->kind == kind) {
            if (!POD(kind)) list->index = have ? NONE : ALL;
            have = 1;
        }
    return have;
}
typedef u32 (*KindFn)(u64);
static ALONE void post(u64 station, u32 flag, u32 who) {   /* after the game's scan of the blocks around the station */
    u64 holder = AT(u64, GLOBALS, G_HOLDER), player;
    flag &= 1;
    if (!holder) return;
    if (!flag) player = F_PLAYER_BY_IDX(holder, (int8_t)who);
    else player = AT(u64, holder, H_PLAYER + (AT(u16, station, 10) & 0x2000 && F_IS_GUEST(station) & 1 ? 8 : 0));
    if (!player) return;
    Entry *list = (Entry *)(player + LIST);
    for EACH_KIND(kind) {
        int have = mark(list, kind);
        u64 e = registry(kind);
        for (u32 i = 0; i < registry_n(kind); i++, e += 16) {
            if (!(AT(u8, e, 0xE) & 1)) continue;
            if (!POD(kind)) ram.extent[kind] = i + 1;
            if (have) continue;   /* else: none of this kind is next to the station, add the first one the game accepts */
            u64 g = gimmick_at(e);
            if (!g || (u8)AT(KindFn, AT(u64, g, 0), VF_KIND)(g) != kind) continue;
            F_ADD_BOX(station, g, flag, who);
            have = mark(list, kind);
        }
    }
}
void scan_local(u64 station) {
    post(station, 1, 0xFF);
    F_AFTER_A();   /* the call this place had */
}
u64 scan_shared(u64 station, u32 flag, u32 who) {
    post(station, flag, who);
    return station;
}

/* ---------------------------------------------------------------- every slot of every box */
typedef struct {
    u32 id, total;     /* counts the item `id` ... */
    u32 left;          /* ... and takes this many of it */
} Job;

static ALONE void slots(Slot *s, u32 n, Job *j) {
    for (; n--; s++) {
        u32 id = s->word & 0x7FFFFFFF, have = s->n;
        if (!id || id != j->id || !have) continue;   /* a coloured item is another item */
        j->total += have;
        u32 k = have < j->left ? have : j->left;
        j->left -= k;
        s->n = have - k;
        if (k == have) s->word &= 0x80000000;   /* as the game empties a slot */
    }
}
static ALONE int boxes(Job *j) {   /* 0: a guest in Link Play. The host checks what the guest's own bag holds */
    if (F_IS_VISITOR() & 1) return 0;
    for EACH_KIND(kind) {
        u64 e = registry(kind);
        for (u32 i = 0; i < registry_n(kind); i++, e += 16) {
            if (!(AT(u8, e, 0xE) & 1)) continue;
            u32 start, size;
            Slot *all = go_count(save_root() + POOL, kind, i, 0, &start, &size);
            slots(all + start, size, j);
            if (POD(kind)) break;
        }
    }
    return 1;
}

/* ---------------------------------------------------------------- the 3D printer: five counts and one payment */
u32 print_count(u64 player, Slot *item, u32 a, u32 b) {
    Job j = {.id = item->word & 0x1FFF, .total = F_COUNT(player, item, a, b)};
    boxes(&j);
    return j.total;
}
u32 print_pay(u64 player, Slot *cost) {   /* with 0 left to take the game's function does nothing and reports it all taken */
    Job j = {.id = cost->word & 0x1FFF, .left = cost->cost};
    boxes(&j);
    cost->cost = j.left;
    return F_PAY(player, cost);
}

/* ---------------------------------------------------------------- cooking */
static ALONE u32 count(u32 player, u32 id) {   /* in the bag and the boxes */
    Job j = {.id = id};
    slots(F_BAG(player, 0, 0, 0), BAG_SLOTS, &j);
    boxes(&j);
    return j.total;
}
static ALONE View *view_of(u64 ctx) { return &ram.view[AT(u8, ctx, 0xF4) & 1]; }   /* of the menu's player */
#define USED(v) AT(u16, save_root(), USE_SLOT + 2 * ((v) != ram.view))

static void list(u64 ctx, u32 player, View *v) {   /* one stack per ingredient there is, in order of item ID (the game has 66) */
    typedef u64 *(*Fn)(u64 *, u64);
    u64 *rows = AT(u64 *, AT(u64, GLOBALS, G_TABLES), TABLE_ITEM);
    Slot *s = v->s;
    rows = AT(Fn, *rows, 0x38)(rows, 0);
    for (u32 id = 1; id <= ITEM_MAX; id++) {
        u64 *row = AT(Fn, *rows, 0x30)(rows, id);
        if (!row || !row[1] || !(AT(u16, row[1], ITEM_FLAGS) & 4)) continue;
        u32 n = count(player, id);
        if (!n) continue;
        s->vtable = F_BAG(player, 0, 0, 0)->vtable;
        s->word = id;
        s++->n = n < 99 ? n : 99;
    }
    v->n = s - v->s;
    v->size = (v->n + !v->n + 29) / 30 * 30;
    v->use_slot = USED(v);
    v->ctx = ctx;
}
u64 cook_state(u64 ctx, u32 state) {
    if (state == PICKING && !(F_IS_VISITOR() & 1)) list(ctx, AT(u8, ctx, 0xF4) & 1, view_of(ctx));
    return go_state(ctx, state);
}
u64 cook_guide(u64 ctx) {   /* runs after every change of state */
    View *v = view_of(ctx);
    if (v->ctx == ctx && AT(u32, ctx, 8) != PICKING) {   /* the ingredient menu has closed */
        v->ctx = 0;
        USED(v) = v->use_slot;
    }
    return go_guide(ctx);
}
u32 cook_dishes(u32 player, List *l, u32 a) {   /* how many dishes the ingredients are good for */
    u32 most = l->n ? 0xFFFF : F_DISHES(player, l, a);
    for (u32 i = 0; i < l->n; i++) {
        u32 id = l->slots[i].word & 0x1FFF, each = 0;
        if (!id) continue;
        for (u32 k = 0; k < l->n; k++) each += (l->slots[k].word & 0x1FFF) == id;
        u32 n = count(player & 1, id) / each;
        if (n < most) most = n;
    }
    return most;
}
u64 cook_take(u64 station, u32 item, u32 n, u32 slot, u64 guest, u32 a, u32 b) {   /* boxes first, the game takes the rest from the bag */
    Job j = {.id = item & 0x1FFF, .left = n};
    if (!(guest & 1)) boxes(&j);
    return j.left ? go_take(station, item, j.left, slot, guest, a, b) : station;
}

/* The stubs. Those that only change the answer of a game function work in x5 to x8, so its arguments stay where they are. */
__asm__(".section .text.stubs, \"ax\", %progbits\n.p2align 2\n"
        ".global at_scan_local, at_scan_shared, at_slot, at_cell, at_open, at_rows, at_pages, range_count, range_take\n"
        ".global go_count, go_state, go_guide, go_take\n"
        "at_scan_local:\n  mov x0, x19\n  b scan_local\n"
        "at_scan_shared:\n  mov x0, x20\n  mov w1, w21\n  mov w2, w19\n  b scan_shared\n"

        /* The slots of an entry of the station's list: of every box for ALL (box 0's, times the boxes), 0 slots for NONE. */
        "range_count:\n"                        /* (x0 pool, w1 kind, w2 index, w3, x4 *start, x5 *count) */
        "  stp x30, x5, [sp, #-0x20]!\n  and w16, w1, #0xff\n  mov w17, w2\n  bl whole\n"
        "  csel w2, wzr, w2, ls\n  str w17, [sp, #0x10]\n  bl go_count\n  b times\n"
        "range_take:\n"                         /* (w0 kind, w1 index, x2 *start, x3 *count) */
        "  stp x30, x3, [sp, #-0x20]!\n  and w16, w0, #0xff\n  mov w17, w1\n  bl whole\n"
        "  csel w1, wzr, w1, ls\n  str w17, [sp, #0x10]\n  bl go_check\n"
        "times:\n"
        "  ldp x30, x16, [sp]\n  ldr w17, [sp, #0x10]\n  add sp, sp, #0x20\n"
        "  ldr w8, [x16]\n  mul w8, w8, w17\n  str w8, [x16]\n  ret\n"
        "whole:\n"                              /* kind w16, index w17 -> `ls`: an entry of ours, for w17 boxes; else w17 = 1 */
        "  sub w16, w16, #1\n  cmp w16, #1\n  b.hi 1f\n"
        "  eor w17, w17, #0xffff\n  sub w17, w17, #1\n  cmp w17, #1\n  b.hi 1f\n"   /* ALL 0, NONE 1 */
        "  csel w17, wzr, w17, eq\n  b.eq 2f\n"
        "  adrp x17, ram + 2\n  add x17, x17, :lo12:ram + 2\n  ldrh w17, [x17, w16, uxtw #1]\n2: ret\n"
        "1: mov w17, #1\n  ret\n"

        /* The list a bag screen shows. Panel x5 -> its screen -> the menu whose filter the screen was given -> x5 = its View, or 0. */
        "panel_view:\n"                         /* +0xB0 is only known to be a screen while an ingredient menu is open */
        "  adrp x8, ram\n  add x8, x8, :lo12:ram\n  ldr x6, [x8, #8]\n  ldr x7, [x8, #1944]\n  orr x6, x6, x7\n  cbz x6, 1f\n"
        "  ldrb w6, [x5, #0xc0]\n  cbnz w6, 1f\n  ldr x5, [x5, #0xb0]\n"
        "screen_view:\n"
        "  ldr x6, [x5, #0xe8]\n  adrp x7, F_INGREDIENT_OK\n  add x7, x7, :lo12:F_INGREDIENT_OK\n  cmp x6, x7\n  b.ne 1f\n"
        "  ldr x5, [x5, #0xf0]\n"
        "menu_view:\n"
        "  ldrb w6, [x5, #0xf4]\n  and w6, w6, #1\n  mov w7, #1936\n  adrp x8, ram + 8\n  add x8, x8, :lo12:ram + 8\n"
        "  madd x6, x6, x7, x8\n  ldr x7, [x6]\n  cmp x7, x5\n  csel x5, x6, xzr, eq\n  ret\n"
        "1: mov x5, #0\n  ret\n"
        "at_cell:\n"
        "  str x30, [sp, #-16]!\n  mov x5, " CELL_PANEL "\n  bl panel_view\n  ldr x30, [sp], #16\n  cbz x5, F_CELL_JUMP\n"
        "  and w1, w26, #0xffff\n"
        "cell:\n"                               /* slot w1 of the View, 0 past its end */
        "  ldr w6, [x5, #8]\n  add x0, x5, #16\n  add x0, x0, w1, uxtw #4\n  cmp w1, w6\n  csel x0, x0, xzr, lo\n  ret\n"
        "at_slot:\n"                            /* 120 to 129, the row below the grid, is the bag's own */
        "  str x30, [sp, #-16]!\n  mov x5, x19\n  bl menu_view\n  ldr x30, [sp], #16\n  cbz x5, 1f\n  cmp w1, #120\n  b.lo cell\n"
        "1: b F_SLOT\n"
        "F_CELL_JUMP: b F_CELL\n"
        "at_rows:\n  str x30, [sp, #-16]!\n  mov x5, x20\n  bl panel_view\n  b size\n"
        "at_pages:\n  str x30, [sp, #-16]!\n  mov x5, x19\n  bl panel_view\n  b size\n"
        "at_open:\n  str x30, [sp, #-16]!\n  mov x5, x19\n  bl screen_view\n"
        "size:\n  ldr x30, [sp], #16\n  cbz x5, 1f\n  ldrh w0, [x5, #12]\n  ret\n1: b F_SIZE\n"

        "go_count: pacibsp\n  b F_COUNT_BODY\n"
        "go_check: pacibsp\n  b F_CHECK_BODY\n"
        "go_state: pacibsp\n  b F_STATE_BODY\n"
        "go_guide: pacibsp\n  b F_GUIDE_BODY\n"
        "go_take:  pacibsp\n  b F_TAKE_FOOD_BODY\n");
