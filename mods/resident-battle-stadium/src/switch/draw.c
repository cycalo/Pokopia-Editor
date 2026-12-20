/* The picture of the emulator / Switch build: the mod's rectangles and texts, drawn by the CPU and copied onto the game's finished picture
 * right before it is shown, by the GPU's 2D engine (which also makes it larger where the screen has more than 1080 lines).
 *
 * The game draws with NVN. nvn_procs (its table of NVN functions was just filled in) puts our own functions in front of a few of them:
 *   WindowBuilderSetTextures, WindowInitialize   which textures the screen shows
 *   QueuePresentTexture                          our picture goes on top first: copies only, no shader, so what is drawn covers what is under it
 *   SetRenderTargets, Draw...                    the game's own 2D (menus, prompts) left out while the mod hides it: all that is drawn straight
 *                                                into a texture of the screen but the 3D picture itself: one triangle, and the rectangle right after
 *                                                it that makes the picture as large as the screen */
#include "host.h"

#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include "font.h"                       /* FONT_W, FONT_H, FONT_FIRST.., FONT[]: made by build_emulator.py */

/* ---------------------------------------------------------------- the list of shapes */
#define SHAPES 2400
typedef struct { float x, y, w, h; uint32_t c; int32_t text; } Shape;       /* text: its place in g_text, -1 a rectangle; h = its size */
typedef struct { int n, t; Shape s[SHAPES]; char text[24000]; } List;
static List g_list[2];                  /* being made, and the last one */
static int g_now;
int draw_rect(MtMod *m, float x, float y, float w, float h, uint32_t c) {
    (void)m;
    List *l = &g_list[g_now];
    if (!(c & 255) || w <= 0 || h <= 0) return MT_OK;
    if (l->n >= SHAPES) return MT_ERR_STATE;
    l->s[l->n++] = (Shape){x, y, w, h, c, -1};
    return MT_OK;
}
int draw_text(MtMod *m, float x, float y, float size, uint32_t c, const char *s) {
    (void)m;
    List *l = &g_list[g_now];
    int n = (int)strlen(s) + 1;
    if (n > 256) n = 256;
    if (l->n >= SHAPES || l->t + n > (int)sizeof l->text) return MT_ERR_STATE;
    memcpy(l->text + l->t, s, (size_t)n), l->text[l->t + n - 1] = 0;
    l->s[l->n++] = (Shape){x, y, 0, size, c, l->t};
    l->t += n;
    return MT_OK;
}
static char g_message[200];
static uint64_t g_message_until;
void draw_message(const char *t, double s) { snprintf(g_message, sizeof g_message, "%s", t), g_message_until = host_us() + (uint64_t)(s * 1e6); }
static int letters(const char *s) { int n = 0; for (; *s; s++) n += (*s & 0xC0) != 0x80; return n; }

/* ---------------------------------------------------------------- canvases */
#define CANVASES 3
#define WIDE 1920
#define HIGH 1080
#define AREAS 400
typedef struct { int x, y, w, h; } Area;
typedef struct { _Atomic uint64_t used; int areas; Area area[AREAS]; } Canvas;     /* used: the number of the picture that last took from it */
#define CANVAS_BYTES ((WIDE * HIGH * 4 + 0xFFFF) & ~0xFFFF)
static _Alignas(0x1000) uint8_t g_pixels[CANVASES][CANVAS_BYTES];      /* RGBA: the GPU copies from these */
static Canvas g_canvas[CANVASES];
static _Atomic int g_show = -1;         /* the canvas to be shown, -1 none */
static _Atomic uint64_t g_show_until, g_presents;
static pthread_mutex_t g_lock;

static int32_t to_px(float v, float k) { return (int32_t)(v * k + (v < 0 ? -0.5f : 0.5f)); }
static void fill(uint32_t *px, int W, Area a, uint32_t rgba) {
    uint32_t al = rgba & 255, r = rgba >> 24, g = rgba >> 16 & 255, b = rgba >> 8 & 255, full = r | g << 8 | b << 16 | 0xFF000000u;
    if (al == 255) { for (int y = a.y; y < a.y + a.h; y++) { uint32_t *p = px + y * W + a.x; for (int i = 0; i < a.w; i++) p[i] = full; } return; }
    uint32_t k = al + (al >> 7), n = 256 - k, rb = (r | b << 16) * k, gg = (g << 8) * k;
    for (int y = a.y; y < a.y + a.h; y++) {
        uint32_t *p = px + y * W + a.x;
        for (int i = 0; i < a.w; i++) {
            uint32_t o = p[i];
            p[i] = ((((o & 0xFF00FF) * n + rb) >> 8) & 0xFF00FF) | ((((o & 0xFF00) * n + gg) >> 8) & 0xFF00) | 0xFF000000u;
        }
    }
}
static int glyph(const char **s) {      /* the next letter's place in the font */
    const uint8_t *p = (const uint8_t *)*s;
    uint32_t c = *p++;
    if (c >= 0xE0 && p[0] && p[1]) c = (c & 15) << 12 | (p[0] & 63u) << 6 | (p[1] & 63u), p += 2;
    else if (c >= 0xC0 && p[0]) c = (c & 31) << 6 | (p[0] & 63u), p++;
    *s = (const char *)p;
    if (c >= 32 && c < 127) return (int)c - 32;
    for (int i = 0; i < FONT_MORE; i++) if (FONT_EXTRA[i] == c) return 95 + i;
    return '?' - 32;
}
/* Letters of the font scaled to w by h: the mean of what each pixel covers */
static void letter(uint32_t *px, int W, int H, int x0, int y0, int w, int h, int g, uint32_t rgba) {
    const uint8_t *f = FONT + g * FONT_W * FONT_H;
    uint32_t r = rgba >> 24, gr = rgba >> 16 & 255, b = rgba >> 8 & 255, al = rgba & 255;
    int sx = (FONT_W << 8) / w, sy = (FONT_H << 8) / h;
    for (int y = 0; y < h; y++) {
        if (y0 + y < 0 || y0 + y >= H) continue;
        int v0 = y * sy, v1 = v0 + sy;
        for (int x = 0; x < w; x++) {
            if (x0 + x < 0 || x0 + x >= W) continue;
            int u0 = x * sx, u1 = u0 + sx;
            uint32_t sum = 0, all = 0;
            for (int v = v0 >> 8; v <= (v1 - 1) >> 8 && v < FONT_H; v++) {
                int a = v << 8 < v0 ? v0 : v << 8, e = (v + 1) << 8 > v1 ? v1 : (v + 1) << 8;
                for (int u = u0 >> 8; u <= (u1 - 1) >> 8 && u < FONT_W; u++) {
                    int c = u << 8 < u0 ? u0 : u << 8, d = (u + 1) << 8 > u1 ? u1 : (u + 1) << 8;
                    uint32_t k = (uint32_t)((e - a) * (d - c)) >> 4;
                    sum += k * f[v * FONT_W + u], all += k;
                }
            }
            if (!sum || !all) continue;
            uint32_t k = sum / all * al / 255, n = 255 - k, *p = px + (y0 + y) * W + x0 + x, o = *p;
            k += k >> 7, n = 256 - k;
            *p = ((o & 255) * n + r * k) >> 8 | (((o >> 8 & 255) * n + gr * k) >> 8) << 8 | (((o >> 16 & 255) * n + b * k) >> 8) << 16 | 0xFF000000u;
        }
    }
}
static int clip(Area *a, int W, int H) {
    if (a->x < 0) a->w += a->x, a->x = 0;
    if (a->y < 0) a->h += a->y, a->y = 0;
    if (a->x + a->w > W) a->w = W - a->x;
    if (a->y + a->h > H) a->h = H - a->y;
    return a->w > 0 && a->h > 0;
}
static Area area_of(const Shape *s, float k) { int x = to_px(s->x, k), y = to_px(s->y, k); return (Area){x, y, to_px(s->x + s->w, k) - x, to_px(s->y + s->h, k) - y}; }
static void paint(Canvas *c, uint32_t *px, const List *l) {
    enum { W = WIDE, H = HIGH };
    const float k = 1;
    c->areas = 0;
    for (int i = 0; i < l->n; i++) {    /* what is copied to the screen: the rectangles one cannot see through, each only once */
        Area a = area_of(&l->s[i], k);
        int in = 0;
        if (l->s[i].text >= 0 || (l->s[i].c & 255) < 128 || !clip(&a, W, H)) continue;
        for (int j = 0; j < c->areas && !in; j++) { Area *o = &c->area[j]; in = a.x >= o->x && a.y >= o->y && a.x + a.w <= o->x + o->w && a.y + a.h <= o->y + o->h; }
        if (in || c->areas >= AREAS) continue;
        c->area[c->areas++] = a;
        fill(px, W, a, 0x0E1330FF);
    }
    for (int i = 0; i < l->n; i++) {
        const Shape *s = &l->s[i];
        if (s->text < 0) { Area a = area_of(s, k); if (clip(&a, W, H)) fill(px, W, a, s->c); continue; }
        int h = to_px(s->h, k), n = 0;
        float w = s->h * 0.5236f * k;
        if (h < 4) continue;
        for (const char *t = l->text + s->text; *t; n++) {
            int g = glyph(&t), x = (int)(s->x * k + w * (float)n + 0.5f), x1 = (int)(s->x * k + w * (float)(n + 1) + 0.5f);
            if (g) letter(px, W, H, x, to_px(s->y, k), x1 - x > 1 ? x1 - x : 1, h, g, s->c);
        }
    }
}
/* ---------------------------------------------------------------- NVN */
typedef struct { _Alignas(16) char b[0x100]; } NvnPool;
typedef struct { _Alignas(16) char b[0x40]; } NvnSmall;
typedef struct { _Alignas(16) char b[0x100]; } NvnCommands;
typedef struct { int32_t x, y, z, w, h, d; } NvnRegion;
#define PROCS(X) \
    X(void, WindowBuilderSetTextures, (void *b, int n, void *const *t)) \
    X(int, WindowInitialize, (void *w, const void *b)) \
    X(void, QueuePresentTexture, (void *q, void *w, int i)) \
    X(void, CommandBufferSetRenderTargets, (void *c, int n, void *const *t, const void *const *v, const void *d, const void *dv)) \
    X(void, CommandBufferDrawArrays, (void *c, int m, int first, int n)) \
    X(void, CommandBufferDrawArraysInstanced, (void *c, int m, int first, int n, int base, int count)) \
    X(void, CommandBufferDrawElements, (void *c, int m, int t, int n, uint64_t at)) \
    X(void, CommandBufferDrawElementsBaseVertex, (void *c, int m, int t, int n, uint64_t at, int base)) \
    X(void, CommandBufferDrawElementsInstanced, (void *c, int m, int t, int n, uint64_t at, int base, int count, int inst))
#define USED(X) \
    X(int, TextureGetWidth, (const void *t)) X(int, TextureGetHeight, (const void *t)) X(int, TextureGetFormat, (const void *t)) \
    X(void, MemoryPoolBuilderSetDefaults, (void *b)) X(void, MemoryPoolBuilderSetDevice, (void *b, void *d)) X(void, MemoryPoolBuilderSetFlags, (void *b, int f)) \
    X(void, MemoryPoolBuilderSetStorage, (void *b, void *at, size_t n)) X(int, MemoryPoolInitialize, (void *p, const void *b)) \
    X(void, MemoryPoolFlushMappedRange, (const void *p, int64_t at, size_t n)) X(int, CommandBufferInitialize, (void *c, void *d)) \
    X(void, CommandBufferAddCommandMemory, (void *c, const void *p, int64_t at, size_t n)) X(void, CommandBufferAddControlMemory, (void *c, void *at, size_t n)) \
    X(void, CommandBufferBeginRecording, (void *c)) X(uint64_t, CommandBufferEndRecording, (void *c)) X(void, CommandBufferBarrier, (void *c, int f)) \
    X(void, CommandBufferCopyTextureToTexture, (void *c, const void *from, const void *fv, const NvnRegion *fr, const void *to, const void *tv, const NvnRegion *tr, int f)) \
    X(void, TextureBuilderSetDefaults, (void *b)) X(void, TextureBuilderSetDevice, (void *b, void *d)) X(void, TextureBuilderSetTarget, (void *b, int t)) \
    X(void, TextureBuilderSetFlags, (void *b, int f)) X(void, TextureBuilderSetFormat, (void *b, int f)) X(void, TextureBuilderSetSize2D, (void *b, int w, int h)) \
    X(void, TextureBuilderSetStride, (void *b, int64_t n)) X(void, TextureBuilderSetStorage, (void *b, void *p, int64_t at)) X(int, TextureInitialize, (void *t, const void *b)) \
    X(void, QueueSubmitCommands, (void *q, int n, const uint64_t *c)) X(void, QueueFenceSync, (void *q, void *s, int what, int f)) \
    X(int, SyncInitialize, (void *s, void *d)) X(int, SyncWait, (const void *s, uint64_t ns))
#define DECLARE(r, name, args) static r (*p_##name) args;
PROCS(DECLARE) USED(DECLARE)

#define FRAMES 4                        /* pictures the GPU may still be working on */
#define COMMAND_BYTES 0x10000
#define CONTROL_BYTES 0x4000
static void *g_device;
static NvnPool g_pool_pixels, g_pool_commands;
static _Alignas(0x1000) char g_command_memory[FRAMES][COMMAND_BYTES];
static _Alignas(16) char g_control_memory[FRAMES][CONTROL_BYTES];
static NvnCommands g_commands;
static NvnSmall g_sync[FRAMES];
static NvnCommands g_source[CANVASES][2];       /* the canvases as textures (0x100 is room enough for one): plain and sRGB, as the screen is */
static int g_sync_used[FRAMES], g_nvn;  /* g_nvn: 0 not set up, 1 ready, -1 it failed */

/* the screen's textures */
static struct { void *key; int n; void *t[8]; } g_screen[8];        /* key: a window, or the builder it is made from */
static _Atomic(void *) g_screen_texture[16];
static _Atomic int g_screen_textures;
static int is_screen(const void *t) {
    int n = atomic_load_explicit(&g_screen_textures, memory_order_acquire);
    for (int i = 0; i < n; i++) if (atomic_load_explicit(&g_screen_texture[i], memory_order_relaxed) == t) return 1;
    return 0;
}
static int screen_slot(void *key, int make) {
    for (int i = 0; i < 8; i++) if (g_screen[i].key == key) return i;
    for (int i = 0; make && i < 8; i++) if (!g_screen[i].key) { g_screen[i].key = key; return i; }
    return make ? 7 : -1;
}
static void my_WindowBuilderSetTextures(void *b, int n, void *const *t) {
    int k = screen_slot(b, 1);
    g_screen[k].key = b, g_screen[k].n = n > 8 ? 8 : n;
    for (int i = 0; i < g_screen[k].n; i++) {
        g_screen[k].t[i] = t[i];
        int c = atomic_load(&g_screen_textures);
        if (!is_screen(t[i]) && c < 16) atomic_store(&g_screen_texture[c], t[i]), atomic_store_explicit(&g_screen_textures, c + 1, memory_order_release);
    }
    if (n > 0) host_log("screen: %d textures of %d x %d, format 0x%x", n, p_TextureGetWidth(t[0]), p_TextureGetHeight(t[0]), p_TextureGetFormat(t[0]));
    p_WindowBuilderSetTextures(b, n, t);
}
static int my_WindowInitialize(void *w, const void *b) {
    int k = screen_slot((void *)b, 0);
    if (k >= 0) { int o = screen_slot(w, 1); if (o != k) g_screen[o] = g_screen[k], g_screen[k].key = NULL; g_screen[o].key = w; }
    return p_WindowInitialize(w, b);
}

static int pool_make(NvnPool *p, void *at, size_t n, int flags) {
    NvnSmall b = {0};
    p_MemoryPoolBuilderSetDefaults(&b), p_MemoryPoolBuilderSetDevice(&b, g_device), p_MemoryPoolBuilderSetFlags(&b, flags), p_MemoryPoolBuilderSetStorage(&b, at, n);
    return p_MemoryPoolInitialize(p, &b) & 1;
}
static int nvn_start(void) {
    int ok = pool_make(&g_pool_pixels, g_pixels, sizeof g_pixels, 4 | 0x20) && pool_make(&g_pool_commands, g_command_memory, sizeof g_command_memory, 2 | 0x20) &&   /* CPU cached / uncached, GPU cached */
             (p_CommandBufferInitialize(&g_commands, g_device) & 1);
    for (int i = 0; ok && i < CANVASES * 2; i++) {
        _Alignas(16) char b[0x100] = {0};
        p_TextureBuilderSetDefaults(b), p_TextureBuilderSetDevice(b, g_device), p_TextureBuilderSetTarget(b, 1), p_TextureBuilderSetFlags(b, 0x10);      /* 2D; in rows */
        p_TextureBuilderSetFormat(b, i & 1 ? 0x38 : 0x25), p_TextureBuilderSetSize2D(b, WIDE, HIGH), p_TextureBuilderSetStride(b, WIDE * 4);
        p_TextureBuilderSetStorage(b, &g_pool_pixels, (int64_t)(i / 2) * CANVAS_BYTES);
        ok = p_TextureInitialize(&g_source[i / 2][i & 1], b) & 1;
    }
    for (int i = 0; ok && i < FRAMES; i++) ok = p_SyncInitialize(&g_sync[i], g_device) & 1;
    if (!ok) host_log("no drawing: NVN refused");
    return ok ? 1 : -1;
}
static void my_QueuePresentTexture(void *q, void *w, int index) {
    uint64_t now = host_us(), n = atomic_fetch_add(&g_presents, 1) + 1;
    int k = screen_slot(w, 0), c = atomic_load_explicit(&g_show, memory_order_acquire);
    host_frame();
    if (k >= 0 && index >= 0 && index < g_screen[k].n) {
        void *t = g_screen[k].t[index];
        int W = p_TextureGetWidth(t), H = p_TextureGetHeight(t), at = (int)(n % FRAMES);
        static int was_w, was_h;
        if (W != was_w || H != was_h) host_log("shown: %d x %d, format 0x%x", W, H, p_TextureGetFormat(t)), was_w = W, was_h = H;
        if (c >= 0 && now < atomic_load(&g_show_until)) {
            if (!g_nvn) g_nvn = nvn_start();
            pthread_mutex_lock(&g_lock);
            c = atomic_load(&g_show);
            Canvas *v = c >= 0 ? &g_canvas[c] : NULL;
            if (g_nvn > 0 && v && v->areas && (!g_sync_used[at] || p_SyncWait(&g_sync[at], 100000000) < 2)) {     /* 0, 1: done */
                int f = p_TextureGetFormat(t), same = W == WIDE && H == HIGH;
                uint64_t handle;
                p_CommandBufferAddCommandMemory(&g_commands, &g_pool_commands, (int64_t)at * COMMAND_BYTES, COMMAND_BYTES);
                p_CommandBufferAddControlMemory(&g_commands, g_control_memory[at], CONTROL_BYTES);
                p_CommandBufferBeginRecording(&g_commands);
                p_CommandBufferBarrier(&g_commands, 1 | 2);             /* after everything the game drew */
                for (int i = 0; i < v->areas; i++) {
                    Area a = v->area[i];
                    int x = a.x * W / WIDE, y = a.y * H / HIGH;
                    NvnRegion r = {a.x, a.y, 0, a.w, a.h, 1}, to = {x, y, 0, (a.x + a.w) * W / WIDE - x, (a.y + a.h) * H / HIGH - y, 1};
                    if (to.w > 0 && to.h > 0) p_CommandBufferCopyTextureToTexture(&g_commands, &g_source[c][f == 0x38 || f == 0x9C], NULL, &r, t, NULL, &to, same ? 2 : 3);     /* 2D engine, smoothed */
                }
                p_CommandBufferBarrier(&g_commands, 1 | 2);
                handle = p_CommandBufferEndRecording(&g_commands);
                p_QueueSubmitCommands(q, 1, &handle);
                p_QueueFenceSync(q, &g_sync[at], 0, 0), g_sync_used[at] = 1;
                atomic_store(&v->used, n);
            }
            pthread_mutex_unlock(&g_lock);
        }
    }
    p_QueuePresentTexture(q, w, index);
}

/* ---- the game's own 2D */
static _Atomic int g_hide;
int draw_ui_visible(MtMod *m, int on) { (void)m; atomic_store(&g_hide, !on); return MT_OK; }
static struct { _Atomic(void *) c; _Atomic int screen, picture; } g_buffer[256];      /* does each command buffer draw to the screen, has it just drawn the 3D picture */
static int buffer_slot(void *c) {
    uint32_t h = (uint32_t)((uint64_t)c >> 4) * 2654435761u >> 24;
    for (int i = 0; i < 16; i++, h = (h + 1) & 255) {
        void *none = NULL, *o = atomic_load_explicit(&g_buffer[h].c, memory_order_relaxed);
        if (o == c || (!o && (atomic_compare_exchange_strong(&g_buffer[h].c, &none, c) || none == c))) return (int)h;
    }
    return -1;
}
static void my_CommandBufferSetRenderTargets(void *c, int n, void *const *t, const void *const *v, const void *d, const void *dv) {
    int k = buffer_slot(c);
    if (k >= 0) atomic_store_explicit(&g_buffer[k].screen, n > 0 && t && is_screen(t[0]), memory_order_relaxed);
    p_CommandBufferSetRenderTargets(c, n, t, v, d, dv);
}
#ifdef STADIUM_TEST
static volatile struct { uint32_t what, mode, n, frame, buffer, kept; } g_seen[512];       /* the last draws into a texture of the screen */
static _Atomic uint32_t g_seen_at;
static void seen(void *c, int what, int mode, int n) {
    int k = buffer_slot(c);
    if (k < 0 || !atomic_load(&g_buffer[k].screen)) return;
    uint32_t i = atomic_fetch_add(&g_seen_at, 1) & 511;
    g_seen[i].what = (uint32_t)what, g_seen[i].mode = (uint32_t)mode, g_seen[i].n = (uint32_t)n, g_seen[i].frame = (uint32_t)atomic_load(&g_presents), g_seen[i].buffer = (uint32_t)k, g_seen[i].kept = (uint32_t)atomic_load(&g_buffer[k].picture);
}
#else
#define seen(c, what, mode, n) ((void)0)
#endif
static int left_out(void *c, int what, int n) {     /* what: 0 DrawArrays */
    if (!atomic_load_explicit(&g_hide, memory_order_relaxed)) return 0;
    int k = buffer_slot(c);
    if (k < 0 || !atomic_load_explicit(&g_buffer[k].screen, memory_order_relaxed)) return 0;
    int after = atomic_exchange_explicit(&g_buffer[k].picture, !what && n == 3, memory_order_relaxed);
    return !(!what && n == 3) && !(after && what && n == 6);
}
static void my_CommandBufferDrawArrays(void *c, int m, int first, int n) { seen(c, 0, m, n); if (!left_out(c, 0, n)) p_CommandBufferDrawArrays(c, m, first, n); }
static void my_CommandBufferDrawArraysInstanced(void *c, int m, int first, int n, int base, int count) { seen(c, 1, m, n); if (!left_out(c, 1, n)) p_CommandBufferDrawArraysInstanced(c, m, first, n, base, count); }
static void my_CommandBufferDrawElements(void *c, int m, int t, int n, uint64_t at) { seen(c, 2, m, n); if (!left_out(c, 2, n)) p_CommandBufferDrawElements(c, m, t, n, at); }
static void my_CommandBufferDrawElementsBaseVertex(void *c, int m, int t, int n, uint64_t at, int base) { seen(c, 3, m, n); if (!left_out(c, 3, n)) p_CommandBufferDrawElementsBaseVertex(c, m, t, n, at, base); }
static void my_CommandBufferDrawElementsInstanced(void *c, int m, int t, int n, uint64_t at, int base, int count, int inst) { seen(c, 4, m, n); if (!left_out(c, 4, n)) p_CommandBufferDrawElementsInstanced(c, m, t, n, at, base, count, inst); }

/* The game has just filled in its table (twice: the second time with a device). Ours go in where the real ones are */
void draw_procs(void *device, void *(*get)(void *, const char *)) {
    static int locked;
    if (!locked) locked = 1, pthread_mutex_init(&g_lock, NULL);
    if (!device || !get) return;
    g_device = device;
    void **table = (void **)(main_base() + MAIN_PROCS), **end = (void **)(main_base() + MAIN_PROCS_END);
    int missing = 0;
#define GET(r, name, args) if (!(p_##name = (r (*) args)get(device, "nvn" #name))) missing++;
    PROCS(GET) USED(GET)
    if (missing) { host_log("no drawing: %d NVN functions are missing", missing); return; }
    int n = 0;
#define SWAP(r, name, args) for (void **p = table; p < end; p++) if (*p == (void *)p_##name) *p = (void *)my_##name, n++;
    PROCS(SWAP)
    host_log("NVN: %d functions replaced", n);
}

/* ---------------------------------------------------------------- the end of a tick: what was drawn in it becomes the picture */
void draw_frame(void) {
    static int stale;
    uint64_t now = host_us();
    if (now < g_message_until) {
        float w = (float)letters(g_message) * 30 * 0.5236f + 60;
        draw_rect(NULL, 960 - w / 2, 60, w, 64, 0x1B2145F4), draw_rect(NULL, 960 - w / 2, 120, w, 4, 0xFFD34DFF), draw_text(NULL, 960 - w / 2 + 30, 76, 30, 0xFFFFFFFF, g_message);
    }
    List *l = &g_list[g_now], *was = &g_list[!g_now];
    if (!l->n) { atomic_store(&g_show, -1), was->n = was->t = 0, stale = 0; return; }
    atomic_store(&g_show_until, now + 400000);
    if (stale || l->n != was->n || l->t != was->t || memcmp(l->s, was->s, (size_t)l->n * sizeof(Shape)) || memcmp(l->text, was->text, (size_t)l->t)) {
        uint64_t shown = atomic_load(&g_presents);
        int c = -1, show = atomic_load(&g_show);
        for (int i = 0; i < CANVASES; i++) if (i != show && (!atomic_load(&g_canvas[i].used) || atomic_load(&g_canvas[i].used) + FRAMES < shown + 1)) { c = i; break; }
        stale = c < 0;                  /* the GPU still reads them all: at the next tick */
        if (c >= 0) {
            pthread_mutex_lock(&g_lock);        /* not while a picture is being put together */
            pthread_mutex_unlock(&g_lock);
            paint(&g_canvas[c], (uint32_t *)g_pixels[c], l);
            if (g_nvn > 0) p_MemoryPoolFlushMappedRange(&g_pool_pixels, (int64_t)c * CANVAS_BYTES, CANVAS_BYTES);
            atomic_store_explicit(&g_show, c, memory_order_release);
        }
    }
    g_now = !g_now, g_list[g_now].n = g_list[g_now].t = 0;
}
