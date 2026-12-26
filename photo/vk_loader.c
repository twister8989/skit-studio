// Optional Vulkan transport. Only load a trusted system library by its fixed
// soname. Normal CPU builds need neither the Vulkan SDK nor the Vulkan loader.
#include <dlfcn.h>
#include <stdlib.h>
#include <stdint.h>
#include "vulkan/skit_vk.h"

typedef struct {
    void *lib, *context;
    void (*close)(void *);
    void (*frame)(void *);
    uint64_t (*identity)(void *);
    int32_t (*scene)(void *,const float *,uint64_t,const uint32_t *,uint64_t);
    int32_t (*trace)(void *,const float *,float *,uint32_t,uint32_t);
} Transport;

void skit_rtc_vk_close(uint64_t id) {
    Transport *p=(Transport *)(uintptr_t)id;
    if (!p) return;
    if (p->context) p->close(p->context);
    if (p->lib) dlclose(p->lib);
    free(p);
}

uint64_t skit_rtc_vk_open(uint32_t software) {
    Transport *p=calloc(1,sizeof(*p));
    if (!p) return 0;
    p->lib=dlopen("libskit_vk.so", RTLD_NOW|RTLD_LOCAL);
    if (!p->lib) goto bad;
    void *(*open)(uint32_t)=dlsym(p->lib,"skit_vk_v1_open");
    p->frame=dlsym(p->lib,"skit_vk_v1_frame");
    p->close=dlsym(p->lib,"skit_vk_v1_close");
    p->identity=dlsym(p->lib,"skit_vk_v1_identity");
    p->scene=dlsym(p->lib,"skit_vk_v1_scene");
    p->trace=dlsym(p->lib,"skit_vk_v1_trace");
    if (!open || !p->frame || !p->close || !p->identity || !p->scene || !p->trace) goto bad;
    p->context=open(software);
    if (p->context) return (uint64_t)(uintptr_t)p;
bad:
    skit_rtc_vk_close((uint64_t)(uintptr_t)p);
    return 0;
}

void skit_rtc_vk_frame(uint64_t id) {
    Transport *p=(Transport *)(uintptr_t)id;
    if (p) p->frame(p->context);
}

uint64_t skit_rtc_vk_identity(uint64_t id) {
    Transport *p=(Transport *)(uintptr_t)id;
    return p ? p->identity(p->context) : 0;
}

int32_t skit_rtc_vk_scene(uint64_t id,const float *v,size_t n,const uint32_t *ix,size_t k) {
    Transport *p=(Transport *)(uintptr_t)id;
    if (!p || !v || !ix || !n || !k || n%3 || k%3) return 0;
    return p->scene(p->context,v,n,ix,k);
}

int32_t skit_rtc_vk_trace(uint64_t id,const float *r,size_t n,float *h,size_t m,uint32_t any) {
    Transport *p=(Transport *)(uintptr_t)id;
    if (!p || !r || !h || !n || n%8 || m<n || n>65536*8 || any>1) return 0;
    return p->trace(p->context,r,h,(uint32_t)(n/8),any);
}
