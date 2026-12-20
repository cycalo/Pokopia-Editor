/* The battle camera: shots from the middle of the pitch (x: from the player's side to the opponent's, y up, z towards the open side),
 * the view glides from one to the next. The game's own camera keeps its values (catalog_camera.h). */
#pragma once
#include "catalog_camera.h"
#include "arena.h"

#define FIELD_X 6.0f                            /* the Pokemon stand this far from the middle */
static _Atomic int g_cam_on, g_cam_watch;
static volatile float g_fwd_x, g_fwd_z = -1;     /* where the game's own camera looks: the stick goes by it */
static V3 g_cam_eye, g_cam_target;              /* what the picture is drawn from */
static V3 g_want_eye, g_want_target;
static float g_glide = 4.0f, g_shake;           /* how fast it follows (1/s) */
static int g_drift;                             /* a slow sway: the wide shot */
static int g_intro_on;
static uint64_t g_shot_at;

static V3 at_v3(float x, float y, float z) { V3f p = arena_pos(x, y, z); return v3(p.x, p.y, p.z); }
static void shot_set(float ex, float ey, float ez, float tx, float ty, float tz, float glide) {
    g_want_eye = at_v3(ex, ey, ez), g_want_target = at_v3(tx, ty, tz), g_glide = glide, g_drift = 0, g_shot_at = ms_now();
    if (!atomic_load(&g_cam_on)) g_cam_eye = g_want_eye, g_cam_target = g_want_target, atomic_store(&g_cam_on, 1);
}
static void shot_cut(void) { g_cam_eye = g_want_eye, g_cam_target = g_want_target; }
static void shot_wide(void) {                   /* over the shoulder of the player's side */
    if (g_drift) return;
    if (g_doubles) shot_set(-12.4f, 5.7f, 8.5f, 2.5f, -0.7f, -0.3f, 2.6f);
    else shot_set(-11.5f, 3.9f, 4.9f, 2.8f, -0.2f, -0.6f, 2.6f);
    g_drift = 1;
}
static void shot_place(int s, int in) {         /* one Pokemon from the front: coming out or fainting */
    float side = s < 2 ? -1.0f : 1.0f, z = g_doubles ? (s & 1 ? 3.0f : -3.0f) : 0.0f;
    shot_set(side * (FIELD_X - 4.6f), in ? 2.3f : 3.0f, z + 4.8f, side * FIELD_X, 1.2f, z, 5.0f);
}
static void shot_attack(int s, int mask) {      /* along the field, from behind the one that attacks */
    float side = s < 2 ? -1.0f : 1.0f, z = g_doubles ? (s & 1 ? 3.0f : -3.0f) : 0.0f;
    if (mask & (s < 2 ? 12 : 3)) shot_set(side * (FIELD_X + 4.6f), 3.6f, z + 4.4f, -side * 3.0f, 0.6f, z * 0.2f, 4.5f);
    else shot_place(s, 1);
}
static void shot_shake(float k) { g_shake = k; }
static void camera_tick(float dt) {
    static float t;
    if (!atomic_load(&g_cam_on)) return;
    float k = 1.0f - expf(-g_glide * dt);
    V3 eye = g_want_eye, target = g_want_target;
    t += dt;
    if (g_intro_on) {                           /* once round the stadium, coming down */
        float a = (float)(ms_now() - g_shot_at) / 5200.0f, u = clampf(a, 0, 1), w = u * u * (3 - 2 * u), ang = -2.3f + 3.3f * w, r = 36.0f - 20.0f * w;
        g_cam_eye = at_v3(-sinf(ang) * r, 17.0f - 10.5f * w, cosf(ang) * r * 0.8f), g_cam_target = at_v3(1.5f * w, 2.5f - 1.4f * w, -3.0f + 2.5f * w);
        return;
    }
    if (g_drift) eye = v_add(eye, v3(sinf(t * 0.23f) * 90.0f, sinf(t * 0.31f) * 30.0f, cosf(t * 0.19f) * 70.0f));
    g_cam_eye = v_add(g_cam_eye, v_mul(v_sub(eye, g_cam_eye), k)), g_cam_target = v_add(g_cam_target, v_mul(v_sub(target, g_cam_target), k));
    if (g_shake > 0.01f) {
        g_cam_target = v_add(g_cam_target, v3(sinf(t * 71) * 22 * g_shake, cosf(t * 83) * 26 * g_shake, 0));
        g_shake *= expf(-7.0f * dt);
    }
}
static int h_cam_before(MtHookCtx *c, void *u) {
    (void)u;
    uint64_t cam;
    V3 eye, target, up;
    if (!atomic_load(&g_cam_watch) || !cam_match(H, c, &cam, &eye, &target, &up)) return MT_CONTINUE;
    float x = target.x - eye.x, z = target.z - eye.z, d = sqrtf(x * x + z * z);
    if (d > 1) g_fwd_x = x / d, g_fwd_z = z / d;
    if (atomic_load(&g_cam_on)) cam_apply(H, cam, eye, target, up, g_cam_eye, g_cam_target, v3(0, 1, 0));
    return MT_CONTINUE;
}
