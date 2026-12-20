/* From the counter to the reward: the steps, the menus, the score. */
#pragma once
#include "director.h"
#include "engine.h"
#include "hud.h"

#include <time.h>

enum { ST_OFF, ST_MENU, ST_TEAM, ST_LEAVE, ST_ARRIVE, ST_INTRO, ST_PLAY, ST_CHOOSE, ST_WAIT, ST_RESULT, ST_HOME, ST_DOOR, ST_LAND };
static int g_st;
static uint64_t g_st_at;

/* ---------------------------------------------------------------- the lobby: the same in every town with a rebuilt Pokemon Center */
#define LOBBY_Y 54.0f
static const float EXIT_X = 1968.0f, EXIT_Z = 1979.6f, COUNTER_X = 1968.5f, COUNTER_Z = 1967.2f;
static int indoors(void) { uint64_t w = r64(MAIN + P_WORLD); return w && r8(w + 0x8BDFF48); }
static V3f g_out_pos;                   /* in front of the Center's door, where one comes out */
static float g_out_yaw;

/* ---------------------------------------------------------------- what is kept between battles (the mod's own folder) */
static const char *const LEVELS[4] = {"Easy", "Normal", "Hard", "Champion"};
static const int COINS[4] = {50, 100, 200, 400};
static struct { int mode, level, team[2][TEAM_MAX], streak, best, won, lost, day; } g_rec;   /* day: of the last double reward */
#ifdef STADIUM_SWITCH
static int today(void) { return host_today(); }
static int rec_read(char *out, int n) { return host_file_read(out, n); }
static void rec_write(const char *t) { if (!host_file_write(t)) WARN("the record was not written"); }
#else
static int today(void) { time_t t = time(NULL); struct tm *l = localtime(&t); return l ? (l->tm_year + 1900) * 10000 + (l->tm_mon + 1) * 100 + l->tm_mday : 0; }
static const char *rec_path(void) { static char p[600]; snprintf(p, sizeof p, "%s/record.txt", H->data_dir(M)); return p; }
static int rec_read(char *out, int n) {
    FILE *f = fopen(rec_path(), "rb");
    if (!f) return -1;
    size_t got = fread(out, 1, (size_t)n - 1, f);
    fclose(f);
    out[got] = 0;
    return (int)got;
}
static void rec_write(const char *t) {
    FILE *f = fopen(rec_path(), "wb");
    if (f) fputs(t, f), fclose(f);
}
#endif
static void rec_load(void) {
    char f[500];
    memset(&g_rec, 0, sizeof g_rec), g_rec.level = 1;
    if (rec_read(f, sizeof f) < 0) return;
    int *t = g_rec.team[0], *u = g_rec.team[1];
    if (sscanf(f, "mode %d level %d singles %d %d %d doubles %d %d %d %d streak %d best %d won %d lost %d day %d", &g_rec.mode, &g_rec.level, t, t + 1, t + 2, u, u + 1, u + 2, u + 3,
               &g_rec.streak, &g_rec.best, &g_rec.won, &g_rec.lost, &g_rec.day) < 2) g_rec.level = 1;
    g_rec.mode &= 1, g_rec.level &= 3;
}
static void rec_save(void) {
    char f[500];
    const int *t = g_rec.team[0], *u = g_rec.team[1];
    snprintf(f, sizeof f, "mode %d\nlevel %d\nsingles %d %d %d\ndoubles %d %d %d %d\nstreak %d\nbest %d\nwon %d\nlost %d\nday %d\n", g_rec.mode, g_rec.level, t[0], t[1], t[2], u[0], u[1], u[2], u[3], g_rec.streak,
            g_rec.best, g_rec.won, g_rec.lost, g_rec.day);
    rec_write(f);
}
static int team_size(int mode) { return mode ? 4 : 3; }
static int reward(int *bonus, int *daily) {     /* for a win now: the level's coins, 10 % more for each win before it (up to half), the day's first one double */
    int c = COINS[g_rec.level];
    *bonus = c * (g_rec.streak > 5 ? 5 : g_rec.streak) / 10, *daily = g_rec.day != today();
    return (c + *bonus) * (*daily ? 2 : 1);
}

/* ---------------------------------------------------------------- input and the game's own */
static int g_block;                     /* 1 everything, 2 only Y (at the counter) */
static void hold_game(int on) {                 /* the game gets nothing from the player, and shows nothing of its own over the picture */
    MtPad all = {.buttons = 0xFFFF, .lx = 1, .ly = 1, .rx = 1, .ry = 1};
    if (on != g_block) H->pad_block(M, 0, on ? &all : NULL), g_block = on;
}
static void hide_ui(int on) { static int was; if (on != was && MT_HOST_HAS(H, ui_visible) && H->ui_visible) H->ui_visible(M, !on), was = on; }
/* The player cannot be turned from outside: a short push of the stick does it. yaw: where to look */
static void push_to(float yaw) {
    float dx = sinf(yaw), dz = cosf(yaw), fx = g_fwd_x, fz = g_fwd_z;
    MtPad p = {.lx = (int16_t)(30000 * (dz * fx - dx * fz)), .ly = (int16_t)(30000 * (dx * fx + dz * fz))};
    H->pad_hold(M, 0, &p);
}
static void press_a(int on) { MtPad a = {.buttons = MT_PAD_A}; H->pad_hold(M, 0, on ? &a : NULL); }
static void go(int st) { g_st = st, g_st_at = ms_now(); }
static uint64_t in_st(void) { return ms_now() - g_st_at; }

/* ---------------------------------------------------------------- the residents one can choose */
static Entry *g_pick[FORMS_MAX];
static int g_picks, g_sort, g_cur;
static int by_name(const void *a, const void *b) { return strcmp((*(Entry *const *)a)->name, (*(Entry *const *)b)->name); }
static int by_strength(const void *a, const void *b) { int m = g_rec.mode; return (*(Entry *const *)b)->rating[m] - (*(Entry *const *)a)->rating[m]; }
static void picks_sort(void) { qsort(g_pick, (size_t)g_picks, sizeof g_pick[0], g_sort ? by_strength : by_name); }
static void picks_load(void) {
    g_picks = 0;
    for (int i = 0; i < g_entries; i++) if (befriended(g_entry[i].form)) g_pick[g_picks++] = &g_entry[i];
    picks_sort();
    for (int m = 0; m < 2; m++) {               /* a team from another save: only who lives here */
        int *t = g_rec.team[m], n = 0;
        for (int i = 0; i < TEAM_MAX; i++) if (t[i] && i < team_size(m) && befriended((uint16_t)t[i]) && entry_of(t[i])) t[n++] = t[i];
        while (n < TEAM_MAX) t[n++] = 0;
    }
}
static int team_count(void) { int n = 0; while (n < team_size(g_rec.mode) && g_rec.team[g_rec.mode][n]) n++; return n; }

/* ---------------------------------------------------------------- drawing: the parts several screens use */
static void backdrop(const char *title) {
    rect(0, 0, 1920, 1080, 0x0A0E24E6);
    rect(0, 0, 1920, 96, C_PANEL), rect(0, 96, 1920, 4, C_GOLD);
    text(60, 24, 48, C_TEXT, title);
    char b[64];
    snprintf(b, sizeof b, "Life Coins %u", coins_get());
    text_end(1860, 32, 32, C_GOLD, b);
    txt("== %s ==\n", title);
}
static const char *eff_word(int e) { return e == 255 ? "" : e == 0 ? "No effect" : e < 4 ? "Not very effective" : e == 4 ? "Effective" : "Super effective"; }
static uint32_t eff_colour(int e) { return e == 255 ? C_DIM : e == 0 ? 0x8C93B8FF : e < 4 ? 0xF0A35AFF : e == 4 ? C_DIM : C_GREEN; }
static uint32_t status_colour(const char *s) { return !strcmp(s, "brn") ? 0xE0602FFF : !strcmp(s, "par") ? 0xD8A800FF : !strcmp(s, "slp") ? 0x7A86A8FF : !strcmp(s, "frz") ? 0x4AB8DCFF : 0x9A4CC8FF; }
static const char *status_word(const char *s) { return !strcmp(s, "brn") ? "BRN" : !strcmp(s, "par") ? "PAR" : !strcmp(s, "slp") ? "SLP" : !strcmp(s, "frz") ? "FRZ" : !strcmp(s, "tox") ? "TOX" : "PSN"; }
static void plate_draw(int s, float x, float y, int marked) {
    Plate *p = &g_plate[s];
    if (!p->on) return;
    uint64_t since = ms_now() - p->hurt_at;
    if (p->hurt_at && since < 350) x += sinf((float)since * 0.09f) * 9.0f;
    const float w = 470, h = 112;
    if (marked) panel(x - 6, y - 6, w + 12, h + 12, 24, C_GOLD);
    panel(x, y, w, h, 20, C_PANEL);
    rect(x + 20, y + h - 4, w - 40, 4, s < 2 ? 0x5087F0FF : 0xE0525AFF);
    text(x + 24, y + 12, 34, C_TEXT, p->name);
    if (p->status[0]) {
        panel(x + w - 96, y + 14, 74, 32, 8, status_colour(p->status));
        text_mid(x + w - 59, y + 18, 24, C_TEXT, status_word(p->status));
    }
    hp_bar(x + 24, y + 56, w - 48, 16, p->shown / (float)p->max);
    int now = (int)(p->shown + 0.5f), part = p->shown <= 0 ? 0 : (int)clampf(p->shown * 100 / (float)p->max + 0.5f, 1, 100);
    char b[32];
    if (s < 2) snprintf(b, sizeof b, "%d / %d", now, p->max); else snprintf(b, sizeof b, "%d%%", part);
    text_end(x + w - 24, y + 78, 24, C_DIM, b);
    txt("%s%-12s %s %3d%% %s\n", s < 2 ? "  " : "* ", p->name, txt_bar(p->shown / (float)p->max), part, p->status[0] ? status_word(p->status) : "");
}
static void balls_draw(float x, float y, int side, int dir) {     /* how many are left */
    for (int i = 0; i < g_size; i++) panel(x + (float)(dir * i) * 34, y, 26, 26, 13, i < g_left[side] ? (side ? 0xE0525AFF : 0x5087F0FF) : 0x3A4060C0);
}
static void battle_draw(int mark) {
    for (int i = 0; i < 2; i++) plate_draw(2 + i, 1390, 50 + (float)i * 130, mark == 3 + i);
    for (int i = 0; i < 2; i++) plate_draw(i, 60, 906 - (g_doubles ? (float)(1 - i) * 130 : 0), mark == 1 + i);
    balls_draw(1834, g_doubles ? 308 : 178, 1, -1), balls_draw(62, g_doubles ? 738 : 866, 0, 1);
    if (g_turn) panel(40, 34, 150, 48, 14, C_PANEL), textf(62, 44, 28, C_TEXT, "Turn %d", g_turn);
}
static void say_draw(const char *t) {
    if (!t[0]) return;
    panel(570, 940, 780, 92, 24, C_PANEL);
    int n = letters(t);
    if (n <= 48) text_mid(960, 968, 28, C_TEXT, t); else text_wrap(600, 952, 730, 27, C_TEXT, 2, t);
    txt("\n%s\n", t);
}

/* ---------------------------------------------------------------- the first menu */
static int g_row;
static void menu_tick(void) {
    static const char *const MODES[2] = {"Singles", "Doubles"}, *const ABOUT[4] = {"Weaker than your team, makes simple choices", "As strong as your team, makes good choices", "Stronger than your team, thinks a turn ahead",
                                                                                 "Much stronger, thinks far ahead, legendary Pokémon"};
    int n = team_count(), size = team_size(g_rec.mode), ready = n == size, bonus, daily, coins = reward(&bonus, &daily);
    if (pressed(B_UP)) g_row = (g_row + 3) % 4;
    if (pressed(B_DOWN)) g_row = (g_row + 1) % 4;
    int turn = pressed(B_RIGHT) || (pressed(MT_PAD_A) && g_row < 2) ? 1 : pressed(B_LEFT) ? -1 : 0;
    if (turn && g_row == 0) g_rec.mode ^= 1;
    if (turn && g_row == 1) g_rec.level = (g_rec.level + turn + 4) % 4;
    if (pressed(MT_PAD_B)) { rec_save(); hold_game(0); go(ST_OFF); return; }
    if (pressed(MT_PAD_A) && (g_row == 2 || (g_row == 3 && !ready))) { picks_load(); g_cur = 0; go(ST_TEAM); return; }
    if (pressed(MT_PAD_A) && g_row == 3) { rec_save(); go(ST_LEAVE); return; }

    backdrop("Battle Stadium");
    const char *const NAMES[4] = {"Battle", "Difficulty", "Team", "Start"};
    for (int i = 0; i < 4; i++) {
        float y = 170 + (float)i * 150;
        panel(120, y, 1100, 124, 24, i == g_row ? C_SEL : C_PANEL2);
        text(160, y + 40, 40, C_TEXT, NAMES[i]);
        char b[160] = "";
        if (i == 0) snprintf(b, sizeof b, "<  %s  >", MODES[g_rec.mode]); else if (i == 1) snprintf(b, sizeof b, "<  %s  >", LEVELS[g_rec.level]);
        else if (i == 3) snprintf(b, sizeof b, "%s", ready ? "Ready" : "Choose your team first");
        if (i != 2) text(520, y + (i < 2 ? 22 : 40), 40, i == 3 && !ready ? C_DIM : C_GOLD, b);
        if (i == 0) text(520, y + 76, 26, i == g_row ? C_TEXT : C_DIM, g_rec.mode ? "Bring 4, two fight at a time" : "Bring 3, one fights at a time");
        if (i == 1) text(520, y + 76, 26, i == g_row ? C_TEXT : C_DIM, ABOUT[g_rec.level]);
        if (i == 2) for (int k = 0; k < size; k++) {
            Entry *e = entry_of(g_rec.team[g_rec.mode][k]);
            panel(500 + (float)k * 176, y + 32, 166, 60, 14, e ? C_INK : 0x1B214070);
            if (e) { float s = fminf(26, 150 / (text_w(e->name, 1) + 0.01f)); text_mid(583 + (float)k * 176, y + 62 - s / 2, s, C_TEXT, e->name); } else text_mid(583 + (float)k * 176, y + 48, 28, C_DIM, "-");
            char *end = b + strlen(b);
            snprintf(end, sizeof b - (size_t)(end - b), "%s%s", k ? ", " : "", e ? e->name : "-");
        }
        txt("%s%s: %s\n", i == g_row ? "> " : "   ", NAMES[i], b);
    }
    panel(1280, 170, 520, 574, 24, C_PANEL2);
    text(1320, 200, 36, C_TEXT, "Reward for a win");
    textf(1320, 256, 64, C_GOLD, "%d", coins), text(1320 + text_w("0000", 64), 284, 30, C_GOLD, "Life Coins");
    textf(1320, 350, 26, C_DIM, "%s: %d", LEVELS[g_rec.level], COINS[g_rec.level]);
    textf(1320, 386, 26, bonus ? C_GREEN : C_DIM, "Win streak: +%d", bonus);
    text(1320, 422, 26, daily ? C_GREEN : C_DIM, daily ? "First win today: doubled" : "First win today: taken");
    rect(1320, 474, 440, 3, C_LINE);
    textf(1320, 500, 28, C_TEXT, "Streak  %d", g_rec.streak), textf(1320, 542, 28, C_TEXT, "Best    %d", g_rec.best);
    textf(1320, 584, 28, C_TEXT, "Won     %d", g_rec.won), textf(1320, 626, 28, C_TEXT, "Lost    %d", g_rec.lost);
    txt("Win: %d Life Coins   Streak %d (best %d)\n", coins, g_rec.streak, g_rec.best);
    float x = 120;
    x += hint(x, 1000, 'A', g_row == 2 ? "Choose team" : g_row == 3 ? "Start" : "Change"), hint(x, 1000, 'B', "Close");
}

/* ---------------------------------------------------------------- the team screen */
#define COLS 4
#define ROWS 10
static int in_team(int form) { for (int i = 0; i < team_size(g_rec.mode); i++) if (g_rec.team[g_rec.mode][i] == form) return i + 1; return 0; }
static void team_toggle(int form) {
    int *t = g_rec.team[g_rec.mode], at = in_team(form), n = team_count();
    if (at) { for (int i = at - 1; i < TEAM_MAX - 1; i++) t[i] = t[i + 1]; t[TEAM_MAX - 1] = 0; } else if (n < team_size(g_rec.mode)) t[n] = form;
}
static void card_draw(Entry *e) {
    static const char *const ST[6] = {"HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed"};
    static int asked, asked_mode;
    char *a;
    if (atomic_load(&g_eng) == ENG_DONE && (a = engine_answer())) card_read(a, asked_mode), free(a);
    if ((g_card.form != e->form || g_card.mode != g_rec.mode) && (asked != e->form || asked_mode != g_rec.mode || atomic_load(&g_eng) == ENG_IDLE)) {
        char q[64];
        snprintf(q, sizeof q, "card\t%s\t%d", g_rec.mode ? "doubles" : "singles", e->form);
        if (engine_ask(q)) asked = e->form, asked_mode = g_rec.mode;
    }
    panel(1240, 130, 640, 840, 24, C_PANEL2);
    text(1270, 150, 40, C_TEXT, e->name);
    type_chip(1270, 206, 130, 34, e->types[0]);
    if (e->types[1][0]) type_chip(1410, 206, 130, 34, e->types[1]);
    textf(1600, 208, 26, C_DIM, "Strength %d", e->rating[g_rec.mode]);
    txt("\n%s  %s%s%s", e->name, e->types[0], e->types[1][0] ? "/" : "", e->types[1]);
    if (g_card.form != e->form || g_card.mode != g_rec.mode) { txt("\n"); return; }
    for (int i = 0; i < 6; i++) {
        float x = 1270 + (float)(i % 2) * 300, y = 262 + (float)(i / 2) * 44;
        text(x, y, 24, C_DIM, ST[i]), textf(x + 112, y, 24, C_TEXT, "%3d", g_card.stats[i]);
        rect(x + 160, y + 8, 110, 12, C_INK), rect(x + 160, y + 8, 110 * clampf((float)g_card.stats[i] / (i ? 220.0f : 260.0f), 0, 1), 12, C_GREEN);
    }
    textf(1270, 404, 26, C_GOLD, "%s", g_card.ability);
    text_wrap(1270, 436, 570, 21, C_DIM, 2, g_card.ability_text);
    textf(1270, 500, 26, C_GOLD, "%s", g_card.item);
    text_wrap(1270, 532, 570, 21, C_DIM, 2, g_card.item_text);
    for (int i = 0; i < g_card.moves; i++) {
        Move *m = &g_card.move[i];
        float y = 598 + (float)i * 92;
        panel(1264, y, 592, 84, 14, C_INK), panel(1264, y, 12, 84, 6, TYPES[type_index(m->type)].colour);
        text(1290, y + 10, 27, C_TEXT, m->name), type_chip(1610, y + 12, 112, 28, m->type);
        if (m->power) textf(1736, y + 12, 24, C_DIM, "%d", m->power); else text(1736, y + 12, 24, C_DIM, "Status");
        text_wrap(1290, y + 48, 550, 20, C_DIM, 1, m->text);
        txt("%s%s", i ? ", " : "\n", m->name);
    }
    txt("\n%s, %s\n", g_card.ability, g_card.item);
}
static void team_tick(void) {
    int size = team_size(g_rec.mode), n = team_count(), page = COLS * ROWS;
    if (!g_picks) { if (pressed(MT_PAD_B | MT_PAD_A)) go(ST_MENU); backdrop("Choose your team"); text_mid(960, 500, 40, C_TEXT, "Befriend some Pokémon first"); txt("Befriend some Pokémon first\n"); return; }
    if (pressed(B_LEFT)) g_cur--;
    if (pressed(B_RIGHT)) g_cur++;
    if (pressed(B_UP)) g_cur -= COLS;
    if (pressed(B_DOWN)) g_cur += COLS;
    if (pressed(MT_PAD_L)) g_cur -= page;
    if (pressed(MT_PAD_R)) g_cur += page;
    g_cur = g_cur < 0 ? (pressed(MT_PAD_L) ? 0 : (g_cur + g_picks) % g_picks) : g_cur >= g_picks ? (pressed(MT_PAD_R) ? g_picks - 1 : g_cur % g_picks) : g_cur;
    if (g_cur < 0) g_cur = 0;
    if (pressed(MT_PAD_X)) { Entry *e = g_pick[g_cur]; g_sort ^= 1, picks_sort(); for (int i = 0; i < g_picks; i++) if (g_pick[i] == e) g_cur = i; }
    if (pressed(MT_PAD_Y)) {                    /* a random team */
        int *t = g_rec.team[g_rec.mode];
        memset(t, 0, sizeof g_rec.team[0]);
        for (int tries = 0; team_count() < size && team_count() < g_picks && tries < 500; tries++) { int f = g_pick[(H->time_ns() / 100 + (uint64_t)tries * 7919) % (uint64_t)g_picks]->form; if (!in_team(f)) team_toggle(f); }
    }
    if (pressed(MT_PAD_A)) team_toggle(g_pick[g_cur]->form), n = team_count();
    if (pressed(MT_PAD_B) || (pressed(MT_PAD_PLUS) && n == size)) { rec_save(); g_row = n == size ? 3 : 2; go(ST_MENU); return; }

    backdrop("Choose your team");
    textf(700, 32, 32, n == size ? C_GREEN : C_TEXT, "%d of %d chosen", n, size);
    txt("%d of %d chosen\n", n, size);
    int first = g_cur / page * page;
    for (int i = first; i < first + page && i < g_picks; i++) {
        Entry *e = g_pick[i];
        int k = i - first, at = in_team(e->form);
        float x = 40 + (float)(k % COLS) * 296, y = 130 + (float)(k / COLS) * 84;
        panel(x, y, 286, 74, 16, i == g_cur ? C_SEL : at ? 0x2F6B4AF0 : C_PANEL2);
        float s = fminf(27, (at ? 200 : 250) / (text_w(e->name, 1) + 0.01f));
        text(x + 18, y + 14, s, C_TEXT, e->name);
        rect(x + 18, y + 50, 60, 9, TYPES[type_index(e->types[0])].colour);
        if (e->types[1][0]) rect(x + 84, y + 50, 60, 9, TYPES[type_index(e->types[1])].colour);
        if (at) panel(x + 238, y + 18, 36, 36, 18, C_GOLD), textf(x + 249, y + 23, 27, C_INK, "%d", at);
        if (i >= g_cur - 4 && i <= g_cur + 4) txt("%s%s%s\n", i == g_cur ? "> " : "   ", e->name, at ? " *" : "");
    }
    textf(40, 1010 - 30, 24, C_DIM, "Page %d of %d", g_cur / page + 1, (g_picks + page - 1) / page);
    card_draw(g_pick[g_cur]);
    float x = 300, y = 1010;
    x += hint(x, y, 'A', in_team(g_pick[g_cur]->form) ? "Take out" : "Choose"), x += hint(x, y, 'Y', "Random"), x += hint(x, y, 'X', g_sort ? "Sort by name" : "Sort by strength");
    x += hint(x, y, 'L', ""), x += hint(x - 34, y, 'R', "Page") - 34, hint(x, y, 'B', "Done");
}

/* ---------------------------------------------------------------- choosing in battle */
enum { CH_MOVE, CH_TARGET, CH_SWITCH, CH_INFO, CH_QUIT };
static int g_ch, g_ch_slot, g_ch_row, g_ch_target, g_ch_must;
static char g_choice[2][40];
static int g_taken[2];                          /* who was chosen to come in already: its place in the team + 1 */

static int bench(int i) { Mon *m = &g_mon[0][i]; return m->known && m->place < 0 && (g_ask == ASK_REVIVE ? m->hp <= 0 : m->hp > 0) && g_taken[0] != i + 1 && g_taken[1] != i + 1; }
static int any_bench(void) { for (int i = 0; i < g_size; i++) if (bench(i)) return 1; return 0; }
static void choose_slot(int s);
static void choose_done(void) {
    char q[100];
    snprintf(q, sizeof q, "choose\t%s%s%s", g_choice[0], g_doubles ? ";" : "", g_doubles ? g_choice[1] : "");
    if (!engine_ask(q)) { WARN("the engine is busy"); return; }
    go(ST_WAIT);
}
static void choose_next(void) { if (g_ch_slot == 0 && g_doubles) choose_slot(1); else choose_done(); }
static void choose_slot(int s) {
    g_ch_slot = s, g_ch_row = 0;
    if (s == 0) g_taken[0] = g_taken[1] = 0;
    if (!g_act[s] || (g_ask != ASK_MOVE && !any_bench())) { PUT(g_choice[s], "pass"); choose_next(); return; }
    g_ch_must = g_ask != ASK_MOVE, g_ch = g_ch_must ? CH_SWITCH : CH_MOVE;
    if (g_ch_must) while (g_ch_row < g_size && !bench(g_ch_row)) g_ch_row++;
    if (g_ch == CH_MOVE) { shot_wide(); while (g_ch_row < g_moves[s] - 1 && g_move[s][g_ch_row].off) g_ch_row++; }
}
static void choose_start(void) {
    if (g_ask == ASK_END) { go(ST_RESULT); return; }
    go(ST_CHOOSE);
    choose_slot(0);
}
static Mon *mine_at(int place) { for (int i = 0; i < g_size; i++) if (g_mon[0][i].place == place && g_mon[0][i].hp > 0) return &g_mon[0][i]; return NULL; }
static int foe_at(int place) { for (int i = 0; i < TEAM_MAX; i++) if (g_mon[1][i].known && g_mon[1][i].place == place && g_mon[1][i].hp > 0) return 1; return 0; }
static void take_move(Move *m, int target) { snprintf(g_choice[g_ch_slot], sizeof g_choice[0], "move %d %d", m->n, target); choose_next(); }

static void moves_draw(int s) {
    float x = 1300, y0 = 646;
    for (int i = 0; i < g_moves[s]; i++) {
        Move *m = &g_move[s][i];
        float y = y0 + (float)i * 100;
        uint32_t tc = TYPES[type_index(m->type)].colour;
        if (i == g_ch_row) panel(x - 5, y - 5, 570, 98, 22, C_GOLD);
        panel(x, y, 560, 88, 18, m->off ? 0x3A4060E8 : C_PANEL), panel(x, y, 16, 88, 8, tc);
        text(x + 34, y + 10, 32, m->off ? C_DIM : C_TEXT, m->name);
        type_chip(x + 34, y + 52, 112, 26, m->type);
        if (m->maxpp) textf(x + 440, y + 14, 26, m->pp * 4 <= m->maxpp ? C_YELLOW : C_DIM, "%d/%d", m->pp, m->maxpp);
        int e = g_doubles ? (m->eff[0] == 255 ? m->eff[1] : m->eff[1] == 255 ? m->eff[0] : m->eff[0] > m->eff[1] ? m->eff[0] : m->eff[1]) : m->eff[0];
        if (m->off) text(x + 164, y + 52, 24, C_DIM, "Cannot be used"); else text(x + 164, y + 52, 24, eff_colour(e), m->cat == 'S' && e == 255 ? "Status" : eff_word(e));
        txt("%s%s (%s) %d/%d %s\n", i == g_ch_row ? "> " : "   ", m->name, m->type, m->pp, m->maxpp, eff_word(e));
    }
}
static void bench_draw(const char *title) {
    float x = 620, y0 = 250;
    panel(x - 30, y0 - 80, 740, (float)g_size * 124 + 120, 28, C_PANEL);
    text(x, y0 - 60, 34, C_TEXT, title);
    txt("\n%s\n", title);
    for (int i = 0; i < g_size; i++) {
        Mon *m = &g_mon[0][i];
        float y = y0 + (float)i * 124;
        int can = bench(i);
        if (i == g_ch_row) panel(x - 5, y - 5, 690, 120, 22, C_GOLD);
        panel(x, y, 680, 110, 18, can ? C_PANEL2 : 0x2A2E48F0);
        text(x + 24, y + 12, 32, can ? C_TEXT : C_DIM, m->name);
        type_chip(x + 24, y + 62, 112, 28, m->types[0]);
        if (m->types[1][0]) type_chip(x + 144, y + 62, 112, 28, m->types[1]);
        hp_bar(x + 400, y + 26, 250, 16, m->max ? (float)m->hp / (float)m->max : 0);
        char b[40];
        snprintf(b, sizeof b, "%d / %d", m->hp, m->max);
        text_end(x + 650, y + 54, 24, C_DIM, b);
        const char *why = m->hp <= 0 ? "Fainted" : m->place >= 0 ? "In battle" : g_taken[0] == i + 1 || g_taken[1] == i + 1 ? "Coming in" : m->status[0] ? status_word(m->status) : "";
        text(x + 400, y + 54, 24, m->hp <= 0 ? C_RED : C_GOLD, why);
        txt("%s%-12s %3d/%3d %s\n", i == g_ch_row ? "> " : "   ", m->name, m->hp, m->max, why);
    }
}
static void info_draw(void) {                   /* everybody on the field: types, stat changes, what is known */
    static const char *const ST[5] = {"Atk", "Def", "SpA", "SpD", "Spe"};
    rect(0, 0, 1920, 1080, 0x0A0E24A0);
    for (int side = 0; side < 2; side++) for (int i = 0, k = 0; i < TEAM_MAX; i++) {
        Mon *m = &g_mon[side][i];
        if (!m->known || m->place < 0 || m->hp <= 0) continue;
        float x = side ? 980 : 120, y = 140 + (float)k++ * 410;
        panel(x, y, 820, 390, 24, C_PANEL);
        text(x + 30, y + 24, 40, C_TEXT, m->name), type_chip(x + 30, y + 84, 130, 34, m->types[0]);
        if (m->types[1][0]) type_chip(x + 172, y + 84, 130, 34, m->types[1]);
        for (int j = 0; j < 5; j++) {
            float sx = x + 30 + (float)j * 156;
            text(sx, y + 142, 26, C_DIM, ST[j]), textf(sx + 60, y + 142, 28, m->boost[j] > 0 ? C_GREEN : m->boost[j] < 0 ? C_RED : C_TEXT, "%+d", m->boost[j]);
        }
        txt("\n%s  Atk %+d Def %+d SpA %+d SpD %+d Spe %+d\n", m->name, m->boost[0], m->boost[1], m->boost[2], m->boost[3], m->boost[4]);
        if (side) { text(x + 30, y + 200, 26, C_DIM, "Its item and moves show when it uses them."); continue; }
        textf(x + 30, y + 196, 26, C_GOLD, "%s", m->ability), textf(x + 420, y + 196, 26, C_GOLD, "%s", m->item);
        int s = m->place & 1;
        for (int j = 0; j < g_moves[s]; j++) { float my = y + 240 + (float)j * 35; text(x + 30, my, 23, C_TEXT, g_move[s][j].name), text_wrap(x + 260, my, 540, 20, C_DIM, 1, g_move[s][j].text); }
    }
    hint(120, 1000, 'B', "Back");
}
static void choose_tick(void) {
    int s = g_ch_slot;
    char t[120];
    Mon *me = mine_at(s);
    if (g_ch == CH_INFO) { battle_draw(0), info_draw(); if (pressed(MT_PAD_B | MT_PAD_A | MT_PAD_Y)) g_ch = CH_MOVE; return; }
    if (g_ch == CH_QUIT) {
        battle_draw(0), say_draw("Give up this battle?");
        float x = 700;
        x += hint(x, 890, 'A', "Give up"), hint(x, 890, 'B', "Go on");
        if (pressed(MT_PAD_B)) g_ch = CH_MOVE;
        if (pressed(MT_PAD_A)) g_winner = 1, go(ST_RESULT);
        return;
    }
    if (g_ch == CH_MOVE) {
        int n = g_moves[s];
        if (pressed(B_UP)) g_ch_row = (g_ch_row + n - 1) % n;
        if (pressed(B_DOWN)) g_ch_row = (g_ch_row + 1) % n;
        Move *m = &g_move[s][g_ch_row];
        if (pressed(MT_PAD_A) && !m->off) {
            if (m->target == 0) { take_move(m, 0); return; }
            if (m->target == 2) { take_move(m, -(2 - s)); return; }
            if (m->target == 3) { take_move(m, -(s + 1)); return; }
            if (!foe_at(1)) { take_move(m, 1); return; }
            if (!foe_at(0)) { take_move(m, 2); return; }
            g_ch = CH_TARGET, g_ch_target = 0;
            return;
        }
        if (pressed(MT_PAD_X) && !g_trapped[s] && any_bench()) { g_ch = CH_SWITCH, g_ch_row = 0; while (g_ch_row < g_size - 1 && !bench(g_ch_row)) g_ch_row++; return; }
        if (pressed(MT_PAD_Y)) { g_ch = CH_INFO; return; }
        if (pressed(MT_PAD_PLUS)) { g_ch = CH_QUIT; return; }
        if (pressed(MT_PAD_B) && s == 1 && g_act[0]) { choose_slot(0); return; }
        battle_draw(g_doubles ? 1 + s : 0);
        snprintf(t, sizeof t, "What will %s do?", me ? me->name : "it");
        panel(570, 936, 700, 108, 24, C_PANEL);
        text(600, 950, 26, C_TEXT, g_refused[0] ? g_refused : t), text_wrap(600, 984, 650, 21, C_DIM, 2, m->text);
        txt("%s\n%s\n", t, m->text);
        moves_draw(s);
        float x = 570;
        x += hint(x, 884, 'A', "Use");
        if (!g_trapped[s] && any_bench()) x += hint(x, 884, 'X', "Switch");
        x += hint(x, 884, 'Y', "Info"), hint(x, 884, '+', "Give up");
        return;
    }
    if (g_ch == CH_TARGET) {
        Move *m = &g_move[s][g_ch_row];
        if (pressed(B_UP | B_DOWN | B_LEFT | B_RIGHT)) g_ch_target ^= 1;
        if (pressed(MT_PAD_B)) { g_ch = CH_MOVE; return; }
        if (pressed(MT_PAD_A)) { take_move(m, g_ch_target + 1); return; }
        battle_draw(3 + g_ch_target);
        snprintf(t, sizeof t, "%s: on %s?", m->name, g_plate[2 + g_ch_target].name);
        panel(570, 936, 700, 108, 24, C_PANEL);
        text(600, 950, 26, C_TEXT, t), text(600, 990, 24, eff_colour(m->eff[g_ch_target]), eff_word(m->eff[g_ch_target]));
        txt("\n%s %s\n", t, eff_word(m->eff[g_ch_target]));
        float x = 570;
        x += hint(x, 884, 'A', "Use it"), hint(x, 884, 'B', "Back");
        return;
    }
    /* CH_SWITCH */
    if (pressed(B_UP)) g_ch_row = (g_ch_row + g_size - 1) % g_size;
    if (pressed(B_DOWN)) g_ch_row = (g_ch_row + 1) % g_size;
    if (pressed(MT_PAD_B) && !g_ch_must) { g_ch = CH_MOVE, g_ch_row = 0; return; }
    if (pressed(MT_PAD_A) && bench(g_ch_row)) {
        snprintf(g_choice[s], sizeof g_choice[0], "switch %d", g_ch_row), g_taken[s] = g_ch_row + 1;
        choose_next();
        return;
    }
    battle_draw(0), bench_draw(g_ask == ASK_REVIVE ? "Who comes back?" : g_ch_must ? "Who is next?" : "Who comes in?");
    float x = 620;
    x += hint(x, 900, 'A', "Choose");
    if (!g_ch_must) hint(x, 900, 'B', "Back");
}

/* ---------------------------------------------------------------- the end of a battle */
static int g_paid, g_pay_bonus, g_pay_daily, g_pay_done, g_res_row;
static void result_tick(void) {
    if (!g_pay_done) {
        g_pay_done = 1, g_paid = 0, g_res_row = 0;
        if (g_winner == 0) {
            int c = reward(&g_pay_bonus, &g_pay_daily);
            if (coins_add((uint32_t)c)) g_paid = c;
            g_rec.won++, g_rec.streak++, g_rec.day = today();
            if (g_rec.streak > g_rec.best) g_rec.best = g_rec.streak;
            for (int s = 0; s < 2; s++) if (g_plate[s].on) ACT(s, 998, 996, 1002, 882);
            uint64_t P = player();
            if (P) CALL(vfn(P, V_ACTION), 0, P, 882, 0, 0, 1, 0, 0, 0);
            g_glide = 2.0f, shot_set(-3.0f, 3.2f, 6.5f, -9.5f, 1.4f, 0, 2.0f);
        } else if (g_winner == 1) g_rec.lost++, g_rec.streak = 0, shot_wide();
        rec_save();
        LOG("battle over: %s, %s %s, %d Life Coins, streak %d", g_winner == 0 ? "won" : g_winner == 1 ? "lost" : "a draw", LEVELS[g_rec.level], g_rec.mode ? "doubles" : "singles", g_paid, g_rec.streak);
    }
    static const char *const ROW[3] = {"Battle again", "Change team", "Leave"};
    if (pressed(B_UP)) g_res_row = (g_res_row + 2) % 3;
    if (pressed(B_DOWN)) g_res_row = (g_res_row + 1) % 3;
    panel(1240, 200, 600, 640, 28, C_PANEL);
    rect(1280, 310, 520, 4, g_winner == 0 ? C_GOLD : C_LINE);
    const char *what = g_winner == 0 ? "You won!" : g_winner == 1 ? "You lost" : "A draw";
    text(1280, 230, 64, g_winner == 0 ? C_GOLD : C_TEXT, what);
    txt("%s\n", what);
    if (g_winner == 0) {
        textf(1280, 340, 44, C_GOLD, "+%d Life Coins", g_paid);
        if (g_pay_bonus) textf(1280, 396, 26, C_GREEN, "Win streak: +%d", g_pay_bonus);
        if (g_pay_daily) text(1280, g_pay_bonus ? 430 : 396, 26, C_GREEN, "First win today: doubled");
        txt("+%d Life Coins\n", g_paid);
    } else text(1280, 340, 28, C_DIM, g_winner == 1 ? "Your streak starts again." : "Your streak goes on.");
    textf(1280, 474, 28, C_DIM, "Streak %d   Best %d", g_rec.streak, g_rec.best);
    for (int i = 0; i < 3; i++) {
        float y = 530 + (float)i * 94;
        panel(1280, y, 520, 80, 18, i == g_res_row ? C_SEL : C_PANEL2), text(1320, y + 22, 34, C_TEXT, ROW[i]);
        txt("%s%s\n", i == g_res_row ? "> " : "   ", ROW[i]);
    }
    hint(1280, 860, 'A', "Choose");
    if (!pressed(MT_PAD_A) || in_st() < 700) return;
    if (g_res_row == 0) go(ST_INTRO); else if (g_res_row == 1) { picks_load(); go(ST_TEAM); } else go(ST_HOME);
    if (g_res_row != 2) field_clear();
}
