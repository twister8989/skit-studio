// Test-only implementation of the optional traversal ABI. Emulate an unavailable
// geometry builder or an error after part of the frame has already been shaded.
#include "../photo/vulkan/skit_vk.h"
#include <stdlib.h>
#include <string.h>

struct Fault { uint32_t software, calls; };

void *skit_vk_v1_open(uint32_t software) {
    struct Fault *f = calloc(1, sizeof *f);
    if (f) f->software = software;
    return f;
}

void skit_vk_v1_close(void *context) { free(context); }
void skit_vk_v1_frame(void *context) { (void)context; }
uint64_t skit_vk_v1_identity(void *context) { return context ? 0x5a17 : 0; }

int32_t skit_vk_v1_scene(void *context, const float *xyz, uint64_t n,
                         const uint32_t *indices, uint64_t k) {
    return ((struct Fault *)context)->software && xyz && n && indices && k;
}

int32_t skit_vk_v1_trace(void *context, const float *rays, float *hits,
                         uint32_t count, uint32_t occlusion) {
    struct Fault *f = context;
    if (f->calls++ || !rays || occlusion || count > 65536) return 0;
    // A deliberately incorrect first batch should never reach the print or cache.
    memset(hits, 0, count * 8 * sizeof *hits);
    const uint32_t miss = UINT32_MAX;
    for (uint32_t i = 0; i < count; ++i) memcpy(hits + i * 8, &miss, sizeof miss);
    return 1;
}
