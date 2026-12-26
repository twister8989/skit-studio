// Run the discrete-memory transfer path against real OIDN on any supported CPU.
// This exercises allocation, reuse, resizing, synchronization and readback.
// It does not imply that an actual GPU was detected or used.
#include "../photo/oidn.c"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static void frame(uint32_t w, uint32_t h, unsigned seed, bool reuse) {
    size_t count = (size_t)w*h*3;
    size_t bytes = count*sizeof(float);
    float *data = calloc(5, bytes);
    assert(data);
    float *color = data, *albedo = data+count, *normal = data+2*count;
    float *direct = data+3*count, *staged = data+4*count;
    for (size_t i = 0; i < count; ++i) {
        color[i] = (float)((i*13+seed)%67)/63.0f;
        albedo[i] = 0.35f;
        normal[i] = i%3 == 2 ? 1.0f : 0.0f;
    }
    assert(skit_oidn(w,h,color,count,albedo,count,normal,count,direct,count));
    assert(!skit_oidn(w,h,color,count-1,albedo,count,normal,count,direct,count));
    Buffer prior = rt.image[0];
    void *images[4] = {color,albedo,normal,staged};
    assert(run_filter(w,h,images,true));
    assert(rt.bytes == bytes);
    if (reuse) assert(prior && prior == rt.image[0]);
    for (size_t i = 0; i < count; ++i) {
        assert(isfinite(direct[i]));
        assert(isfinite(staged[i]));
    }
    assert(memcmp(staged,direct,bytes) == 0);
    assert(memcmp(staged,color,bytes) != 0);
    free(data);
}

int main(void) {
    int32_t devices[4] = {0};
    skit_oidn_catalog(devices,4);
    bool cpu = false;
    for (int i = 0; i < 4; ++i) cpu |= devices[i] == CPU_DEVICE;
    if (!cpu || !has_staging()) {
        puts("An OIDN 2 CPU backend and device buffer API are required.");
        return 77;
    }
    frame(97,61,0,false);
    frame(97,61,31,true);
    frame(64,80,8,false);
    frame(64,80,2,true);
    skit_oidn_select(0);
    assert(!rt.dev && !rt.filter && !rt.image[0] && !rt.bytes);
    puts("Four OIDN staged CPU outputs matched direct CPU output byte for byte.");
    return 0;
}
