/* Plays the engine's events on the field: actions, effects, camera, HP, text. One event after another, each with the time it needs. */
#pragma once
#include "arena.h"
#include "actors.h"
#include "battle.h"
#include "camera.h"
#include "hud.h"
#include "sound.h"

/* ---------------------------------------------------------------- effects (numbers found by looking at all of the game's, 2026-12-19) */
typedef struct { uint16_t id; float up, size; uint16_t ms; } Fx;      /* up: cells over the ground */
typedef struct { Fx charge, fly, hit; } TypeFx;
#include "effects.h"
static int fx_at(Fx f, V3f p, float yaw) {
    if (!f.id) return 0;
    p.y += f.up * 100.0f;
    return effect(f.id, p, yaw, f.size ? f.size : 1.0f, f.ms ? f.ms : 1200);
}

/* ---------------------------------------------------------------- the places on the field */
typedef struct {
    int on;                  /* a Pokemon is there */
    char name[28], status[4];
    float hp, shown;         /* the bar follows hp */
    int max, team, form;
    uint64_t hurt_at;        /* the name plate shakes */
    int sleeping;
} Plate;
static Plate g_plate[4];
static V3f place_pos(int s) {
    float x = s < 2 ? -FIELD_X : FIELD_X, z = g_doubles ? (s & 1 ? 3.0f : -3.0f) : 0.0f;
    return arena_pos(x, 0, z);
}
static float place_yaw(int s) { return s < 2 ? 1.5708f : -1.5708f; }
static float yaw_to(V3f a, V3f b) { return atan2f(b.x - a.x, b.z - a.z); }

/* ---------------------------------------------------------------- what is going on now */
static char g_say[200], g_team_name[2][24];
static uint64_t g_say_at, g_next_at, g_out_at[4];
static int g_out_wait, g_fast;                          /* a Pokemon coming out is still loading: its place + 1 */
static char g_type[10];                                 /* the type of the move being played */
static struct { int on, who; V3f from, to; uint64_t at; int go, stay, back; } g_lunge;
static struct { int on, n, ms; Fx fx; V3f from, to; uint64_t at; } g_shot;     /* n: the effect that flies */
static uint64_t g_remove_at[4];

static int ms(int t) { return g_fast ? t * 45 / 100 : t; }
static uint64_t g_cry_at[4];                            /* it has come out: its cry, when the ball's light is gone */
static void fans_cheer(void);
static const TypeFx *type_fx(const char *type) { return &TYPE_FX[type_index(type)]; }

/* the first of these actions the Pokemon has */
static int act_first(int s, const uint16_t *list) {
    Actor *a = &g_actor[s];
    if (!actor_there(a)) return 0;
    if (s < 4) ears_to(a->home);
    for (; *list; list++) {
        if (!actor_has(a, *list)) continue;
#ifdef STADIUM_TEST
        int now = (int)(FN(FN_MAY_PLAY, actor_body(a), action_motion(*list), 0).x0 & 1);
#endif
        int ok = actor_act(s, *list);
#ifdef STADIUM_TEST
        LOG("act %d form %u: %u, at once %d, started %d", s, a->form, *list, now, ok);
#endif
        if (ok) return *list;
    }
#ifdef STADIUM_TEST
    LOG("act %d form %u: none", s, a->form);
#endif
    return 0;
}
#define ACT(s, ...) act_first(s, (const uint16_t[]){__VA_ARGS__, 0})

static void lunge_start(int who, V3f to, int go, int stay, int back) {
    V3f from = place_pos(who);
    float dx = to.x - from.x, dz = to.z - from.z, d = sqrtf(dx * dx + dz * dz), k = d > 1 ? (d - 260.0f) / d : 0;
    g_lunge.on = k > 0, g_lunge.who = who, g_lunge.from = from, g_lunge.at = ms_now(), g_lunge.go = go, g_lunge.stay = stay, g_lunge.back = back;
    g_lunge.to = (V3f){from.x + dx * k, from.y, from.z + dz * k};
}
static void lunge_tick(uint64_t now) {
    if (!g_lunge.on) return;
    float t = (float)(now - g_lunge.at), k;
    if (t < (float)g_lunge.go) k = t / (float)g_lunge.go, k = k * k;
    else if (t < (float)(g_lunge.go + g_lunge.stay)) k = 1;
    else k = 1 - (t - (float)(g_lunge.go + g_lunge.stay)) / (float)g_lunge.back;
    if (k <= 0 && t > (float)g_lunge.go) k = 0, g_lunge.on = 0;
    V3f p = {g_lunge.from.x + (g_lunge.to.x - g_lunge.from.x) * k, g_lunge.from.y, g_lunge.from.z + (g_lunge.to.z - g_lunge.from.z) * k};
    actor_move(g_lunge.who, p, 1);
}
static void shot_start(Fx fx, V3f from, V3f to, int wait, int fly) {
    g_shot.on = fx.id != 0, g_shot.n = 0, g_shot.fx = fx, g_shot.from = from, g_shot.to = to, g_shot.at = ms_now() + (uint64_t)wait, g_shot.ms = fly;
}
static void shot_tick(uint64_t now) {                   /* an attack that flies from one side to the other */
    if (!g_shot.on || now < g_shot.at) return;
    float k = (float)(now - g_shot.at) / (float)g_shot.ms, size = g_shot.fx.size ? g_shot.fx.size : 1.0f, yaw = yaw_to(g_shot.from, g_shot.to);
    if (k >= 1) { if (g_shot.n) effect_stop(g_shot.n - 1, 0); g_shot.on = 0; return; }
    k = 0.10f + 0.84f * k;
    V3f p = {g_shot.from.x + (g_shot.to.x - g_shot.from.x) * k, g_shot.from.y, g_shot.from.z + (g_shot.to.z - g_shot.from.z) * k};
    if (!g_shot.n) { Fx f = g_shot.fx; f.ms = (uint16_t)(g_shot.ms + 200); if (!(g_shot.n = fx_at(f, p, yaw))) g_shot.on = 0; return; }
    p.y += g_shot.fx.up * 100.0f;
    effect_move(g_shot.n, p, yaw, size);
}
static V3f foes_middle(int mask, int user) {            /* the middle of the places an attack goes to */
    V3f m = {0};
    int n = 0;
    for (int i = 0; i < 4; i++) if (mask >> i & 1) { V3f p = place_pos(i); m.x += p.x, m.y += p.y, m.z += p.z, n++; }
    if (!n) return place_pos(user < 2 ? 2 : 0);
    return (V3f){m.x / (float)n, m.y / (float)n, m.z / (float)n};
}
static void plate_set(int s, const char *name, int hp, int max, const char *status, int team, int form) {
    Plate *p = &g_plate[s];
    memset(p, 0, sizeof *p);
    p->on = 1, PUT(p->name, name), PUT(p->status, status), p->hp = p->shown = (float)hp, p->max = max > 0 ? max : 1, p->team = team, p->form = form;
    if (team >= 0 && team < TEAM_MAX) { Mon *m = &g_mon[s >> 1][team]; PUT(m->name, name), m->known = 1, m->form = form, m->hp = hp, m->max = p->max; }
}
static void say(const char *t) { snprintf(g_say, sizeof g_say, "%s", t); g_say_at = ms_now(); }
static int say_time(const char *t) { return ms(650 + 17 * letters(t)); }

static uint64_t g_boost_heard;
/* one event; how long until the next (ms), -1: not yet, ask again */
static int event_play(char *line, const char *next) {
    char copy[400], *f[FIELDS];
    uint64_t now = ms_now();
    snprintf(copy, sizeof copy, "%s", line);
    split(copy, f);
    int s = atoi(f[1]) & 3;
    const char *k = f[0];
    V3f at = place_pos(s);
    if (!strcmp(k, "say")) {
        if (g_say[0] && now - g_say_at < (uint64_t)say_time(g_say)) return -1;
        say(f[1]);
        return next && !strncmp(next, "say", 3) ? 0 : ms(120);
    }
    if (!strcmp(k, "out") || !strcmp(k, "swap")) {
        int form = atoi(f[3]), came = !strcmp(k, "out");
        if (g_out_wait != s + 1) {                      /* first time: let it appear */
            shot_place(s, 1), ears_to(at);
            g_remove_at[s] = 0;
            actor_spawn(s, (uint16_t)form, at, place_yaw(s), came ? 864 : 0);
            g_out_wait = s + 1, g_out_at[s] = now;
            return -1;
        }
        if (g_actor[s].ptr && !g_actor[s].shown && now - g_out_at[s] < 8000) return -1;
        g_out_wait = 0;
        plate_set(s, f[4], atoi(f[5]), atoi(f[6]), f[7], atoi(f[2]), form);
        if (came) fx_at(FX_BALL, at, 0);
        if (came) g_cry_at[s] = now + (uint64_t)ms(1150);
        return ms(came ? 2000 : 700);
    }
    if (!strcmp(k, "look")) {                           /* Transform */
        int form = atoi(f[2]);
        if (form && actor_spawn(s, (uint16_t)form, at, place_yaw(s), 0)) fx_at(FX_GONE, at, 0);
        return ms(700);
    }
    if (!strcmp(k, "back")) {
        ACT(s, 865);
        g_remove_at[s] = now + (uint64_t)ms(850), g_plate[s].on = 0;
        return ms(950);
    }
    if (!strcmp(k, "move")) {
        int mask = atoi(f[2]);
        char kind = f[3][0];
        V3f to = foes_middle(mask, s);
        const TypeFx *t = type_fx(f[4]);
        PUT(g_type, f[4]);
        shot_attack(s, mask);
        if (mask & ~(1 << s)) actor_face(s, yaw_to(at, to));
        switch (kind) {
        case 'p': ACT(s, 1016, 885, 1064, 1093), lunge_start(s, to, ms(330), ms(260), ms(380)); return ms(470);
        case 'q': ACT(s, 1064, 885, 1016, 877), lunge_start(s, to, ms(190), ms(160), ms(300)); return ms(280);
        case 'e':                                       /* from where it stands, at the other's feet */
            ACT(s, 1016, 885, 1064), fx_at(t->charge, at, place_yaw(s));
            if (!strcmp(f[4], "Ground")) shot_shake(1.0f);
            return ms(850);
        case 'f':                                       /* thrown */
            ACT(s, 1017, 1016, 885), shot_start(t->fly, at, to, ms(380), ms(400));
            return ms(780);
        case 'm': case 's': case 'v':
            if (kind == 'v') ACT(s, 1048, 1004, 1009); else if (kind == 'm') ACT(s, 1018, 1017, 1082, 1048); else ACT(s, 1017, 1082, 1018, 904);
            fx_at(t->charge, at, place_yaw(s));
            shot_start(t->fly, at, to, ms(420), ms(480));
            return ms(900);
        case 'b': ACT(s, 904, 1004, 1062, 885), fx_at(FX_POWER, at, 0); return ms(850);
        case 'h': ACT(s, 101, 998, 882), fx_at(FX_HEAL, at, 0); return ms(700);
        case 'g': ACT(s, 1029, 1010), fx_at(FX_GUARD, at, 0); return ms(600);
        default: ACT(s, 1017, 1004, 882), fx_at(t->charge, at, place_yaw(s)); return ms(750);
        }
    }
    if (!strcmp(k, "hit")) {
        Plate *p = &g_plate[s];
        float was = p->hp, hp = (float)atoi(f[2]);
        int eff = atoi(f[4]), crit = atoi(f[5]), same = next && !strncmp(next, "hit", 3) && (atoi(next + 4) & 3) != s;
        float part = (was - hp) / (float)p->max;
        p->hp = hp, p->hurt_at = now;
        if (part > 0.35f || crit || eff == 2) ACT(s, 964, 1026); else if (eff == 0) ACT(s, 1029, 1026); else ACT(s, 1026, 964);
        Fx h = type_fx(g_type)->hit;
        h.size *= part > 0.35f || eff == 2 ? 1.35f : 1.0f;
        fx_at(h, at, 0);
        static uint64_t heard;                          /* one sound for both that an attack hits at once */
        if (now - heard > 150) sound(eff == 0 ? SND_WEAK : TYPE_SOUND[type_index(g_type)]), heard = now;
        if (crit) sound(SND_CRIT);
        if (part > 0.35f || crit) shot_shake(part > 0.6f ? 1.0f : 0.6f), fans_cheer();
        return same ? 40 : next && !strncmp(next, "hit", 3) ? ms(330) : ms(700);
    }
    if (!strcmp(k, "hp")) {
        Plate *p = &g_plate[s];
        p->hp = (float)atoi(f[2]);
        if (atoi(f[4])) fx_at(FX_HEAL, at, 0), sound(SND_HEAL); else p->hurt_at = now, ACT(s, 1026, 1029);
        return ms(650);
    }
    if (!strcmp(k, "miss")) { ACT(s, 1065, 1013); return ms(600); }
    if (!strcmp(k, "immune")) { ACT(s, 1010, 1029); return ms(500); }
    if (!strcmp(k, "fail")) return ms(250);
    if (!strcmp(k, "protect")) { ACT(s, 1029, 1010), fx_at(FX_GUARD, at, 0), sound(SND_GUARD); return ms(600); }
    if (!strcmp(k, "cant")) {
        if (!strcmp(f[2], "slp")) ACT(s, 695, 1052); else if (!strcmp(f[2], "par")) ACT(s, 1005, 1026), fx_at(type_fx("Electric")->hit, at, 0), sound(SND_PARALYSIS); else if (!strcmp(f[2], "flinch")) ACT(s, 1026);
        else ACT(s, 1010, 1005);
        return ms(800);
    }
    if (!strcmp(k, "status")) {
        Plate *p = &g_plate[s];
        PUT(p->status, f[2]);
        p->sleeping = !strcmp(f[2], "slp");
        sound(!strcmp(f[2], "brn") ? SND_BURN : !strcmp(f[2], "par") ? SND_PARALYSIS : !strcmp(f[2], "psn") || !strcmp(f[2], "tox") ? SND_POISON : !strcmp(f[2], "frz") ? SND_FREEZE : 0);
        if (p->sleeping) ACT(s, 696, 695); else if (!strcmp(f[2], "brn")) ACT(s, 1026), fx_at(type_fx("Fire")->hit, at, 0); else if (!strcmp(f[2], "par")) ACT(s, 1026), fx_at(type_fx("Electric")->hit, at, 0);
        else if (!strcmp(f[2], "psn") || !strcmp(f[2], "tox")) ACT(s, 1026), fx_at(type_fx("Poison")->hit, at, 0); else if (!strcmp(f[2], "frz")) fx_at(type_fx("Ice")->hit, at, 0); else if (!f[2][0]) ACT(s, 697, 882);
        return ms(750);
    }
    if (!strcmp(k, "boost")) {
        fx_at(atoi(f[3]) > 0 ? FX_UP : FX_DOWN, at, 0);
        if (!g_boost_heard || now - g_boost_heard > 200) sound(atoi(f[3]) > 0 ? SND_UP : SND_DOWN), g_boost_heard = now;
        return next && !strncmp(next, "boost", 5) ? ms(60) : ms(500);
    }
    if (!strcmp(k, "faint")) {
        fans_cheer();
        Plate *p = &g_plate[s];
        p->hp = 0;
        if (g_left[s >> 1] > 0) g_left[s >> 1]--;
        if (g_ev_at && p->team >= 0 && p->team < TEAM_MAX) g_mon[s >> 1][p->team].hp = 0;
        shot_place(s, 0);
        ACT(s, 1032, 1034, 865, 964);
        g_remove_at[s] = now + (uint64_t)ms(1900);
        return ms(1700);
    }
    if (!strcmp(k, "weather")) { shot_wide(); return ms(300); }
    if (!strcmp(k, "turn")) { g_turn = atoi(f[1]), shot_wide(); return 0; }
    if (!strcmp(k, "win")) { g_winner = atoi(f[1]); return ms(400); }
    return 0;
}

static void fans_tick(uint64_t now);
/* every tick while the field is there */
static void field_tick(float dt) {
    uint64_t now = ms_now();
    lunge_tick(now), shot_tick(now), fans_tick(now);
    for (int s = 0; s < 4; s++) {
        Plate *p = &g_plate[s];
        if (g_remove_at[s] && now >= g_remove_at[s]) {
            if (p->on && p->hp <= 0) fx_at(FX_GONE, place_pos(s), 0), p->on = 0;
            actor_remove(s), g_remove_at[s] = 0;
        }
        if (!p->on) continue;
        float step = (float)p->max * dt * (g_fast ? 2.2f : 1.1f);
        p->shown = p->shown > p->hp ? fmaxf(p->hp, p->shown - step) : fminf(p->hp, p->shown + step);
        Actor *a = &g_actor[s];
        if (!a->shown || g_remove_at[s]) continue;
        uint16_t act = actor_action(a);
        if (g_cry_at[s] && now >= g_cry_at[s]) g_cry_at[s] = 0, ACT(s, 904, 1048, 1004);
        if (p->sleeping && !act && now - a->act_at > 600) ACT(s, 695, 1052);
        if (!g_lunge.on || g_lunge.who != s) {          /* back in its place, facing the other side */
            V3f home = place_pos(s);
            if (fabsf(a->at.x - home.x) + fabsf(a->at.z - home.z) > 1) actor_move(s, home, 1);
            if (!act && !g_shot.on && fabsf(a->yaw - place_yaw(s)) > 0.01f) actor_face(s, place_yaw(s));
        }
    }
}
/* 1 while there is something left to show */
static int events_tick(void) {
    uint64_t now = ms_now();
    while (g_ev_at < g_ev_n) {
        if (now < g_next_at) return 1;
        int t = event_play(g_ev[g_ev_at], g_ev_at + 1 < g_ev_n ? g_ev[g_ev_at + 1] : NULL);
        if (t < 0) return 1;
        g_ev_at++, g_next_at = now + (uint64_t)t;
        if (t > 0) return 1;
    }
    if (now < g_next_at || (g_say[0] && now - g_say_at < (uint64_t)say_time(g_say))) return 1;
    events_clear();
    g_left[0] = g_left_now[0], g_left[1] = g_left_now[1];
    return 0;
}
/* ---------------------------------------------------------------- three residents in the stands: they cheer now and then, and at every big hit */
static uint64_t g_fan_at[FANS];
static const uint16_t *const CHEERS[3] = {(const uint16_t[]){998, 882, 0}, (const uint16_t[]){996, 998, 0}, (const uint16_t[]){882, 996, 0}};
static void fans_clear(void) { for (int i = 4; i < PLACES; i++) actor_remove(i); }
static void fans_cheer(void) { for (int i = 0; i < FANS; i++) g_fan_at[i] = ms_now() + (uint64_t)i * 170; }
static void fans_place(const uint16_t *forms) {     /* 0: nobody */
    static const float AT[FANS][2] = {{-6, -13}, {6, -13}, {-13, -9}};
    for (int i = 0; i < FANS; i++) {
        if (!forms[i] || g_actor[4 + i].ptr) continue;
        int y = 5;
        while (y > 0 && !cell_get(g_ax + (int)AT[i][0], g_ay + y, g_az + (int)AT[i][1])) y--;
        V3f p = arena_pos(AT[i][0], (float)y, AT[i][1]);
        actor_spawn(4 + i, forms[i], p, yaw_to(p, arena_pos(0, 0, 0)), 0);
        g_fan_at[i] = ms_now() + 2500 + (uint64_t)i * 900;
    }
}
static void fans_tick(uint64_t now) {
    for (int i = 0; i < FANS; i++) {
        Actor *a = &g_actor[4 + i];
        if (!a->shown || now < g_fan_at[i]) continue;
        g_fan_at[i] = now + 5000 + now * 7919 % 6000;
        if (!actor_action(a)) act_first(4 + i, CHEERS[(now / 1000 + (uint64_t)i) % 3]);
    }
}
static void field_clear(void) {
    for (int i = 0; i < 4; i++) actor_remove(i);
    effects_tick(1);
    memset(g_plate, 0, sizeof g_plate), memset(g_remove_at, 0, sizeof g_remove_at), memset(g_cry_at, 0, sizeof g_cry_at);
    g_lunge.on = g_shot.on = g_out_wait = 0, g_say[0] = 0, g_next_at = 0;
}
