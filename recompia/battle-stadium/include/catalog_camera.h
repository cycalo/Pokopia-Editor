/* The world's view, for the catalog's camera mods. MIT.

   A camera object keeps its eye, target and up hint (three floats each) at +0x10, +0x20, +0x30. Once a frame Camera::Update rebuilds each
   camera's view from them: the stop "cam_before" sits right before that (main+0x1f11ea8 in 2.0.1, main+0x2058148 in 3.0.0; the camera in x19), "cam_after" right
   after. A mod changes the three values before, and takes its change out again after, so the view is built from the mod's values while the
   game's own logic keeps reading its own.

   Several cameras carry the world's view each frame (the game's own, the engine's copy that the picture is drawn with, one for an effect
   pass), and the UI's camera goes through the same function. The game's own is told by where Update is called from (CAM_GAME_201); its
   values are the reference, and any camera whose eye, target and field of view match it shows the world's view too. Only while the world is
   up (GameMgr.permissions is not 0).

   Changes are kept as differences, so several mods at the same stop add up and come out again whatever their order. Heights are along +y. */
#ifndef CATALOG_CAMERA_H
#define CATALOG_CAMERA_H

#include <modtopia/modtopia.h>

#include <math.h>
#include <stdatomic.h>
#include <string.h>

typedef struct { float x, y, z; } V3;
static inline V3 v3(float x, float y, float z) { V3 a = {x, y, z}; return a; }
static inline V3 v_add(V3 a, V3 b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline V3 v_sub(V3 a, V3 b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline V3 v_mul(V3 a, float k) { return v3(a.x * k, a.y * k, a.z * k); }
static inline float v_dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V3 v_cross(V3 a, V3 b) { return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static inline float v_len(V3 a) { return sqrtf(v_dot(a, a)); }
static inline V3 v_norm(V3 a) { float l = v_len(a); return l > 1e-6f ? v_mul(a, 1 / l) : v3(0, 0, 1); }
/* a rotated around the unit axis k by angle (Rodrigues) */
static inline V3 v_rot(V3 a, V3 k, float angle) {
    float c = cosf(angle), s = sinf(angle);
    return v_add(v_add(v_mul(a, c), v_mul(v_cross(k, a), s)), v_mul(k, v_dot(k, a) * (1 - c)));
}

#define CAM_GAME_201 0x8cc574ull   /* in main: where the game's own camera gets back from Camera::Update (game 2.0.1) */
#define CAM_GAME_300 0x986e74ull   /* same call site in Render::PopulateSceneTargets (game 3.0.0) */
#define CAM_SLOTS 8

typedef struct { uint64_t cam; V3 d_eye, d_target, d_up; } CamSlot;
static CamSlot cam_slots[CAM_SLOTS];
static atomic_flag cam_lock = ATOMIC_FLAG_INIT;
static uint64_t cam_game_site, cam_game_mgr;
static uint64_t cam_permissions_offset;
static _Atomic int cam_in_world, cam_ref_ok;
static V3 cam_ref_eye, cam_ref_target;
static float cam_ref_fov;

static int cam_frame(MtMod *mod, const MtEvent *ev, void *user) {
    const MtHost *h = user;
    uint64_t mgr = 0;
    uint32_t perms = 0;
    if (h->mem_read(cam_game_mgr, &mgr, 8) == MT_OK && mgr) h->mem_read(mgr + cam_permissions_offset, &perms, 4);
    if (!perms) atomic_store(&cam_ref_ok, 0);
    atomic_store(&cam_in_world, perms != 0);
    return MT_EVENT_CONTINUE;
}
/* MT_OK when this game version's camera is known */
static int cam_init(const MtHost *h, MtMod *mod) {
    uint64_t base = h->module_base("main");
    cam_game_mgr = h->resolve(mod, "GameMgr");
    if (!base || !cam_game_mgr) return MT_ERR;
    if (!strcmp(h->game_version, "2.0.1")) cam_game_site = base + CAM_GAME_201, cam_permissions_offset = 0x8c;
    else if (!strcmp(h->game_version, "3.0.0")) cam_game_site = base + CAM_GAME_300, cam_permissions_offset = 0xac;
    else return MT_ERR;
    h->subscribe(mod, "FrameStart", MT_PRIORITY_HIGH, cam_frame, (void *)h);
    return MT_OK;
}
/* at "cam_before": 1 with the camera and its values when it shows the world's view */
static int cam_match(const MtHost *h, MtHookCtx *ctx, uint64_t *cam, V3 *eye, V3 *target, V3 *up) {
    float fov = 0;
    if (!atomic_load(&cam_in_world)) return 0;
    uint64_t c = h->reg_get(ctx, 19);
    if (h->mem_read(c + 0x10, eye, 12) != MT_OK || h->mem_read(c + 0x20, target, 12) != MT_OK || h->mem_read(c + 0x30, up, 12) != MT_OK ||
        h->mem_read(c + 0x148, &fov, 4) != MT_OK) return 0;
    if (h->reg_get(ctx, 30) == cam_game_site) {
        cam_ref_eye = *eye, cam_ref_target = *target, cam_ref_fov = fov;
        atomic_store(&cam_ref_ok, 1);
    } else if (!atomic_load(&cam_ref_ok) || v_len(v_sub(*eye, cam_ref_eye)) > 60 || v_len(v_sub(*target, cam_ref_target)) > 60 || fabsf(fov - cam_ref_fov) > 0.02f) {
        return 0;
    }
    *cam = c;
    return 1;
}
/* at "cam_before", after cam_match: the view is built from these; up may be the one cam_match gave */
static void cam_apply(const MtHost *h, uint64_t cam, V3 was_eye, V3 was_target, V3 was_up, V3 eye, V3 target, V3 up) {
    while (atomic_flag_test_and_set(&cam_lock)) {}
    int k = -1;
    for (int i = 0; i < CAM_SLOTS; i++) {
        if (cam_slots[i].cam == cam) { k = i; break; }
        if (!cam_slots[i].cam && k < 0) k = i;
    }
    if (k >= 0) cam_slots[k].cam = cam, cam_slots[k].d_eye = v_sub(eye, was_eye), cam_slots[k].d_target = v_sub(target, was_target), cam_slots[k].d_up = v_sub(up, was_up);
    atomic_flag_clear(&cam_lock);
    if (k < 0) return;   /* no room to remember it: left alone */
    h->mem_write(cam + 0x10, &eye, 12), h->mem_write(cam + 0x20, &target, 12), h->mem_write(cam + 0x30, &up, 12);
}
/* at "cam_after": this mod's change comes out of the camera's values again */
static int cam_after(MtHookCtx *ctx, void *user) {
    const MtHost *h = user;
    uint64_t cam = h->reg_get(ctx, 19);
    CamSlot s = {0};
    while (atomic_flag_test_and_set(&cam_lock)) {}
    for (int i = 0; i < CAM_SLOTS; i++)
        if (cam_slots[i].cam == cam) { s = cam_slots[i]; cam_slots[i].cam = 0; break; }
    atomic_flag_clear(&cam_lock);
    V3 eye, target, up;
    if (!s.cam || h->mem_read(cam + 0x10, &eye, 12) != MT_OK || h->mem_read(cam + 0x20, &target, 12) != MT_OK || h->mem_read(cam + 0x30, &up, 12) != MT_OK) return MT_CONTINUE;
    eye = v_sub(eye, s.d_eye), target = v_sub(target, s.d_target), up = v_sub(up, s.d_up);
    h->mem_write(cam + 0x10, &eye, 12), h->mem_write(cam + 0x20, &target, 12), h->mem_write(cam + 0x30, &up, 12);
    return MT_CONTINUE;
}

#endif
