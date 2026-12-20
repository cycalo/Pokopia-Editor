/* malloc for the mod alone: the battle engine's JavaScript asks for small pieces all the time, up to about 20 MB. Two-level lists of free
 * pieces by size (as TLSF does), so every call takes the same short time. The names stay inside this module: the game has its own. */
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define HEAP_BYTES (64u << 20)
#define SMALL 5                         /* 32 lists for each power of two */
#define FIRST 9                         /* sizes below 512 have lists of 16 bytes each */
typedef struct Piece { size_t size; struct Piece *before; struct Piece *next, *last; } Piece;     /* size: of the room behind the header, bit 0 free. next, last: only of a free one */
#define HEAD 16
static _Alignas(16) char g_heap[HEAP_BYTES];
static Piece *g_free[32][1 << SMALL];
static uint32_t g_rows, g_lists[32];
static pthread_mutex_t g_heap_lock;
static int g_heap_up;
size_t heap_used;

static Piece *after(Piece *p) { return (Piece *)((char *)p + HEAD + (p->size & ~15ull)); }
static void place(size_t n, int *i, int *j) {
    if (n < 1u << FIRST) { *i = 0, *j = (int)(n >> 4); return; }
    int b = 63 - __builtin_clzll(n);
    *i = b - FIRST + 1, *j = (int)(n >> (b - SMALL)) & ((1 << SMALL) - 1);
}
static void put(Piece *p) {
    int i, j;
    place(p->size & ~15ull, &i, &j);
    p->size |= 1, p->last = NULL, p->next = g_free[i][j];
    if (p->next) p->next->last = p;
    g_free[i][j] = p, g_lists[i] |= 1u << j, g_rows |= 1u << i;
}
static void take(Piece *p) {
    int i, j;
    place(p->size & ~15ull, &i, &j);
    if (p->next) p->next->last = p->last;
    if (p->last) p->last->next = p->next;
    else if (!(g_free[i][j] = p->next)) { g_lists[i] &= ~(1u << j); if (!g_lists[i]) g_rows &= ~(1u << i); }
    p->size &= ~15ull;
}
static void cut(Piece *p, size_t n) {   /* what is behind the first n bytes is free again */
    size_t have = p->size & ~15ull;
    if (have < n + HEAD + 32) return;
    Piece *r = (Piece *)((char *)p + HEAD + n);
    p->size = n, r->size = have - n - HEAD, r->before = p;
    Piece *a = after(r);
    if (a->size & 1) take(a), r->size += HEAD + a->size, a = after(r);
    a->before = r;
    put(r);
}
void heap_start(void) {
    if (g_heap_up) return;
    pthread_mutex_init(&g_heap_lock, NULL);
    Piece *p = (Piece *)g_heap, *end;
    p->size = sizeof g_heap - 2 * HEAD, p->before = NULL;
    end = after(p), end->size = 0, end->before = p;
    put(p), g_heap_up = 1;
}
static size_t round_up(size_t n) { return n < 16 ? 16 : (n + 15) & ~15ull; }
static Piece *find(size_t n) {
    int i, j;
    size_t want = n < 1u << FIRST ? n : n + ((size_t)1 << (63 - __builtin_clzll(n) - SMALL)) - 1;    /* every piece in that list is big enough */
    place(want, &i, &j);
    if (i >= 32) return NULL;
    uint32_t m = g_lists[i] & (~0u << j);
    if (!m) {
        uint32_t r = i >= 31 ? 0 : g_rows & (~0u << (i + 1));
        if (!r) return NULL;
        i = __builtin_ctz(r), m = g_lists[i];
    }
    return g_free[i][__builtin_ctz(m)];
}
void *malloc(size_t n) {
    if (!g_heap_up || n > HEAP_BYTES) return NULL;
    n = round_up(n);
    pthread_mutex_lock(&g_heap_lock);
    Piece *p = find(n);
    if (p) take(p), cut(p, n), heap_used += p->size + HEAD;
    pthread_mutex_unlock(&g_heap_lock);
    return p ? (char *)p + HEAD : NULL;
}
void free(void *v) {
    if (!v) return;
    Piece *p = (Piece *)((char *)v - HEAD), *o;
    pthread_mutex_lock(&g_heap_lock);
    heap_used -= p->size + HEAD;
    o = after(p);
    if (o->size & 1) take(o), p->size += HEAD + o->size;
    if ((o = p->before) && o->size & 1) take(o), o->size += HEAD + p->size, p = o;
    after(p)->before = p;
    put(p);
    pthread_mutex_unlock(&g_heap_lock);
}
size_t malloc_usable_size(void *v) { return v ? ((Piece *)((char *)v - HEAD))->size & ~15ull : 0; }
void *calloc(size_t a, size_t b) {
    size_t n;
    if (__builtin_mul_overflow(a, b, &n)) return NULL;
    void *v = malloc(n);
    return v ? memset(v, 0, n) : NULL;
}
void *realloc(void *v, size_t n) {
    if (!v) return malloc(n);
    if (!n) { free(v); return NULL; }
    if (n > HEAP_BYTES) return NULL;
    Piece *p = (Piece *)((char *)v - HEAD);
    size_t was = p->size, want = round_up(n);
    pthread_mutex_lock(&g_heap_lock);
    if (want > p->size) {               /* into the free piece behind it, where there is one */
        Piece *a = after(p);
        if (a->size & 1 && p->size + HEAD + (a->size & ~15ull) >= want) take(a), p->size += HEAD + a->size, after(p)->before = p;
    }
    int fits = want <= p->size;
    if (fits) cut(p, want), heap_used += p->size - was;
    pthread_mutex_unlock(&g_heap_lock);
    if (fits) return v;
    void *o = malloc(n);
    if (o) memcpy(o, v, was < n ? was : n), free(v);
    return o;
}
char *strdup(const char *s) {
    size_t n = strlen(s) + 1;
    char *o = malloc(n);
    return o ? memcpy(o, s, n) : NULL;
}
