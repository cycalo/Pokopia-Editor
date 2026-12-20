/* What the emulator / Switch build of Resident Battle Stadium runs on in place of Recompia (Modtopia): see host.c. */
#pragma once
#include <modtopia/modtopia.h>
#include <stddef.h>
#include <stdint.h>

/* Where things are in main (game 3.0.0, build 24b7f2793553d9d2) */
enum {
    MAIN_P_GAME = 0x36E3C50,                        /* [main + this] = the game manager: what Modtopia calls GameMgr */
    MAIN_PROCS = 0x3854B00, MAIN_PROCS_END = 0x3856300,   /* the game's table of NVN functions */
    MAIN_PAD_FULLKEY = 0x288CA30, MAIN_PAD_HANDHELD = 0x288CA40, MAIN_PAD_JOYDUAL = 0x288CA50,   /* its nn::hid::GetNpadState imports */
};
#define MODULE_AT 0x3FE0000                         /* this module, from main: main and the game's subsdk0 lie before it */

/* Registers at a hook point, as trampolines.S leaves them */
struct MtHookCtx {
    uint64_t x[32], nzcv, pad;                      /* x[31] = sp */
    uint8_t v[32][16];
};
_Static_assert(offsetof(struct MtHookCtx, nzcv) == 0x100 && offsetof(struct MtHookCtx, v) == 0x110, "trampolines.S");

extern char module_head[];                          /* the first byte of this module */
static inline uint64_t main_base(void) { return (uint64_t)module_head - MODULE_AT; }

void host_log(const char *fmt, ...);
uint64_t host_us(void);
void host_sleep(int ms);
int host_thread(void (*fn)(void));                  /* a thread with a low priority and a stack of 4 MB; only one */
int host_today(void);                               /* yyyymmdd */
int host_file_read(char *out, int n);               /* the record on the SD card: its length, -1 none */
int host_file_write(const char *text);

/* the picture (draw.c) */
void draw_procs(void *device, void *(*get)(void *, const char *));
int draw_rect(MtMod *m, float x, float y, float w, float h, uint32_t c);
int draw_text(MtMod *m, float x, float y, float size, uint32_t c, const char *s);
void draw_frame(void);                              /* the shapes since the last call are one picture */
void draw_message(const char *text, double seconds);
int draw_ui_visible(MtMod *m, int on);
void host_frame(void);                              /* the game presents a picture */
