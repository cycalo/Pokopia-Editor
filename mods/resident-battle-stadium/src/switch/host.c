/* The "host" of the emulator / Switch build of Resident Battle Stadium: what Modtopia does for the Recompia mod, done inside the game.
 *
 * The mod is a module of its own (subsdk1), which the system loads with the game's: the battle engine is far too big for the spare room in
 * main that the other mods use. A small patch of main (<build id>.ips) goes through a table to it at the same places the Recompia mod hooks
 * (trampolines.S, written by build_emulator.py); host_start fills the table in.
 *
 *   memory      plain loads and stores, after a look at whether the place is mapped
 *   guest call  a call with x0..x7 / v0..v7 from the MtCall and the mod's stack arguments
 *   controller  the game's calls of nn::hid::GetNpadState go through pad_* here: the mod sees the buttons first, then hides or adds some
 *   picture     draw.c
 *   record      a text file on the SD card (an emulator's sdmc folder), through the system's own file service */
#include "host.h"

extern char module_head[] __attribute__((visibility("hidden")));      /* the first byte of this module (head.S) */

#include <pthread.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int mod_init(const MtHost *host, MtMod *mod);       /* stadium.c */
void heap_start(void);                              /* heap.c */
int guest_call(uint64_t fn, MtCall *c, const void *stack, size_t n);

/* ---------------------------------------------------------------- the log: the last 64 KB stay in memory, each line also goes to the system's log */
struct { char magic[8]; _Atomic uint32_t at; char text[0x10000]; } host_log_text __attribute__((visibility("hidden"))) = {.magic = "STADLOG"};
void host_log(const char *fmt, ...) {
    char b[600];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(b, sizeof b - 2, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    if (n > (int)sizeof b - 3) n = sizeof b - 3;
    b[n++] = '\n', b[n] = 0;
    uint32_t at = atomic_fetch_add(&host_log_text.at, (uint32_t)n);
    for (int i = 0; i < n; i++) host_log_text.text[(at + (uint32_t)i) & 0xFFFF] = b[i];
    register const char *x0 __asm__("x0") = b;
    register uint64_t x1 __asm__("x1") = (uint64_t)n;
    __asm__ volatile("svc #0x27" : "+r"(x0), "+r"(x1) : : "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "x18", "memory", "cc");
}
static void h_log(MtMod *m, int level, const char *line) { (void)m; host_log("stadium: %s%s", level >= MT_LOG_WARN ? "! " : "", line); }

/* ---------------------------------------------------------------- time, the engine's thread */
uint64_t host_us(void) {
    uint64_t t, f;
    __asm__ volatile("isb\n mrs %0, cntpct_el0\n mrs %1, cntfrq_el0" : "=r"(t), "=r"(f));
    return t / f * 1000000 + t % f * 1000000 / f;
}
static uint64_t h_time_ns(void) { return host_us() * 1000; }
/* nn::os, by its C names */
void nnosSleepThread(int64_t ns);
int nnosCreateThread(void *t, void (*fn)(void *), void *arg, void *stack, size_t n, int priority);
void nnosStartThread(void *t);
uint64_t nnosGetThreadAvailableCoreMask(void) __asm__("_ZN2nn2os26GetThreadAvailableCoreMaskEv");
void nnosSetThreadCoreMask(void *t, int ideal, uint64_t mask);
void host_sleep(int ms) { nnosSleepThread((int64_t)ms * 1000000); }
static _Alignas(0x1000) char g_stack[4 << 20];
static _Alignas(64) char g_thread[0x1000];
static void (*g_thread_fn)(void);
static void thread_main(void *u) { (void)u; g_thread_fn(); }
int host_thread(void (*fn)(void)) {
    g_thread_fn = fn;
    int r = nnosCreateThread(g_thread, thread_main, NULL, g_stack, sizeof g_stack, 24);   /* 0 to 31, the game's own are at 16 and above it */
    if (r) { host_log("no thread: 0x%x", (unsigned)r); return 0; }
    uint64_t cores = nnosGetThreadAvailableCoreMask();
    if (cores) nnosSetThreadCoreMask(g_thread, -3, cores);      /* any core that has nothing better to do (-3: leave the ideal one) */
    nnosStartThread(g_thread);
    return 1;
}
/* today, by the console's clock and time zone */
typedef struct { int16_t year; int8_t month, day, hour, minute, second, pad; } CalendarTime;
int time_now(int64_t *t) __asm__("_ZN2nn4time23StandardUserSystemClock14GetCurrentTimeEPNS0_9PosixTimeE");
int time_calendar(CalendarTime *out, void *more, const int64_t *t) __asm__("_ZN2nn4time14ToCalendarTimeEPNS0_12CalendarTimeEPNS0_22CalendarAdditionalInfoERKNS0_9PosixTimeE");
int time_ready(void) __asm__("_ZN2nn4time13IsInitializedEv");
int host_today(void) {
    CalendarTime c;
    char more[64];
    int64_t t = 0;
    if (!(time_ready() & 1) || time_now(&t) || time_calendar(&c, more, &t)) return 0;
    return c.year * 10000 + c.month * 100 + c.day;
}

/* ---------------------------------------------------------------- memory */
typedef struct { uint64_t at, size; uint32_t type, attribute, permission, ipc, device, pad; } MemoryInfo;
static int query(MemoryInfo *m, uint64_t a) {
    uint32_t page;
    register uint64_t x0 __asm__("x0") = (uint64_t)m, x1 __asm__("x1") = (uint64_t)&page, x2 __asm__("x2") = a;
    __asm__ volatile("svc #6" : "+r"(x0), "+r"(x1), "+r"(x2) : : "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "x18", "memory", "cc");
    return (int)x0;
}
/* Is it mapped? What was found to be is remembered for this picture (the game's heaps do not go away) */
#define KNOWN 16
static struct { _Atomic uint64_t at, end; } g_known[KNOWN];
static _Atomic uint32_t g_known_next;
static int mapped(uint64_t a, size_t n, int write) {
    if (a < 0x100000 || a + n < a || a + n > 0x8000000000ull) return 0;
    for (int i = 0; i < KNOWN; i++) {
        uint64_t at = atomic_load_explicit(&g_known[i].at, memory_order_acquire), end = atomic_load_explicit(&g_known[i].end, memory_order_acquire);
        if (at && a >= at && a + n <= end && at == atomic_load_explicit(&g_known[i].at, memory_order_acquire)) return 1;
    }
    for (uint64_t p = a; p < a + n;) {
        MemoryInfo m = {0};
        if (query(&m, p) || !m.size || (m.permission & (write ? 3 : 1)) != (write ? 3u : 1u)) return 0;
        if (a >= m.at && a + n <= m.at + m.size && (m.permission & 3) == 3) {
            uint32_t k = atomic_fetch_add(&g_known_next, 1) % KNOWN;
            atomic_store_explicit(&g_known[k].at, 0, memory_order_release);
            atomic_store_explicit(&g_known[k].end, m.at + m.size, memory_order_release);
            atomic_store_explicit(&g_known[k].at, m.at, memory_order_release);
        }
        p = m.at + m.size;
    }
    return 1;
}
static int h_mem_read(uint64_t a, void *out, size_t n) {
    if (!mapped(a, n, 0)) return MT_ERR_FAULT;
    memcpy(out, (const void *)a, n);
    return MT_OK;
}
static int h_mem_write(uint64_t a, const void *in, size_t n) {
    if (!mapped(a, n, 1)) return MT_ERR_FAULT;
    memcpy((void *)a, in, n);
    return MT_OK;
}
static uint64_t h_module_base(const char *m) { return strcmp(m, "main") ? 0 : main_base(); }
static uint64_t h_resolve(MtMod *m, const char *name) { (void)m; return strcmp(name, "GameMgr") ? 0 : main_base() + MAIN_P_GAME; }

/* ---------------------------------------------------------------- hooks, calls */
enum { HOOK_PLAYER, HOOK_AI, HOOK_SAVE, HOOK_CAM_BEFORE, HOOK_CAM_AFTER, HOOK_EARS, HOOK_MUSIC, HOOK_PROCS, HOOKS };
static const char *const POINTS[HOOKS] = {"player_tick", "ai_tick", "save_ready", "cam_before", "cam_after", "ears", "music_volume", "nvn_procs"};
static struct { MtHookFn fn; void *user; } g_hook[HOOKS];
static int h_hook(MtMod *m, const char *point, MtHookFn fn, void *user) {
    (void)m;
    for (int i = 0; i < HOOKS; i++) if (!strcmp(POINTS[i], point)) { g_hook[i].fn = fn, g_hook[i].user = user; return MT_OK; }
    return MT_ERR_UNKNOWN;
}
static uint64_t h_reg_get(MtHookCtx *c, int r) { return r >= 0 && r <= 31 ? c->x[r] : r == MT_REG_NZCV ? c->nzcv : 0; }
static int h_reg_set(MtHookCtx *c, int r, uint64_t v) { if (r < 0 || r > 31) return MT_ERR; c->x[r] = v; return MT_OK; }
static int h_vreg_get(MtHookCtx *c, int r, void *out) { if (r < 0 || r > 31) return MT_ERR; memcpy(out, c->v[r], 16); return MT_OK; }
static int h_vreg_set(MtHookCtx *c, int r, const void *in) { if (r < 0 || r > 31) return MT_ERR; memcpy(c->v[r], in, 16); return MT_OK; }
static MtHookCtx *g_calls_from;                     /* the player's update, the only place that calls the game */
static int h_call_guest(uint64_t fn, MtCall *c) {
    MemoryInfo m;
    if (!g_calls_from || fn & 3 || fn < 0x100000) return MT_ERR_STATE;
    if (fn - main_base() >= MAIN_SIZE && (query(&m, fn) || !(m.permission & 4))) return MT_ERR_FAULT;
    return guest_call(fn, c, (const void *)g_calls_from->x[31], 128);
}
static MtEventFn g_frame_fn;
static void *g_frame_user;
static int h_subscribe(MtMod *m, const char *event, int priority, MtEventFn fn, void *user) {
    (void)m, (void)priority;
    if (strcmp(event, "FrameStart")) return MT_ERR_UNKNOWN;
    g_frame_user = user, g_frame_fn = fn;
    return MT_OK;
}
void host_frame(void) {
    static const MtEvent e = {.name = "FrameStart"};
    if (g_frame_fn) g_frame_fn(NULL, &e, g_frame_user);
}
static int h_notify(MtMod *m, const char *t, double s) { (void)m; draw_message(t, s); return MT_OK; }
static const char *h_data_dir(MtMod *m) { (void)m; return ""; }

/* ---------------------------------------------------------------- the controller */
typedef struct { int64_t number; uint64_t buttons; int32_t lx, ly, rx, ry; uint32_t attributes; } NpadState;
static void real_pad(uint64_t import, NpadState *s, const uint32_t *id) { ((void (*)(NpadState *, const uint32_t *))(main_base() + import))(s, id); }
/* buttons and sticks of controller 1 and of the console in handheld mode, and when: one for each kind of controller the game asks about,
 * as only the kind in use has an answer */
static _Atomic uint64_t g_pad_raw[6], g_pad_at[6];
static MtPad g_pad_add, g_pad_mask;
static uint64_t pack(const NpadState *s) {
    uint64_t l = (uint64_t)(uint8_t)(s->lx >> 8) | (uint64_t)(uint8_t)(s->ly >> 8) << 8 | (uint64_t)(uint8_t)(s->rx >> 8) << 16 | (uint64_t)(uint8_t)(s->ry >> 8) << 24;
    return (s->buttons & 0xFFFF) | l << 32;
}
static int32_t stick(int32_t v, int add) { v += add; return v > 32767 ? 32767 : v < -32767 ? -32767 : v; }
static void pad_filter(NpadState *s, const uint32_t *id, int kind) {
    int k = *id == 0 ? kind : *id == 0x20 ? 3 + kind : -1;
    if (k < 0 || !(s->attributes & 1)) return;
    atomic_store(&g_pad_raw[k], pack(s)), atomic_store(&g_pad_at[k], host_us());
    MtPad b = g_pad_mask, a = g_pad_add;
    s->buttons &= ~(uint64_t)b.buttons;
    if (b.lx || b.ly) s->lx = s->ly = 0, s->buttons &= ~0xF0000ull;      /* bits 16 to 19, 20 to 23: the sticks as buttons */
    if (b.rx || b.ry) s->rx = s->ry = 0, s->buttons &= ~0xF00000ull;
    s->buttons |= a.buttons;
    s->lx = stick(s->lx, a.lx), s->ly = stick(s->ly, a.ly), s->rx = stick(s->rx, a.rx), s->ry = stick(s->ry, a.ry);
    if (a.lx || a.ly) s->buttons |= (a.lx < -16000 ? 1u << 16 : 0) | (a.ly > 16000 ? 1u << 17 : 0) | (a.lx > 16000 ? 1u << 18 : 0) | (a.ly < -16000 ? 1u << 19 : 0);
}
void pad_fullkey(NpadState *s, const uint32_t *id) { real_pad(MAIN_PAD_FULLKEY, s, id), pad_filter(s, id, 0); }
void pad_handheld(NpadState *s, const uint32_t *id) { real_pad(MAIN_PAD_HANDHELD, s, id), pad_filter(s, id, 1); }
void pad_joydual(NpadState *s, const uint32_t *id) { real_pad(MAIN_PAD_JOYDUAL, s, id), pad_filter(s, id, 2); }
static int h_pad_read(MtMod *m, int p, MtPad *out) {
    (void)m;
    memset(out, 0, sizeof *out);
    if (p) return MT_ERR;
    uint64_t now = host_us();
    for (int k = 0; k < 6; k++) {
        uint64_t r = atomic_load(&g_pad_raw[k]);
        if (now - atomic_load(&g_pad_at[k]) > 250000) continue;
        out->buttons |= (uint32_t)(r & 0xFFFF);
        int16_t v[4];
        for (int i = 0; i < 4; i++) v[i] = (int16_t)((int8_t)(r >> (32 + 8 * i)) * 256);
        if (abs(v[0]) + abs(v[1]) > abs(out->lx) + abs(out->ly)) out->lx = v[0], out->ly = v[1];
        if (abs(v[2]) + abs(v[3]) > abs(out->rx) + abs(out->ry)) out->rx = v[2], out->ry = v[3];
    }
    return MT_OK;
}
static int h_pad_hold(MtMod *m, int p, const MtPad *a) { (void)m, (void)p; g_pad_add = a ? *a : (MtPad){0}; return MT_OK; }
static int h_pad_block(MtMod *m, int p, const MtPad *a) { (void)m, (void)p; g_pad_mask = a ? *a : (MtPad){0}; return MT_OK; }

/* ---------------------------------------------------------------- the record: pokopia_battle_stadium.txt on the SD card. The game's own library
 * has no call left for the card, so this does what that call did: ask the file service for it and give it a name (nn::fs, 20.5.25) */
typedef struct { void *p; } Shared;
void fs_proxy(void) __asm__("_ZN2nn2fs6detail31GetFileSystemProxyServiceObjectEv");        /* -> x8 */
void fs_adapter(void *self, Shared *fs) __asm__("_ZN2nn2fs6detail30FileSystemServiceObjectAdapterC1EONS_2sf13SharedPointerINS_5fssrv2sf11IFileSystemEEE");
int fs_register(const char *name, void **fs) __asm__("_ZN2nn2fs3fsa8RegisterEPKcONSt3__110unique_ptrINS1_11IFileSystemENS4_14default_deleteIS6_EEEE");
int fs_create(const char *path, int64_t n) __asm__("_ZN2nn2fs10CreateFileEPKcl");
int fs_delete(const char *path) __asm__("_ZN2nn2fs10DeleteFileEPKc");
int fs_open(void **f, const char *path, int mode) __asm__("_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci");
int fs_read(size_t *got, void *f, int64_t at, void *out, size_t n) __asm__("_ZN2nn2fs8ReadFileEPmNS0_10FileHandleElPvm");
int fs_write(void *f, int64_t at, const void *in, size_t n, const int *flags) __asm__("_ZN2nn2fs9WriteFileENS0_10FileHandleElPKvmRKNS0_11WriteOptionE");
void fs_close(void *f) __asm__("_ZN2nn2fs9CloseFileENS0_10FileHandleE");
#define FILE_NAME "stadium:/pokopia_battle_stadium.txt"
static Shared proxy_get(void) {
    Shared s = {0};
    register void *x8 __asm__("x8") = &s;
    __asm__ volatile("bl _ZN2nn2fs6detail31GetFileSystemProxyServiceObjectEv" : "+r"(x8) : : "x0", "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x9", "x10", "x11", "x12", "x13", "x14",
                     "x15", "x16", "x17", "x18", "x30", "memory", "cc", "v0", "v1", "v2", "v3", "v4", "v5", "v6", "v7", "v16", "v17", "v18", "v19", "v20", "v21", "v22", "v23", "v24",
                     "v25", "v26", "v27", "v28", "v29", "v30", "v31");
    return s;
}
static int card(void) {
    static int state;                   /* 0 not tried, 1 there, -1 not */
    static void *adapter[8];
    if (state) return state > 0;
    state = -1;
    Shared proxy = proxy_get(), fs = {0};
    if (!proxy.p) return 0;
    Shared *out = &fs;
    int (*open)(void *, Shared **) = (*(int (***)(void *, Shared **))proxy.p)[0x70 / 8];           /* OpenSdCardFileSystem */
    int r = open(proxy.p, &out);
    if (r || !fs.p) { host_log("no SD card: 0x%x", (unsigned)r); return 0; }
    fs_adapter(adapter, &fs);
    void *unique = adapter;
    r = fs_register("stadium", &unique);
    if (r) { host_log("the SD card has no name: 0x%x", (unsigned)r); return 0; }
    state = 1;
    return 1;
}
int host_file_read(char *out, int n) {
    void *f;
    size_t got = 0;
    if (!card() || fs_open(&f, FILE_NAME, 1)) return -1;
    int r = fs_read(&got, f, 0, out, (size_t)n - 1);
    fs_close(f);
    if (r) return -1;
    out[got] = 0;
    return (int)got;
}
int host_file_write(const char *text) {
    static const int FLUSH = 1;
    void *f;
    size_t n = strlen(text);
    if (!card()) return 0;
    fs_delete(FILE_NAME);
    if (fs_create(FILE_NAME, (int64_t)n) || fs_open(&f, FILE_NAME, 2)) return 0;
    int r = fs_write(f, 0, text, n, &FLUSH);
    fs_close(f);
    return !r;
}

/* ---------------------------------------------------------------- the table, and what trampolines.S calls */
static const MtHost HOST = {
    .size = sizeof(MtHost), .api_version = MT_API_VERSION, .host_name = "Switch", .game_version = "3.0.0", .game_build_id = "24B7F2793553D9D2", .platform = "switch-arm64",
    .log = h_log, .hook = h_hook, .reg_get = h_reg_get, .reg_set = h_reg_set, .vreg_get = h_vreg_get, .vreg_set = h_vreg_set, .mem_read = h_mem_read, .mem_write = h_mem_write,
    .module_base = h_module_base, .resolve = h_resolve, .call_guest = h_call_guest, .subscribe = h_subscribe, .notify = h_notify, .data_dir = h_data_dir, .pad_read = h_pad_read,
    .pad_hold = h_pad_hold, .pad_block = h_pad_block, .ui_visible = draw_ui_visible, .draw_rect = draw_rect, .draw_text = draw_text, .time_ns = h_time_ns,
};
static _Atomic int g_ready;             /* 0 not yet, 1 being set up, 2 ready, 3 failed */
int host_hook(int point, MtHookCtx *c) {
    if (point == HOOK_PROCS) { draw_procs((void *)c->x[20], (void *(*)(void *, const char *))c->x[19]); return MT_CONTINUE; }
    int s = atomic_load_explicit(&g_ready, memory_order_acquire), none = 0;
    if (s != 2) {
        if (point != HOOK_PLAYER || s || !atomic_compare_exchange_strong(&g_ready, &none, 1)) return MT_CONTINUE;
        heap_start();
        s = mod_init(&HOST, NULL) == MT_OK ? 2 : 3;
        atomic_store_explicit(&g_ready, s, memory_order_release);
        if (s != 2) return MT_CONTINUE;
    }
    if (!g_hook[point].fn) return MT_CONTINUE;
    if (point != HOOK_PLAYER) return g_hook[point].fn(c, g_hook[point].user);
    /* The mod keeps what it passes to the game below the stack pointer it sees. Here that place is the stack it runs on itself: it gets another */
    static _Alignas(16) uint8_t apart[0x2000];
    uint64_t sp = c->x[31];
    c->x[31] = (uint64_t)apart + sizeof apart - 16, g_calls_from = c;
    g_hook[point].fn(c, g_hook[point].user);
    c->x[31] = sp, g_calls_from = NULL;
    draw_frame();
    return MT_CONTINUE;
}

/* ---------------------------------------------------------------- the start: the game's loader (rtld) calls this before any code of main runs
 * (DT_INIT). It looks for main in the process, the only code of that size with the patch in it, and gives its stubs the way here. With another
 * version of the game, or without the patch, nothing happens. */
uint64_t g_main;
extern const uint64_t host_entries[HOOKS + 3];      /* trampolines.S */
__attribute__((visibility("hidden"))) void host_start(void) {
    for (uint64_t a = 0; a < 0x8000000000ull;) {
        MemoryInfo m = {0};
        if (query(&m, a) || !m.size) break;
        if (m.permission == 5 && m.size == MAIN_CODE) {
            const uint32_t *stub = (const uint32_t *)(m.at + MAIN_STUBS);
            if (stub[0] == 0xA9BF47F0 && stub[4] == 0xD61F0200 && stub[5] == 0xA8C147F0) {
                g_main = m.at;
                for (int i = 0; i < HOOKS + 3; i++) atomic_store_explicit((_Atomic uint64_t *)(g_main + MAIN_TABLE) + i, host_entries[i], memory_order_release);
                host_log("stadium: main at 0x%llx, this module at 0x%llx", (unsigned long long)g_main, (unsigned long long)module_head);
                return;
            }
        }
        if (m.at + m.size <= a) break;              /* the last one goes on to the end of the numbers */
        a = m.at + m.size;
    }
    host_log("stadium: no patched game 3.0.0 here");
}
