/* What the player sees on top of the picture. Places are in the game's 2D space, 1920 by 1080.
 * Where the host does not draw for mods (Recompia up to 0.25.7), every screen is a text in the host's message box instead: see txt(). */
#pragma once
#include "game.h"

#include <stdarg.h>

/* ---------------------------------------------------------------- colours */
enum {
    C_INK = 0x1B2140FF, C_PANEL = 0x1B2145E8, C_PANEL2 = 0x2A3264F0, C_LINE = 0x5566B0FF, C_TEXT = 0xFFFFFFFF, C_DIM = 0xB9C3EAFF, C_GOLD = 0xFFD34DFF,
    C_SEL = 0x4C6FFFFF, C_GREEN = 0x55D66BFF, C_YELLOW = 0xF7C948FF, C_RED = 0xF0565AFF, C_SHADE = 0x0A0E24A0,
};
static const struct { const char *name; uint32_t colour; } TYPES[] = {
    {"Normal", 0x9FA19FFF}, {"Fire", 0xE62829FF}, {"Water", 0x2980EFFF}, {"Electric", 0xE8B400FF}, {"Grass", 0x3FA129FF}, {"Ice", 0x3DC7E8FF}, {"Fighting", 0xE07000FF},
    {"Poison", 0x9141CBFF}, {"Ground", 0x915121FF}, {"Flying", 0x6E9FE0FF}, {"Psychic", 0xEF4179FF}, {"Bug", 0x8A9A19FF}, {"Rock", 0xA89B6AFF}, {"Ghost", 0x704170FF},
    {"Dragon", 0x5060E1FF}, {"Dark", 0x50413FFF}, {"Steel", 0x5A9FB5FF}, {"Fairy", 0xE060E0FF},
};
#define TYPE_COUNT ((int)(sizeof TYPES / sizeof TYPES[0]))
static int type_index(const char *n) {
    for (int i = 0; i < TYPE_COUNT; i++) if (!strcmp(TYPES[i].name, n)) return i;
    return 0;
}

/* ---------------------------------------------------------------- shapes */
static int g_draws = -1;                /* the host draws for mods: -1 not known yet */
static int hud_draws(void) {
    if (g_draws < 0) g_draws = MT_HOST_HAS(H, draw_text) && H->draw_rect && H->draw_text && H->draw_rect(M, -10, -10, 1, 1, 0) == MT_OK;
    return g_draws;
}
static void rect(float x, float y, float w, float h, uint32_t c) { if (w > 0 && h > 0 && hud_draws()) H->draw_rect(M, x, y, w, h, c); }
static void panel(float x, float y, float w, float h, float r, uint32_t c) {   /* rounded corners, from a few strips (none overlap: the colour may be see-through) */
    static const float INSET[5] = {1.0f, 0.55f, 0.32f, 0.16f, 0.05f}, DOWN[6] = {0, 0.1f, 0.24f, 0.42f, 0.65f, 1.0f};
    if (r * 2 > h) r = h / 2;
    for (int i = 0; i < 5; i++) {
        float y0 = r * DOWN[i], dy = r * (DOWN[i + 1] - DOWN[i]), in = r * INSET[i];
        rect(x + in, y + y0, w - 2 * in, dy, c), rect(x + in, y + h - y0 - dy, w - 2 * in, dy, c);
    }
    rect(x, y + r, w, h - 2 * r, c);
}
#define CHAR_W 0.5236f                  /* the host's font has one width for all letters: this much of the size */
static int letters(const char *s) { int n = 0; for (; *s; s++) n += (*s & 0xC0) != 0x80; return n; }
static float text_w(const char *s, float size) { return (float)letters(s) * size * CHAR_W; }
static void text(float x, float y, float size, uint32_t c, const char *s) { if (hud_draws() && *s) H->draw_text(M, x, y, size, c, s); }
static void textf(float x, float y, float size, uint32_t c, const char *fmt, ...) {
    char b[256];
    va_list ap;
    va_start(ap, fmt), vsnprintf(b, sizeof b, fmt, ap), va_end(ap);
    text(x, y, size, c, b);
}
static void text_mid(float x, float y, float size, uint32_t c, const char *s) { text(x - text_w(s, size) / 2, y, size, c, s); }
static void text_end(float x, float y, float size, uint32_t c, const char *s) { text(x - text_w(s, size), y, size, c, s); }
/* lines of at most w wide, at most `rows` of them; the height used */
static float text_wrap(float x, float y, float w, float size, uint32_t c, int rows, const char *s) {
    int max = (int)(w / (size * CHAR_W * 1.06f));     /* letters end on whole pixels: up to this much wider */
    float y0 = y;
    while (*s && rows-- > 0) {
        char line[256];
        int n = 0, len = 0, cut = -1;
        for (const char *p = s; *p && len <= max && n < 250; p++) {
            if (*p == ' ') cut = n;
            if ((*p & 0xC0) != 0x80) len++;
            if (len > max) break;
            line[n++] = *p;
        }
        if (s[n] && cut > 0 && s[n] != ' ') n = cut;
        if (!rows && s[n] && n > 3) memcpy(line + n - 3, "...", 3);
        line[n] = 0;
        text(x, y, size, c, line);
        s += n;
        while (*s == ' ') s++;
        y += size * 1.22f;
    }
    return y - y0;
}
static void type_chip(float x, float y, float w, float h, const char *type) {
    panel(x, y, w, h, 6, TYPES[type_index(type)].colour);
    text_mid(x + w / 2, y + (h - h * 0.72f) / 2, h * 0.72f, C_TEXT, type);
}
static uint32_t hp_colour(float part) { return part > 0.5f ? C_GREEN : part > 0.2f ? C_YELLOW : C_RED; }
static void hp_bar(float x, float y, float w, float h, float part) {
    panel(x - 2, y - 2, w + 4, h + 4, 6, 0x0A0E24FF);
    if (part > 0) panel(x, y, w * clampf(part, 0.012f, 1), h, 4, hp_colour(part));
}
static uint32_t fade(uint32_t c, float a) { return (c & 0xFFFFFF00) | (uint32_t)((float)(c & 255) * clampf(a, 0, 1)); }

/* ---------------------------------------------------------------- the same as text, for a host that cannot draw */
static char g_txt[1500], g_txt_was[1500];
static int g_txt_n;
static uint64_t g_txt_at;
static void txt(const char *fmt, ...) {
    va_list ap;
    if (hud_draws() || g_txt_n >= (int)sizeof g_txt - 1) return;
    va_start(ap, fmt);
    int n = vsnprintf(g_txt + g_txt_n, sizeof g_txt - (size_t)g_txt_n, fmt, ap);
    va_end(ap);
    if (n > 0) g_txt_n += n;
    if (g_txt_n > (int)sizeof g_txt - 1) g_txt_n = sizeof g_txt - 1;
}
static void txt_show(void) {
    if (hud_draws()) return;
    uint64_t now = ms_now();
    if (g_txt_n && (strcmp(g_txt, g_txt_was) || now - g_txt_at > 700)) H->notify(M, g_txt, 1.5), g_txt_at = now, memcpy(g_txt_was, g_txt, sizeof g_txt_was);
    g_txt_n = 0, g_txt[0] = 0;
}
static const char *txt_bar(float part) {
    static char b[16];
    int n = part <= 0 ? 0 : (int)(part * 10 + 0.99f);
    for (int i = 0; i < 10; i++) b[i] = i < n ? '#' : '.';
    b[10] = 0;
    return b;
}

/* ---------------------------------------------------------------- the buttons: what was pressed this tick, held directions repeat */
enum { B_UP = 1u << 16, B_DOWN = 1u << 17, B_LEFT = 1u << 18, B_RIGHT = 1u << 19 };
static uint32_t g_press, g_held;
static uint64_t g_repeat_at;
static int g_keys;                      /* the player uses the keyboard: its keys are named, not the buttons */
static int key(const char *k) { return H->key_down && H->key_down(M, k) > 0; }
static void input_tick(void) {
    MtPad p = {0};
    uint64_t now = ms_now();
    if (!H->pad_read || H->pad_read(M, 0, &p) != MT_OK) { g_press = 0; return; }
    uint32_t b = p.buttons & 0xFFFF;
    if (p.buttons & MT_PAD_UP || p.ly > 16000 || p.ry > 16000) b |= B_UP;
    if (p.buttons & MT_PAD_DOWN || p.ly < -16000 || p.ry < -16000) b |= B_DOWN;
    if (p.buttons & MT_PAD_LEFT || p.lx < -16000 || p.rx < -16000) b |= B_LEFT;
    if (p.buttons & MT_PAD_RIGHT || p.lx > 16000 || p.rx > 16000) b |= B_RIGHT;
    g_press = b & ~g_held;
    uint32_t dir = b & (B_UP | B_DOWN | B_LEFT | B_RIGHT | MT_PAD_L | MT_PAD_R);
    if (dir && dir == (g_held & (B_UP | B_DOWN | B_LEFT | B_RIGHT | MT_PAD_L | MT_PAD_R))) {
        if (now >= g_repeat_at) g_press |= dir, g_repeat_at = now + 90;
    } else g_repeat_at = now + 380;
    if (b & ~g_held) g_keys = key("W") || key("A") || key("S") || key("D") || key("E") || key("F") || key("Q") || key("Return") || key("Space") || key("Tab") || key("Escape") ||
                              key("Left Shift") || key("Backspace") || key("Up") || key("Down") || key("Left") || key("Right") || key("1") || key("2") || key("3") || key("4");
    g_held = b;
}
static int pressed(uint32_t b) { return (g_press & b) != 0; }
/* A hint: "[A] Choose". In the host's own keys when the player has a keyboard (Recompia's defaults) */
static const char *button(char b) {
    if (!g_keys) { static char s[2]; s[0] = b, s[1] = 0; return b == '+' ? "+" : s; }
    switch (b) { case 'A': return "E"; case 'B': return "Shift"; case 'X': return "Tab"; case 'Y': return "F"; case 'L': return "Q"; case 'R': return "Space"; case '+': return "Esc"; }
    return "?";
}
static float hint(float x, float y, char b, const char *what) {   /* to the right of x; the width */
    const char *k = button(b);
    float s = 24, w = text_w(k, s) + 20;
    if (*what) panel(x - 6, y - 5, w + 26 + text_w(what, s), 44, 14, 0x1B2145C0);      /* readable on bright ground too */
    panel(x, y, w, 34, 10, 0xFFFFFFFF), text(x + 10, y + 5, s, C_INK, k), text(x + w + 10, y + 5, s, C_TEXT, what);
    txt("[%s] %s   ", k, what);
    return w + 10 + text_w(what, s) + 34;
}
