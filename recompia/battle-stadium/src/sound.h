/* Sound in the stadium. The game hears with the player's ears and turns the music down high above the ground, so up here everything was
 * faint: the ears go to whoever acts, and the music keeps its full volume. */
#pragma once
#include "camera.h"

static _Atomic int g_sound_on;          /* the player is in the stadium */
static V3f g_ear, g_ear_want;           /* the Pokemon listened to, and the next one */
static int g_ear_set;
static float g_music_level = 1.0f;
static float g_ear_off = 40.0f;         /* the ears are this far from it, on the camera's side: a cry halves in 2 cells and is gone in 5 */
static volatile float g_ear_at[3];
static void sound(uint16_t id) { if (id) FN(FN_SOUND, id); }
static void ears_to(V3f p) {
    g_ear_want = p;
    if (!g_ear_set) g_ear = p, g_ear_set = 1;
}
static void sound_tick(int on, float dt) {
    if (!on) { atomic_store(&g_sound_on, 0), g_ear_set = 0; return; }
    if (!g_ear_set) ears_to(arena_pos(0, 0, 0));
    float k = 1.0f - expf(-9.0f * dt);
    g_ear = (V3f){g_ear.x + (g_ear_want.x - g_ear.x) * k, g_ear.y + (g_ear_want.y - g_ear.y) * k, g_ear.z + (g_ear_want.z - g_ear.z) * k};
    float x = g_cam_eye.x - g_ear.x, z = g_cam_eye.z - g_ear.z, d = sqrtf(x * x + z * z), n = d > g_ear_off ? g_ear_off / d : 1;
    g_ear_at[0] = g_ear.x + x * n, g_ear_at[1] = g_ear.y + 100, g_ear_at[2] = g_ear.z + z * n;
    atomic_store(&g_sound_on, 1);
}
/* right before the sound engine gets the ears of player w19: sp = + 0 where, + 0x10 and + 0x70 where they point, + 0x30 from there to the camera */
static int h_ears(MtHookCtx *c, void *u) {
    (void)u;
    if (!atomic_load(&g_sound_on) || H->reg_get(c, 19) != 0) return MT_CONTINUE;
    uint64_t a = H->reg_get(c, MT_REG_SP);
    float at[3] = {g_ear_at[0], g_ear_at[1], g_ear_at[2]}, x = g_cam_target.x - g_cam_eye.x, z = g_cam_target.z - g_cam_eye.z, d = sqrtf(x * x + z * z);
    float to[3] = {g_cam_eye.x - at[0], g_cam_eye.y - at[1], g_cam_eye.z - at[2]};
    wr(a, at, 12), wr(a + 0x30, to, 12);
    if (d > 1) { float way[3] = {x / d, 0, z / d}; wr(a + 0x10, way, 12), wr(a + 0x70, way, 12); }
    return MT_CONTINUE;
}
/* how loud the music may be where the player is (s0): the sky is silent for the game, not for us */
static int h_music_volume(MtHookCtx *c, void *u) {
    (void)u;
    if (!atomic_load(&g_sound_on)) return MT_CONTINUE;
    mt_vreg_set_f32(H, c, 0, g_music_level);
    return MT_HANDLED;
}
