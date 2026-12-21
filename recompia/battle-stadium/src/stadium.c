/* Resident Battle Stadium: Pokemon battles with the player's residents, for Recompia (a Modtopia code mod).
 * The battles themselves are Pokemon Showdown's simulator (engine.h); the rest is here. Everything happens in the player's update,
 * on the game's thread: stage.h the steps and menus, director.h what a battle looks like, actors.h the copies that fight, arena.h the place. */
#include "game.h"
#include "stage.h"

MT_DECLARE_MOD()

static _Atomic int g_no_save;           /* the stadium or a copy is there: the game must not save */
static int g_up;                        /* the player is in the stadium */
static int g_step, g_tries;
static uint64_t g_step_at;
static uint64_t g_me;                   /* the player's character when the trip began */
static int g_home_left;
/* three residents who are not in this battle come to watch, where the graphics memory has room for them */
static void fans_come(void) {
    uint16_t who[FANS] = {0};
    int n = 0;
    if (gfx_room_mb() < 300) return;
    for (uint64_t r = H->time_ns() / 1000, tries = 0; n < FANS && tries < 60 && g_picks; tries++) {
        r = r * 6364136223846793005ull + 1442695040888963407ull;
        Entry *e = g_pick[(r >> 33) % (uint64_t)g_picks];
        int busy = e->form >= FORMS_MAX || !g_row_of[e->form];
        for (int i = 0; i < TEAM_MAX; i++) busy |= g_mon[0][i].form == e->form || g_rec.team[g_rec.mode][i] == e->form || g_mon[1][i].form == e->form;
        for (int i = 0; i < n; i++) busy |= who[i] == e->form;
        if (!busy) who[n++] = e->form;
    }
    fans_place(who);
}
static int g_asked;                     /* the battle that starts now was asked for */

#ifdef STADIUM_TEST
#include "devtest.h"
#endif

static void tell(const char *t) { if (H->notify) H->notify(M, t, 4.0); }
static void step(int n) { g_step = n, g_step_at = ms_now(); }
static uint64_t in_step(void) { return ms_now() - g_step_at; }

static int in_field(uint64_t P) {       /* the player can move: no menu, talk or crafting (see Play as Pokemon) */
    uint8_t busy[3] = {1, 1, 1};
    uint32_t mode = 1;
    return rd(P + 0xB83A, busy, 3) && rd(P + 0x57C8, &mode, 4) && mode != 1 && !busy[0] && !busy[1] && !busy[2] && !game_menu_open();
}
static int at_counter(uint64_t P) {
    V3f p;
    float yaw;
    if (!indoors() || !char_pos(P, &p, &yaw)) return 0;
    float x = (p.x + 102400) / 100, y = p.y / 100, z = (p.z + 102400) / 100;
    return x > 1962.5f && x < 1974.5f && z > 1965.5f && z < 1968.8f && fabsf(y - LOBBY_Y) < 1.0f && fabsf(yaw) > 2.2f && in_field(P);
}
static void ask_start(void) {
    char q[160];
    const int *t = g_rec.team[g_rec.mode];
    int n = snprintf(q, sizeof q, "start\t%s\t%d\t%u\t", g_rec.mode ? "doubles" : "singles", g_rec.level, (unsigned)(H->time_ns() / 1000 % 4000000000u));
    for (int i = 0; i < team_size(g_rec.mode); i++) n += snprintf(q + n, sizeof q - (size_t)n, "%s%d", i ? "," : "", t[i]);
    g_size = team_size(g_rec.mode), g_doubles = g_rec.mode;
    battle_clear();
    memset(g_plate, 0, sizeof g_plate);
    g_pay_done = 0, g_fast = 0;
    if (!engine_ask(q)) WARN("the engine is busy: %d", atomic_load(&g_eng));
}

/* ---------------------------------------------------------------- the trip there: out of the Center's own door, and up while the screen is black */
static void cancel_trip(const char *why) {
    WARN("trip given up: %s", why);
    tell("Battle Stadium: this did not work here. Please try again.");
    press_a(0), hide_ui(0), field_clear(), fans_clear();
    atomic_store(&g_cam_on, 0);
    go(ST_HOME), step(4);
}
/* Turns the player to a door and presses A: 1 when that is done. The camera may still be on its way, so it looks whether the turn worked */
static int door_open(uint64_t P, float yaw) {
    static uint64_t at;                 /* of this try, 0 none yet */
    static int turns, press;
    uint64_t now = ms_now();
    V3f p;
    float is;
    if (!at) at = now, turns = press = 0;
    uint64_t t = now - at;
    if (press) {
        press_a(t < 160);
        if (t < 200) return 0;
        at = 0;
        return 1;
    }
    if (t > 60 && t < 220) push_to(yaw); else press_a(0);
    if (t < 330 || !char_pos(P, &p, &is)) return 0;
    if (cosf(is - yaw) > 0.75f || ++turns > 8) press = 1;
    at = now;
    return 0;
}
static void leave_tick(uint64_t P) {
    if (g_step == 0) {
        if (!rows_load() || !rows_keep()) { cancel_trip("the game's tables"); return; }
        g_me = P;
        atomic_store(&g_no_save, 1);
        player_put(P, cell_pos(EXIT_X, LOBBY_Y, EXIT_Z - 0.6f), 0);
        step(1);
    } else if (g_step == 1) {           /* look at the door, press A */
        if (door_open(P, 0)) step(2);
    } else {
        if (!indoors()) {
            V3f p;
            float yaw;
            if (!char_pos(P, &p, &yaw) || p.x > cell_pos(1800, 0, 0).x) return;   /* not moved yet */
            g_out_pos = p, g_out_yaw = yaw;
            if (!arena_find((int)((p.x + 102400) / 100), (int)((p.z + 102400) / 100)) || !arena_build()) { cancel_trip("no room in the sky"); return; }
            player_put(P, arena_pos(-15, 0, 0), 1.5708f);
            hide_ui(1);
            g_up = 1, g_intro_on = 1, g_shot_at = ms_now(), atomic_store(&g_cam_on, 1);
            go(ST_INTRO);
            return;
        }
        if (in_step() > 3500) { if (++g_tries > 2) cancel_trip("the door"); else step(0); }
    }
}
static void intro_tick(void) {
    char *a;
    if (in_st() > 200 && in_st() < 380) push_to(1.5708f); else if (in_st() < 800) press_a(0);      /* the player looks at the field */
    if (!g_asked) {
        /* "Battle! (Gym Leader Battle)", "Battle! (Gym Leader) 1" and "2". The game has every disc track three times: as a small player sounds
         * (300 and up: thin, no bass), a better one (398 and up) and in full (496 and up): these are the full ones */
        static const uint16_t BATTLE[] = {534, 568, 576};       /* 535 is 534 again; 533, 569 and 577 are the same songs, quieter and with less bass */
        if (!g_music) music_play(BATTLE[H->time_ns() / 1000 % (sizeof BATTLE / sizeof BATTLE[0])]);
        if (atomic_load(&g_eng) == ENG_DONE) free(engine_answer());
        if (atomic_load(&g_eng) == ENG_IDLE) ask_start(), g_asked = 1;
    }
    int fly = g_intro_on && in_st() < 5400 && !(pressed(MT_PAD_A | MT_PAD_B) && in_st() > 1500);
    if (!fly) g_intro_on = 0, shot_wide();
    if (in_st() > 700) {                /* what kind of battle */
        float w = clampf((float)(in_st() - 700) / 350.0f, 0, 1), y = 800;
        char t[80];
        rect(0, y, 1920 * w, 120, C_PANEL), rect(0, y, 1920 * w, 4, C_GOLD), rect(0, y + 116, 1920 * w, 4, C_GOLD);
        snprintf(t, sizeof t, "%s battle   %s", g_rec.mode ? "Doubles" : "Singles", LEVELS[g_rec.level]);
        if (w >= 1) text_mid(960, y + 34, 52, C_TEXT, t);
        txt("%s\n", t);
    }
    if (fly || !g_asked || in_st() < 1200 || !(a = engine_answer())) return;
    int ok = battle_read(a);
    free(a);
    g_asked = 0;
    if (!ok) { tell("Battle Stadium: the battle could not start."); go(ST_HOME), step(0); return; }
    g_say[0] = 0, g_next_at = 0;
    fans_come();
    go(ST_PLAY);
}
static void wait_tick(void) {
    char *a = engine_answer();
    battle_draw(0);
    if (in_st() > 900) say_draw("The opponent is thinking...");
    if (!a) return;
    int ok = battle_read(a);
    free(a);
    if (!ok) { tell("Battle Stadium: the battle stopped."); g_winner = 2, go(ST_RESULT); return; }
    g_next_at = 0;
    if (g_refused[0]) choose_start(); else go(ST_PLAY);
}
static void play_tick(void) {
    g_fast = (g_held & MT_PAD_B) != 0;
    int more = events_tick();
    battle_draw(0), say_draw(g_say);
    if (!more) g_fast = 0, g_say[0] = 0, choose_start();
}

/* ---------------------------------------------------------------- and back */
static void home_tick(uint64_t P) {
    if (g_step == 0) {
        field_clear(), fans_clear(), music_stop();
        if (atomic_load(&g_eng) == ENG_DONE) free(engine_answer());
        if (atomic_load(&g_eng) == ENG_IDLE) engine_ask("quit");
        if (g_up) player_put(P, (V3f){g_out_pos.x + 60 * sinf(g_out_yaw), g_out_pos.y, g_out_pos.z + 60 * cosf(g_out_yaw)}, g_out_yaw);
        step(1);
    } else if (g_step == 1 || g_step == 4) {    /* the copies are gone for good a moment later: then everything else is put back (4: only that) */
        if (in_step() < 250) return;
        g_tries = 0;
        g_home_left = arena_remove();
        int rows = g_kept_ok ? rows_put_back() : 0;
        LOG("home: %d cells left, %d rows of the save put back", g_home_left, rows);
        if (g_home_left || rows < 0) { step(g_step); return; }
        atomic_store(&g_cam_on, 0), hide_ui(0), atomic_store(&g_no_save, 0);
        if (!g_up || g_step == 4) { g_up = 0, hold_game(0), go(ST_OFF); return; }
        g_up = 0;
        step(2);
    } else if (g_step == 2) {           /* through the door to the counter */
        if (in_step() > 350 && door_open(P, g_out_yaw + 3.1416f)) step(3);
    } else {
        V3f p;
        if (indoors()) {
            if (!char_pos(P, &p, NULL) || p.x < cell_pos(1800, 0, 0).x) return;
            player_put(P, cell_pos(COUNTER_X, LOBBY_Y, COUNTER_Z + 1.0f), 3.1416f);
            hold_game(0), go(ST_OFF);
        } else if (in_step() > 3000) { if (++g_tries > 2) hold_game(0), go(ST_OFF); else step(2); }   /* somebody stood in the way: outside the door is fine too */
    }
}

static void forget(void) {              /* the world went away (a new game, the title): nothing to put back, only our own state */
    LOG("the world is gone: state %d", g_st);
    g_st = ST_OFF, g_up = 0, g_arena = 0, g_kept_ok = 0, g_intro_on = 0, g_asked = 0, g_me = 0;
    memset(g_actor, 0, sizeof g_actor), memset(g_plate, 0, sizeof g_plate), memset(g_fx, 0, sizeof g_fx);
    for (int i = 0; i < PLACES; i++) atomic_store(&g_frozen[i], 0);
    atomic_store(&g_cam_on, 0), atomic_store(&g_no_save, 0), sound_tick(0, 0);
    press_a(0), hold_game(0), hide_ui(0);
}

#ifndef STADIUM_SWITCH
/* 0.1.2: once a session, where the battles are: nothing else shows that the mod runs until the player stands at the counter. The log
 * keeps the first time indoors and the first time at the counter. */
static void help_tick(uint64_t P) {
    static uint64_t at;                 /* 0: the player has not walked yet, 1: said */
    static int in, counter;
    static V3f was;
    static float walked;                /* the player "can move" behind a loading screen too: so a few steps first */
    V3f p;
    if (!in && indoors()) in = 1, LOG("inside a building");
    if (!counter && at_counter(P)) counter = 1, at = 1, LOG("at the counter: waiting for Y");
    if (at == 1 || !in_field(P)) return;
    if (!at) {
        if (!char_pos(P, &p, NULL)) return;
        float d = fabsf(p.x - was.x) + fabsf(p.z - was.z);
        was = p;
        if (g_held & (B_UP | B_DOWN | B_LEFT | B_RIGHT) && d < 100) walked += d;     /* a longer one is the game putting the player somewhere */
        if (walked > 300) at = ms_now() + 7000;                                       /* after Play as Pokemon's own message */
    }
    else if (ms_now() >= at) {
        at = 1;
        if (!online() && H->notify) H->notify(M, "Battle Stadium: press Y at the front counter inside a Pokémon Center", 7.0);
        LOG("the player walks: waiting for them at a Pokemon Center's counter");
    }
}
#endif

static void stage_tick(uint64_t P, float dt) {
    static int listed;
    char *a;
    if (atomic_load(&g_eng) == ENG_OFF) {
        static int started;
        if (!started) started = 1, rec_load(), engine_start();
        return;
    }
    if (atomic_load(&g_eng) == ENG_FAILED) { static int said; if (!said) said = 1, WARN("no battle engine: %s", g_eng_why); return; }
    if (!listed) {
        if (atomic_load(&g_eng) == ENG_IDLE) engine_ask("list");
        else if ((a = engine_answer())) entries_read(a), free(a), listed = 1, LOG("engine ready in %d ms, %d Pokemon", atomic_load(&g_eng_load_ms), g_entries);
        return;
    }
    if (listed == 1) {                  /* opponents: only who the game can create */
        if (!rows_load()) return;
        static char q[FORMS_MAX * 4 + 16];
        int n = snprintf(q, sizeof q, "forms\t");
        for (int i = 0; i < g_entries; i++) if (g_entry[i].form < FORMS_MAX && g_row_of[g_entry[i].form]) n += snprintf(q + n, sizeof q - (size_t)n, "%s%u", q[n - 1] == '\t' ? "" : ",", g_entry[i].form);
        if (engine_ask(q)) listed = 2;
        return;
    }
    if (listed == 2) {
        if ((a = engine_answer())) LOG("opponents: %s", a), free(a), listed = 3;
        return;
    }
    if (g_up && P != g_me) { forget(); return; }
    input_tick();
#ifdef STADIUM_TEST
    dev_auto();
#endif
    switch (g_st) {
    case ST_OFF:
#ifndef STADIUM_SWITCH
        help_tick(P);
#endif
        if (!at_counter(P)) { hold_game(0); break; }
        {   /* Y is the stadium's here, so that A still talks to whoever is at the counter */
            static const MtPad y = {.buttons = MT_PAD_Y};
            float w = 34 + text_w(button('Y'), 24) + text_w("Battle Stadium", 24);
            panel(960 - w / 2 - 20, 700, w + 40, 58, 26, C_PANEL), hint(960 - w / 2, 712, 'Y', "Battle Stadium");
            H->pad_block(M, 0, &y), g_block = 2;
            if (!pressed(MT_PAD_Y)) break;
            if (online()) { tell("Battle Stadium: not in Link Play."); break; }
            if (loader_stuck()) { tell("Battle Stadium: the game cannot load Pokémon now. Please restart it."); break; }
            if (!rows_load()) break;
            g_me = P, picks_load(), g_row = team_count() == team_size(g_rec.mode) ? 3 : 0, hold_game(1), go(ST_MENU);
        }
        break;
    case ST_MENU:
        menu_tick();
        if (g_st == ST_LEAVE && g_up) g_asked = 0, go(ST_INTRO);
        else if (g_st == ST_LEAVE) g_tries = 0, g_asked = 0, step(0);
        else if (g_st == ST_OFF && g_up) go(ST_HOME), step(0);
        break;
    case ST_TEAM: team_tick(); break;
    case ST_LEAVE: leave_tick(P); break;
    case ST_INTRO: intro_tick(); break;
    case ST_PLAY: play_tick(); break;
    case ST_CHOOSE: choose_tick(); break;
    case ST_WAIT: wait_tick(); break;
    case ST_RESULT:
        battle_draw(0), result_tick();
        if (g_st == ST_HOME) step(0);
        if (g_st == ST_INTRO) g_asked = 0;
        break;
    case ST_HOME: home_tick(P); break;
    }
    if (g_st != ST_OFF) hold_game(1);
    atomic_store(&g_cam_watch, g_st != ST_OFF);
    if (g_up && g_st != ST_HOME) field_tick(dt);
    camera_tick(dt), sound_tick(g_up && g_st != ST_HOME, dt);
    txt_show();
}

/* ---------------------------------------------------------------- hooks */
static int h_save_ready(MtHookCtx *c, void *u) {
    (void)u;
    if (!atomic_load(&g_no_save)) return MT_CONTINUE;
    H->reg_set(c, 0, 0);
    return MT_HANDLED;
}
static int h_player_tick(MtHookCtx *c, void *u) {   /* blr x8 near the top of a player's update: x0 = the character */
    (void)u;
    static uint64_t last;
    uint64_t P = player(), now = H->time_ns();
    if (!P || H->reg_get(c, 0) != P) return MT_CONTINUE;
    if (!world_up()) { if (g_st != ST_OFF || g_up) forget(); return MT_CONTINUE; }
    if (!tick_begin(c)) return MT_CONTINUE;
    float dt = last ? clampf((float)(now - last) / 1e9f, 0.0005f, 0.1f) : 0.016f;
    last = now;
    actors_tick(), effects_tick(0);
#ifdef STADIUM_TEST
    if (!g_dev_music)
#endif
    if (!g_up) music_stop();
#ifdef STADIUM_TEST
    dev_tick();
#endif
    stage_tick(P, dt);
    tick_end(c);
    return MT_CONTINUE;
}

MT_EXPORT int mod_init(const MtHost *host, MtMod *mod) {
    H = host, M = mod;
    MAIN = H->module_base("main");
    if (!H->game_version || strcmp(H->game_version, "3.0.0") || !MAIN) {
        mt_logf(H, M, MT_LOG_ERROR, "made for game 3.0.0, not %s", H->game_version ? H->game_version : "?");
        return MT_ERR;
    }
    if (cam_init(H, M) != MT_OK) { mt_logf(H, M, MT_LOG_ERROR, "no camera"); return MT_ERR; }
    static const struct { const char *point; MtHookFn fn; } hooks[] = {
        {"player_tick", h_player_tick}, {"ai_tick", h_ai}, {"save_ready", h_save_ready}, {"cam_before", h_cam_before}, {"ears", h_ears}, {"music_volume", h_music_volume},
    };
    for (size_t i = 0; i < sizeof hooks / sizeof hooks[0]; i++)
        if (H->hook(M, hooks[i].point, hooks[i].fn, NULL) != MT_OK) { mt_logf(H, M, MT_LOG_ERROR, "cannot hook %s", hooks[i].point); return MT_ERR; }
    if (H->hook(M, "cam_after", cam_after, (void *)H) != MT_OK) return MT_ERR;
#ifdef STADIUM_TEST
    LOG("data folder %s", H->data_dir(M));
#endif
    LOG("ready");
    return MT_OK;
}
