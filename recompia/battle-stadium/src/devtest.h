/* Only in test builds (build.py --test): a script on the PC writes cmd.txt into the mod's data folder, first line a number that is new
 * each time, then one command a line. The answers go to the log. In the emulator build the script writes into g_dev_mail instead. */
#pragma once
#include "stage.h"

static char g_cmd_last[32];
static int g_dev_draw, g_dev_music;
static int g_dev_auto, g_dev_again, g_dev_press;       /* plays by itself; how many more battles; buttons pressed for the next tick */
static void dev_auto(void) {
    static uint64_t next;
    static unsigned r = 12345;
    g_press |= (uint32_t)g_dev_press, g_dev_press = 0;
    if (!g_dev_auto || ms_now() < next) return;
    next = ms_now() + 450;
    r = r * 1103515245u + 12345u;
    unsigned x = r >> 12;
    if (g_st == ST_CHOOSE) {
        if (g_ch == CH_MOVE) {
            if (x % 11 == 0 && !g_trapped[g_ch_slot] && any_bench()) g_press |= MT_PAD_X;
            else if (x % 5) {           /* the strongest one, mostly */
                int best = -1;
                for (int k = 0; k < g_moves[g_ch_slot]; k++) {
                    Move *m = &g_move[g_ch_slot][k];
                    int e = m->eff[0] == 255 ? m->eff[1] : m->eff[1] == 255 || m->eff[0] > m->eff[1] ? m->eff[0] : m->eff[1], v = m->off ? -1 : e == 255 ? 20 : m->power * e;
                    if (v > best) best = v, g_ch_row = k;
                }
                g_press |= MT_PAD_A;
            } else { int k = 0; do g_ch_row = (int)((x + (unsigned)k) % (unsigned)g_moves[g_ch_slot]); while (g_move[g_ch_slot][g_ch_row].off && ++k < 8); g_press |= MT_PAD_A; }
        } else if (g_ch == CH_SWITCH) { for (int k = 0; k < 8 && !bench(g_ch_row = (int)((x + (unsigned)k) % (unsigned)g_size)); k++) {} g_press |= MT_PAD_A; }
        else g_press |= MT_PAD_A;
    } else if (g_st == ST_RESULT && in_st() > 2500) g_res_row = g_dev_again > 0 ? 0 : 2, g_dev_again--, g_press |= MT_PAD_A;
    else if (g_st == ST_PLAY && g_dev_auto > 1) g_held |= MT_PAD_B;
}
/* which of the actions the battles use each Pokemon has: one after another at place 0 */
static int g_sweep;
static void sweep_tick(void) {
    static const uint16_t ACTS[] = {864, 865, 1016, 885, 1064, 1093, 877, 1048, 1004, 1009, 1018, 1017, 1082, 904, 1062, 998, 882, 1029, 1010, 964, 1026, 1065, 1013, 695, 1052, 1005, 696, 697, 1032, 1034, 996, 1002, 1049, 101};
    Actor *a = &g_actor[0];
    if (!g_sweep) return;
    if (a->ptr) {
        if (!a->shown && ms_now() - a->since < 6000) return;
        if (a->shown && !body_ptr(actor_body(a)) && ms_now() - a->shown_at < 2000) return;
        char s[300] = "";
        int n = 0;
        for (size_t i = 0; i < sizeof ACTS / sizeof ACTS[0]; i++) if (a->shown && actor_has(a, ACTS[i])) n += snprintf(s + n, sizeof s - (size_t)n, " %u", ACTS[i]);
        LOG("sweep %u shown %d after %d:%s", a->form, a->shown, (int)(ms_now() - a->shown_at), s);
        actor_remove(0);
        return;
    }
    while (g_sweep < FORMS_MAX && !g_row_of[g_sweep]) g_sweep++;
    if (g_sweep >= FORMS_MAX) { g_sweep = 0; LOG("sweep done"); rows_put_back(), atomic_store(&g_no_save, 0); return; }
    V3f p = {0};
    char_pos(player(), &p, NULL), p.z -= 250;
    actor_spawn(0, (uint16_t)g_sweep++, p, 0, 0);
}
static void dev_line(char *l) {
    char w[16] = "";
    float f[8] = {0};
    int n = sscanf(l, "%15s %f %f %f %f %f %f %f %f", w, f, f + 1, f + 2, f + 3, f + 4, f + 5, f + 6, f + 7) - 1;
    uint64_t P = player();
    int i = (int)f[0];
    if (n < 0) return;
    if (!strcmp(w, "where")) {
        V3f p = {0};
        float yaw = 0;
        int ok = char_pos(P, &p, &yaw);
        LOG("dev where: ok %d cell %.2f %.2f %.2f yaw %.2f online %d menu %d coins %u room %d MB stuck %d", ok, (p.x + 102400) / 100, p.y / 100, (p.z + 102400) / 100, yaw, online(),
            game_menu_open(), coins_get(), gfx_room_mb(), loader_stuck() != 0);
    } else if (!strcmp(w, "tp")) {
        LOG("dev tp: %d", player_put(P, cell_pos(f[0], f[1], f[2]), f[3]));
    } else if (!strcmp(w, "sweep")) {
        rows_load(), atomic_store(&g_no_save, 1), LOG("dev sweep: kept %d", rows_keep()), g_sweep = i > 0 ? i : 1;
    } else if (!strcmp(w, "keep")) {
        LOG("dev keep: %d", rows_keep());
    } else if (!strcmp(w, "back")) {
        LOG("dev put back: %d rows", rows_put_back());
    } else if (!strcmp(w, "friends")) {
        int k = 0;
        rows_load();
        for (int x = 1; x < FORMS_MAX; x++) if (befriended((uint16_t)x)) k++, LOG("dev friend: form %d Pokemon %u", x, g_row_of[x]);
        LOG("dev friends: %d", k);
    } else if (!strcmp(w, "spawn")) {   /* place form x y z yaw action */
        rows_load();
        LOG("dev spawn: %d", actor_spawn(i, (uint16_t)f[1], cell_pos(f[2], f[3], f[4]), f[5], (uint16_t)f[6]));
    } else if (!strcmp(w, "rm")) {
        actor_remove(i);
        LOG("dev removed %d", i);
    } else if (!strcmp(w, "act")) {
        int can = actor_there(&g_actor[i]) ? actor_has(&g_actor[i], (uint16_t)f[1]) : -1, ok = actor_act(i, (uint16_t)f[1]);
        LOG("dev act %d %u: can %d, started %d, playing %u", i, (unsigned)f[1], can, ok, actor_there(&g_actor[i]) ? actor_action(&g_actor[i]) : 0);
    } else if (!strcmp(w, "info")) {
        for (int k = 0; k < PLACES; k++) if (g_actor[k].ptr) {
            V3f p = {0};
            float yaw = 0;
            int ok = char_pos(g_actor[k].ptr, &p, &yaw);
            LOG("dev info %d: there %d shown %d pos %d %.2f %.2f %.2f yaw %.2f action %u", k, actor_there(&g_actor[k]), g_actor[k].shown, ok, (p.x + 102400) / 100, p.y / 100, (p.z + 102400) / 100, yaw,
                actor_action(&g_actor[k]));
        }
    } else if (!strcmp(w, "move")) {
        actor_move(i, cell_pos(f[1], f[2], f[3]), (int)f[4]);
    } else if (!strcmp(w, "face")) {
        actor_face(i, f[1]);
    } else if (!strcmp(w, "fx")) {
        LOG("dev fx %d: %d", i, effect((uint32_t)i, cell_pos(f[1], f[2], f[3]), f[4], n > 5 ? f[5] : 1.0f, n > 6 ? (int)f[6] : 2000));
    } else if (!strcmp(w, "block")) {   /* x y z id colour */
        LOG("dev block: %d, was %06x now %06x", cell_set((int)f[0], (int)f[1], (int)f[2], (uint16_t)((int)f[3] | (int)f[4] << 11)), 0, cell_get((int)f[0], (int)f[1], (int)f[2]));
    } else if (!strcmp(w, "box")) {     /* x y z to x y z, id colour */
        int k = 0;
        for (int y = (int)f[1]; y <= (int)f[4]; y++) for (int z = (int)f[2]; z <= (int)f[5]; z++) for (int x = (int)f[0]; x <= (int)f[3]; x++) k += cell_set(x, y, z, (uint16_t)((int)f[6] | (int)f[7] << 11));
        LOG("dev box: %d cells", k);
    } else if (!strcmp(w, "look")) {    /* how many cells of a box are not empty */
        int k = 0, lost = 0;
        for (int y = (int)f[1]; y <= (int)f[4]; y++) for (int z = (int)f[2]; z <= (int)f[5]; z++) for (int x = (int)f[0]; x <= (int)f[3]; x++) { uint32_t v = cell_get(x, y, z); if (v == 0xFFFFFFFF) lost++; else if (v) k++; }
        LOG("dev look: %d not empty, %d not loaded", k, lost);
    } else if (!strcmp(w, "arena")) {   /* 1 x z: build near; 0: remove */
        if (i) LOG("dev arena: find %d build %d at %d %d %d", arena_find((int)f[1], (int)f[2]), arena_build(), g_ax, g_ay, g_az);
        else LOG("dev arena: left %d", arena_remove());
    } else if (!strcmp(w, "atp")) {     /* player, from the middle of the pitch */
        LOG("dev atp: %d", player_put(P, arena_pos(f[0], f[1], f[2]), f[3]));
    } else if (!strcmp(w, "acam")) {
        shot_set(f[0], f[1], f[2], f[3], f[4], f[5], 50), shot_cut();
    } else if (!strcmp(w, "aspawn")) {  /* place form x z yaw action */
        rows_load();
        LOG("dev spawn: %d", actor_spawn(i, (uint16_t)f[1], arena_pos(f[2], 0, f[3]), f[4], (uint16_t)f[5]));
    } else if (!strcmp(w, "afx")) {     /* effect x y z yaw size */
        LOG("dev fx %d: %d", i, effect((uint32_t)i, arena_pos(f[1], f[2], f[3]), f[4], n > 5 ? f[5] : 1.0f, n > 6 ? (int)f[6] : 2000));
    } else if (!strcmp(w, "music")) {   /* a track, 0 the town's own again */
        g_dev_music = i, music_stop();
        if (i) music_play((uint16_t)i);
        LOG("dev music: %d, layer %u", g_music, r16(music_player() + 0x88 + MUSIC_LAYER * 0x20));
    } else if (!strcmp(w, "ears")) {    /* how far from the one who acts */
        g_ear_off = f[0];
    } else if (!strcmp(w, "snd")) {     /* a sound of the game */
        sound((uint16_t)i), LOG("dev sound %d", i);
    } else if (!strcmp(w, "level")) {   /* of the music, 0 to 100 */
        g_music_level = f[0] / 100;
    } else if (!strcmp(w, "fxclear")) {
        effects_tick(1);
    } else if (!strcmp(w, "draw")) {
        g_dev_draw = i;
    } else if (!strcmp(w, "cam")) {
        atomic_store(&g_cam_on, 0);
    } else if (!strcmp(w, "veto")) {
        atomic_store(&g_no_save, i);
        LOG("dev no saving: %d", i);
    } else if (!strcmp(w, "coins")) {
        uint32_t was = coins_get();
        LOG("dev coins: %u, ok %d, now %u", was, coins_add((uint32_t)i), coins_get());
    } else if (!strcmp(w, "hold")) {
        hide_ui(i);
        LOG("dev hold: %d", i);
    } else if (!strcmp(w, "auto")) {    /* 1 plays by itself, 2 fast too; how many battles after this one */
        g_dev_auto = i, g_dev_again = (int)f[1];
        LOG("dev auto: %d, %d more", i, g_dev_again);
    } else if (!strcmp(w, "press")) {   /* the bits of the buttons */
        g_dev_press = i;
    } else if (!strcmp(w, "begin")) {   /* mode level form form form (form): from the lobby straight to a battle */
        rows_load(), picks_load(), g_rec.mode = i & 1, g_rec.level = (int)f[1] & 3;
        for (int k = 0; k < TEAM_MAX; k++) g_rec.team[i & 1][k] = (int)f[2 + k];
        g_me = P, hold_game(1), g_tries = 0, g_asked = 0, go(ST_LEAVE), g_step = 0;
        LOG("dev begin: %d at level %d", g_rec.mode, g_rec.level);
    } else if (!strcmp(w, "state")) {
        LOG("dev state %d step %d up %d engine %d events %d/%d say '%s' ask %d arena %d winner %d", g_st, g_step, g_up, atomic_load(&g_eng), g_ev_at, g_ev_n, g_say, g_ask, g_arena, g_winner);
    } else if (!strcmp(w, "shot")) {
        char out[600] = "";
        if (H->screenshot) LOG("dev shot %d %s", H->screenshot(M, l + 5, out, sizeof out), out);
    } else LOG("dev: what is %s?", w);
}
static void dev_tick(void) {
    sweep_tick();
    if (g_dev_draw && H->draw_rect) {
        int a = H->draw_rect(M, 100, 100, 500, 60, 0x202840E0), b = H->draw_rect(M, 110, 135, 300, 14, 0x40D060FF), c = H->draw_text(M, 112, 104, 28, 0xFFFFFFFF, "Charizard  Pokémon 123/153 ♂ ★ ▶");
        if (H->draw_line) H->draw_line(M, 0, 0, 1920, 1080, 4, 0xFF5050FF), H->draw_line(M, 1920, 0, 0, 1080, 4, 0x50A0FFFF), H->draw_line(M, 960, 300, 960, 780, 12, 0xFFD040A0);
        static int said;
        if (!said) said = 1, LOG("dev draw: %d %d %d", a, b, c);
    }
    if (g_dev_draw == 2 && H->draw_text) {       /* as many as a mod may, all long: the host's limits */
        static const char L[] = "0123456789 abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789 abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ end";
        int ok = 0, last = 0;
        for (int i = 0; i < 2100; i++) ok += (last = H->draw_text(M, (float)(i % 4) * 480, (float)(i / 4) * 2, 12, 0xFFFFFF40, L)) == MT_OK;
        static int told;
        if (!told) told = 1, LOG("dev draw: %d taken, the last one %d", ok, last);
    }
    static uint64_t next;
    uint64_t now = ms_now();
    char text[4096];
    if (now < next) return;
    next = now + 150;
#ifdef STADIUM_SWITCH
    static volatile char g_dev_mail[4096];
    __asm__ volatile("" : : "r"(g_dev_mail) : "memory");
    for (size_t i = 0; i < sizeof text; i++) text[i] = g_dev_mail[i];
    text[sizeof text - 1] = 0;
#else
    char path[600];
    snprintf(path, sizeof path, "%s/cmd.txt", H->data_dir(M));
    FILE *f = fopen(path, "rb");
    if (!f) return;
    size_t n = fread(text, 1, sizeof text - 1, f);
    fclose(f);
    text[n] = 0;
#endif
    char *l = strtok(text, "\r\n");
    if (!l || !strcmp(l, g_cmd_last)) return;
    snprintf(g_cmd_last, sizeof g_cmd_last, "%s", l);
    while ((l = strtok(NULL, "\r\n"))) if (strcmp(l, "end")) dev_line(l);
}
