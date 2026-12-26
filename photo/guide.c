// The regular Blood build needs only libdl. Load the optional Open PGL
// bridge on request and keep its handle alive through all parallel queries.
#include <dlfcn.h>
#include <stdint.h>
#include <stdlib.h>

typedef struct {
    void *lib, *ctx;
    int32_t (*fit)(void *, const float *, size_t);
    int32_t (*query)(void *, float *);
    void (*close)(void *);
} Guide;

uint64_t skit_rtc_guide_open(void) {
    Guide *g = calloc(1, sizeof(*g));
    if (!g) return 0;
    g->lib = dlopen("libskit-openpgl.so", RTLD_NOW | RTLD_LOCAL);
    if (g->lib) {
        void *(*create)(void) = dlsym(g->lib, "skit_pgl_create");
        g->fit = dlsym(g->lib, "skit_pgl_fit");
        g->query = dlsym(g->lib, "skit_pgl_query");
        g->close = dlsym(g->lib, "skit_pgl_close");
        if (create && g->fit && g->query && g->close && (g->ctx = create()))
            return (uint64_t)(uintptr_t)g;
        dlclose(g->lib);
    }
    free(g);
    return 0;
}

int32_t skit_rtc_guide_fit(uint64_t id, const float *a, size_t n) {
    Guide *g = (Guide *)(uintptr_t)id;
    return g && n && n%9 == 0 && g->fit(g->ctx,a,n/9);
}

int32_t skit_rtc_guide_query(uint64_t id, float *a, size_t n) {
    Guide *g = (Guide *)(uintptr_t)id;
    return g && n == 14 && g->query(g->ctx,a);
}

void skit_rtc_guide_close(uint64_t id) {
    Guide *g = (Guide *)(uintptr_t)id;
    if (!g) return;
    g->close(g->ctx);
    dlclose(g->lib);
    free(g);
}
