/* The battle as the mod knows it: what the engine said (engine/main.ts, engine/events.ts), taken apart. */
#pragma once
#include "game.h"

#define TEAM_MAX 4
typedef struct {
    char name[28], status[4], types[2][10], item[28], ability[28];
    int hp, max, place, form, known;    /* place 0, 1 in battle, -1 not */
    int boost[5];
} Mon;
typedef struct {
    char name[28], type[10], cat, text[170];
    int n, pp, maxpp, off, target, eff[2], power, acc;
} Move;
enum { ASK_NONE, ASK_MOVE, ASK_SWITCH, ASK_REVIVE, ASK_END };

static Mon g_mon[2][TEAM_MAX];          /* 0 the player's, 1 the opponent's; by place in the team */
static Move g_move[2][4];
static int g_moves[2], g_act[2], g_trapped[2], g_left[2], g_left_now[2], g_turn, g_ask, g_winner, g_size, g_doubles;
static char g_refused[160];

/* ---- the events still to be shown */
#define EVENTS 600
static char *g_ev[EVENTS];
static int g_ev_n, g_ev_at;

#define FIELDS 18
static int split(char *l, char **f) {   /* a line at its tabs; the fields missing are "" */
    static char none[1];
    int n = 0;
    for (int i = 0; i < FIELDS; i++) f[i] = none;
    for (f[n++] = l; *l && n < FIELDS; l++) if (*l == '\t') *l = 0, f[n++] = l + 1;
    return n;
}
#define PUT(dst, src) snprintf(dst, sizeof dst, "%s", src)
static void put_types(char t[2][10], char *s) {
    char *slash = strchr(s, '/');
    t[1][0] = 0;
    if (slash) *slash = 0, snprintf(t[1], 10, "%s", slash + 1);
    snprintf(t[0], 10, "%s", s);
}
static void events_clear(void) { for (int i = 0; i < g_ev_n; i++) free(g_ev[i]); g_ev_n = g_ev_at = 0; }
static void battle_clear(void) {
    events_clear();
    memset(g_mon, 0, sizeof g_mon), memset(g_move, 0, sizeof g_move);
    for (int s = 0; s < 2; s++) for (int i = 0; i < TEAM_MAX; i++) g_mon[s][i].place = -1;
    g_turn = 0, g_ask = ASK_NONE, g_winner = -1, g_refused[0] = 0, g_left[0] = g_left[1] = g_left_now[0] = g_left_now[1] = g_size;
}
/* An answer of the engine: events go in the queue, the rest is what the player can do. 0: the engine is in trouble */
static int battle_read(char *text) {
    int ok = 1, fresh = 1;
    for (char *l = text, *next; l && *l; l = next) {
        char *f[FIELDS], *copy;
        next = strchr(l, '\n');
        if (next) *next++ = 0;
        if (fresh) g_ask = ASK_NONE, g_moves[0] = g_moves[1] = g_act[0] = g_act[1] = 0, g_refused[0] = 0, fresh = 0;
        copy = strdup(l);
        split(l, f);
        if (!strcmp(f[0], "mon") || !strcmp(f[0], "foe")) {
            int s = f[0][0] == 'f', i = atoi(f[1]);
            if (i >= 0 && i < TEAM_MAX) {
                Mon *m = &g_mon[s][i];
                PUT(m->name, f[2]), PUT(m->status, f[5]), put_types(m->types, f[7]), PUT(m->item, f[8]), PUT(m->ability, f[9]);
                m->hp = atoi(f[3]), m->max = atoi(f[4]), m->place = atoi(f[6]), m->known = 1;
                sscanf(f[10], "%d,%d,%d,%d,%d", m->boost, m->boost + 1, m->boost + 2, m->boost + 3, m->boost + 4);
            }
        } else if (!strcmp(f[0], "foeteam")) {
            int i = atoi(f[1]);
            if (i >= 0 && i < TEAM_MAX) g_mon[1][i].form = atoi(f[2]), PUT(g_mon[1][i].name, f[3]);
        } else if (!strcmp(f[0], "left")) g_left_now[0] = atoi(f[1]), g_left_now[1] = atoi(f[2]);
        else if (!strcmp(f[0], "act")) { int i = atoi(f[1]) & 1; g_act[i] = 1, g_trapped[i] = atoi(f[2]); }
        else if (!strcmp(f[0], "mv")) {
            int i = atoi(f[1]) & 1;
            if (g_moves[i] < 4) {
                Move *m = &g_move[i][g_moves[i]++];
                m->n = atoi(f[2]), PUT(m->name, f[3]), PUT(m->type, f[4]), m->cat = f[5][0], m->pp = atoi(f[6]), m->maxpp = atoi(f[7]), m->off = atoi(f[8]), m->target = atoi(f[9]);
                m->eff[0] = atoi(f[10]), m->eff[1] = atoi(f[11]), m->power = atoi(f[12]), m->acc = atoi(f[13]), PUT(m->text, f[14]);
            }
        } else if (!strcmp(f[0], "ask")) g_ask = f[1][0] == 'm' ? ASK_MOVE : f[1][0] == 's' ? ASK_SWITCH : f[1][0] == 'r' ? ASK_REVIVE : ASK_END;
        else if (!strcmp(f[0], "refused")) PUT(g_refused, f[1]);
        else if (!strcmp(f[0], "error")) { WARN("engine: %s (%s)", f[1], f[2]); ok = 0; }
        else if (g_ev_n < EVENTS) g_ev[g_ev_n++] = copy, copy = NULL;
        free(copy);
    }
    return ok;
}

/* ---------------------------------------------------------------- every Pokemon the engine has builds for */
typedef struct { uint16_t form; char name[28], types[2][10]; int rating[2]; } Entry;
static Entry g_entry[FORMS_MAX];
static int g_entries;
static void entries_read(char *text) {
    for (char *l = text, *next; l && *l; l = next) {
        char *f[FIELDS];
        next = strchr(l, '\n');
        if (next) *next++ = 0;
        split(l, f);
        if (strcmp(f[0], "form") || g_entries >= FORMS_MAX) continue;
        Entry *e = &g_entry[g_entries++];
        e->form = (uint16_t)atoi(f[1]), PUT(e->name, f[2]), snprintf(e->types[0], 10, "%s", f[3]), snprintf(e->types[1], 10, "%s", f[4]), e->rating[0] = atoi(f[5]), e->rating[1] = atoi(f[6]);
    }
}
static Entry *entry_of(int form) { for (int i = 0; i < g_entries; i++) if (g_entry[i].form == form) return &g_entry[i]; return NULL; }

/* One Pokemon as it would battle, for the team screen */
typedef struct { int form, mode, stats[6], moves; char ability[28], item[28], ability_text[170], item_text[170]; Move move[4]; } Card;
static Card g_card;
static void card_read(char *text, int mode) {
    memset(&g_card, 0, sizeof g_card);
    for (char *l = text, *next; l && *l; l = next) {
        char *f[FIELDS];
        next = strchr(l, '\n');
        if (next) *next++ = 0;
        split(l, f);
        if (!strcmp(f[0], "card")) g_card.form = atoi(f[1]), g_card.mode = mode, PUT(g_card.ability, f[4]), PUT(g_card.item, f[5]), PUT(g_card.ability_text, f[6]), PUT(g_card.item_text, f[7]);
        else if (!strcmp(f[0], "stat")) for (int i = 0; i < 6; i++) g_card.stats[i] = atoi(f[2 + i]);
        else if (!strcmp(f[0], "cmv") && g_card.moves < 4) {
            Move *m = &g_card.move[g_card.moves++];
            PUT(m->name, f[2]), PUT(m->type, f[3]), m->cat = f[4][0], m->power = atoi(f[5]), m->acc = atoi(f[6]), PUT(m->text, f[7]);
        }
    }
}
