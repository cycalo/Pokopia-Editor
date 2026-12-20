/* The battle engine: Pokemon Showdown's simulator with its Champions rules (the engine folder, bundled into build/engine.js) run by QuickJS.
 * It has a thread of its own, so the game never waits for it. One text goes in (engine_ask), one comes out (engine_answer); see
 * engine/main.ts for what they say. Between two questions the thread lets the opponent think about its next choice. */
#pragma once
#include "quickjs.h"

#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#elif defined STADIUM_SWITCH
#include "host.h"                       /* the emulator / Switch build: mods/resident-battle-stadium */
#else
#include <pthread.h>
#include <time.h>
#endif

#ifdef __ANDROID__   /* the NDK's clang (r28) has no #embed yet */
__asm__(".pushsection .rodata\n.hidden stadium_engine_js\n.hidden stadium_engine_js_end\n.globl stadium_engine_js\n.globl stadium_engine_js_end\n"
        "stadium_engine_js:\n.incbin \"engine.js\"\nstadium_engine_js_end:\n.byte 0\n.popsection");
extern const char stadium_engine_js[], stadium_engine_js_end[];
#define ENGINE_JS stadium_engine_js
#define ENGINE_JS_LEN ((size_t)(stadium_engine_js_end - stadium_engine_js))
#else
static const char ENGINE_JS[] = {
#embed "engine.js"
    , 0};
#define ENGINE_JS_LEN (sizeof ENGINE_JS - 1)
#endif

enum { ENG_OFF, ENG_IDLE, ENG_ASKED, ENG_DONE, ENG_FAILED };
static _Atomic int g_eng;          /* ENG_*. The game's thread writes the question while IDLE, the engine's thread the answer while ASKED */
static char *g_eng_in, *g_eng_out;
static char g_eng_why[512];        /* why it failed */
static _Atomic int g_eng_load_ms;

static uint64_t eng_us(void) {
#ifdef STADIUM_SWITCH
    return host_us();
#elif defined _WIN32
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f), QueryPerformanceCounter(&c);
    return (uint64_t)(c.QuadPart / f.QuadPart) * 1000000 + (uint64_t)(c.QuadPart % f.QuadPart) * 1000000 / (uint64_t)f.QuadPart;
#else
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000 + (uint64_t)t.tv_nsec / 1000;
#endif
}
static void eng_sleep(int ms) {
#ifdef STADIUM_SWITCH
    host_sleep(ms);
#elif defined _WIN32
    Sleep((DWORD)ms);
#else
    struct timespec t = {0, ms * 1000000L};
    nanosleep(&t, NULL);
#endif
}
static JSValue eng_now(JSContext *c, JSValueConst self, int n, JSValueConst *a) { (void)self, (void)n, (void)a; return JS_NewFloat64(c, (double)eng_us() / 1000.0); }
static void eng_fail(JSContext *c, const char *where) {
    JSValue e = JS_GetException(c);
    const char *s = JS_ToCString(c, e);
    snprintf(g_eng_why, sizeof g_eng_why, "%s: %s", where, s ? s : "?");
    if (s) JS_FreeCString(c, s);
    JS_FreeValue(c, e);
}
/* one command; the answer is malloc'ed, NULL when the script itself broke */
static char *eng_run(JSContext *c, JSValue fn, const char *q) {
    JSValue a = JS_NewString(c, q), r = JS_Call(c, fn, JS_UNDEFINED, 1, &a);
    char *out = NULL;
    JS_FreeValue(c, a);
    if (JS_IsException(r)) eng_fail(c, "command");
    else {
        const char *s = JS_ToCString(c, r);
        if (s) out = strdup(s), JS_FreeCString(c, s);
    }
    JS_FreeValue(c, r);
    return out;
}
static void eng_thread(void) {
    uint64_t t0 = eng_us();
    JSRuntime *rt = JS_NewRuntime();
    JSContext *c = rt ? JS_NewContext(rt) : NULL;
    if (!c) { atomic_store(&g_eng, ENG_FAILED); return; }
#ifdef STADIUM_SWITCH
    JS_SetMaxStackSize(rt, 3u << 20);
    JS_SetMemoryLimit(rt, 60u << 20);
#else
    JS_SetMaxStackSize(rt, 12u << 20);
    JS_SetMemoryLimit(rt, 512u << 20);
#endif
    JSValue g = JS_GetGlobalObject(c);
    JS_SetPropertyStr(c, g, "now", JS_NewCFunction(c, eng_now, "now", 0));
    JSValue r = JS_Eval(c, ENGINE_JS, ENGINE_JS_LEN, "engine.js", JS_EVAL_TYPE_GLOBAL);
    if (JS_IsException(r)) { eng_fail(c, "start"); atomic_store(&g_eng, ENG_FAILED); return; }
    JS_FreeValue(c, r);
    JSValue m = JS_GetPropertyStr(c, g, "Stadium");
    if (JS_IsUndefined(m)) {   /* a top level `var` of the script */
        JS_FreeValue(c, m);
        m = JS_Eval(c, "Stadium", 7, "x", JS_EVAL_TYPE_GLOBAL);
    }
    JSValue fn = JS_GetPropertyStr(c, m, "command");
    if (!JS_IsFunction(c, fn)) { snprintf(g_eng_why, sizeof g_eng_why, "no command()"); atomic_store(&g_eng, ENG_FAILED); return; }
    atomic_store(&g_eng_load_ms, (int)((eng_us() - t0) / 1000));
    atomic_store(&g_eng, ENG_IDLE);
    for (int think = 0;;) {
        if (atomic_load_explicit(&g_eng, memory_order_acquire) == ENG_ASKED) {
            char *o = eng_run(c, fn, g_eng_in);
            free(g_eng_out);
            g_eng_out = o ? o : strdup("error\tthe engine broke");
            think = !strncmp(g_eng_in, "start", 5) || !strncmp(g_eng_in, "choose", 6);
            atomic_store_explicit(&g_eng, ENG_DONE, memory_order_release);
        } else if (think) {
            char *o = eng_run(c, fn, "think\t25");
            think = o && !strcmp(o, "done\t0");
            free(o);
        } else eng_sleep(4);
    }
}
#ifdef _WIN32
static DWORD WINAPI eng_main(void *u) { (void)u; eng_thread(); return 0; }
static int engine_start(void) {
    HANDLE h = CreateThread(NULL, 16u << 20, eng_main, NULL, STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
    if (!h) return 0;
    SetThreadPriority(h, THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(h);
    return 1;
}
#elif defined STADIUM_SWITCH
static int engine_start(void) { return host_thread(eng_thread); }
#else
static void *eng_main(void *u) { (void)u; eng_thread(); return NULL; }
static int engine_start(void) {
    pthread_attr_t a;
    pthread_t t;
    pthread_attr_init(&a);
    pthread_attr_setstacksize(&a, 16u << 20);
    pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
    int ok = !pthread_create(&t, &a, eng_main, NULL);
    pthread_attr_destroy(&a);
    return ok;
}
#endif
/* 1: the question is taken. Not while another one waits for its answer */
static int engine_ask(const char *q) {
    if (atomic_load(&g_eng) != ENG_IDLE) return 0;
    free(g_eng_in);
    g_eng_in = strdup(q);
    atomic_store_explicit(&g_eng, ENG_ASKED, memory_order_release);
    return 1;
}
/* The answer once it is there, else NULL. The caller's to free */
static char *engine_answer(void) {
    if (atomic_load_explicit(&g_eng, memory_order_acquire) != ENG_DONE) return NULL;
    char *o = g_eng_out;
    g_eng_out = NULL;
    atomic_store(&g_eng, ENG_IDLE);
    return o;
}
