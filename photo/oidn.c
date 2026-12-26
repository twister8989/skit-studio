// Synchronous OIDN 2 ABI. The Blood caller chooses devices and handles fallback.
// Only CPU uses borrowed host pointers. Discrete GPUs own their staging buffers.
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <dlfcn.h>
#include <pthread.h>

typedef struct OIDNDeviceImpl *Device;
typedef struct OIDNFilterImpl *Filter;
typedef struct OIDNBufferImpl *Buffer;
enum { CPU_DEVICE = 1, HIP_DEVICE = 4, FLOAT3_IMAGE = 3, DEVICE_STORAGE = 2 };

static struct {
    void *lib;
    Device dev;
    Filter filter;
    Buffer image[4];
    size_t bytes;
    int (*GetNumPhysicalDevices)(void);
    int (*GetPhysicalDeviceInt)(int, const char *);
    Device (*NewDevice)(int);
    void (*CommitDevice)(Device);
    int (*GetDeviceInt)(Device, const char *);
    int (*GetDeviceError)(Device, const char **);
    void (*ReleaseDevice)(Device);
    Buffer (*NewBufferWithStorage)(Device, size_t, int);
    void (*ReadBuffer)(Buffer, size_t, size_t, void *);
    void (*WriteBuffer)(Buffer, size_t, size_t, const void *);
    void (*ReleaseBuffer)(Buffer);
    Filter (*NewFilter)(Device, const char *);
    void (*SetFilterImage)(Filter, const char *, Buffer, int,
                           size_t, size_t, size_t, size_t, size_t);
    void (*SetSharedFilterImage)(Filter, const char *, void *, int,
                                 size_t, size_t, size_t, size_t, size_t);
    void (*UnsetFilterImage)(Filter, const char *);
    void (*SetFilterBool)(Filter, const char *, bool);
    void (*CommitFilter)(Filter);
    void (*ExecuteFilter)(Filter);
    void (*ReleaseFilter)(Filter);
} rt;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static bool tried, registered;
static int32_t target = CPU_DEVICE;

static void free_images(void) {
    for (int i = 0; i < 4; ++i) {
        if (rt.image[i]) rt.ReleaseBuffer(rt.image[i]);
        rt.image[i] = NULL;
    }
    rt.bytes = 0;
}

static void reset(void) {
    if (rt.filter) rt.ReleaseFilter(rt.filter);
    free_images();
    if (rt.dev) rt.ReleaseDevice(rt.dev);
    rt.filter = NULL;
    rt.dev = NULL;
}

static void shutdown_oidn(void) {
    pthread_mutex_lock(&lock);
    reset();
    dlclose(rt.lib);
    rt.lib = NULL;
    pthread_mutex_unlock(&lock);
}

static void load_oidn(void) {
    if (tried) return;
    tried = true;
    rt.lib = dlopen("libOpenImageDenoise.so.2", RTLD_NOW | RTLD_LOCAL);
    if (!rt.lib) return;
#define GET(op) if (!(rt.op = dlsym(rt.lib, "oidn" #op))) goto fail
    GET(NewDevice);
    GET(CommitDevice);
    GET(GetDeviceInt);
    GET(GetDeviceError);
    GET(ReleaseDevice);
    GET(NewFilter);
    GET(SetSharedFilterImage);
    GET(UnsetFilterImage);
    GET(SetFilterBool);
    GET(CommitFilter);
    GET(ExecuteFilter);
    GET(ReleaseFilter);
#undef GET
    // The CPU path still works if a minimal runtime lacks staging symbols.
#define OPT(op) rt.op = dlsym(rt.lib, "oidn" #op)
    OPT(GetNumPhysicalDevices);
    OPT(GetPhysicalDeviceInt);
    OPT(NewBufferWithStorage);
    OPT(ReadBuffer);
    OPT(WriteBuffer);
    OPT(ReleaseBuffer);
    OPT(SetFilterImage);
#undef OPT
    return;
fail:
    dlclose(rt.lib);
    rt.lib = NULL;
}

static bool has_staging(void) {
    return rt.NewBufferWithStorage && rt.ReadBuffer && rt.WriteBuffer &&
           rt.ReleaseBuffer && rt.SetFilterImage;
}

// Distinct backend types in OIDN physical preference order.
void skit_oidn_catalog(int32_t *types, size_t capacity) {
    pthread_mutex_lock(&lock);
    load_oidn();
    if (rt.lib && rt.GetNumPhysicalDevices && rt.GetPhysicalDeviceInt) {
        int count = rt.GetNumPhysicalDevices();
        unsigned seen = 0;
        size_t n = 0;
        for (int i = 0; i < count && n < capacity; ++i) {
            int t = rt.GetPhysicalDeviceInt(i, "type");
            if (t < CPU_DEVICE || t > HIP_DEVICE || (seen & (1u << t))) continue;
            if (t != CPU_DEVICE && !has_staging()) continue;
            seen |= 1u << t;
            types[n++] = t;
        }
    }
    pthread_mutex_unlock(&lock);
}

int32_t skit_oidn_target(void) {
    pthread_mutex_lock(&lock);
    int32_t t = target;
    pthread_mutex_unlock(&lock);
    return t;
}

void skit_oidn_select(int32_t t) {
    if (t < 0 || t > HIP_DEVICE) return;
    pthread_mutex_lock(&lock);
    if (target != t) {
        reset();
        target = t;
    }
    pthread_mutex_unlock(&lock);
}

static bool setup(void) {
    if (rt.dev) return true;
    if (!target) return false;
    load_oidn();
    if (!rt.lib || (target != CPU_DEVICE && !has_staging())) return false;
    rt.dev = rt.NewDevice(target);
    if (!rt.dev) {
        rt.GetDeviceError(NULL, NULL);
        return false;
    }
    rt.CommitDevice(rt.dev);
    if (rt.GetDeviceError(rt.dev, NULL) || rt.GetDeviceInt(rt.dev, "type") != target) goto fail;
    rt.filter = rt.NewFilter(rt.dev, "RT");
    if (!rt.filter) goto fail;
    rt.SetFilterBool(rt.filter, "hdr", true);
    rt.SetFilterBool(rt.filter, "cleanAux", true);
    if (rt.GetDeviceError(rt.dev, NULL)) goto fail;
    return true;
fail:
    reset();
    return false;
}

// Register only after the first execution, once lazy CPU or GPU initialization
// has completed. A catalog query never retains host images.
static void register_shutdown(void) {
    if (!registered && rt.lib) {
        if (atexit(shutdown_oidn) == 0) registered = true;
        else reset();
    }
}

static bool stage(size_t bytes) {
    if (rt.bytes == bytes) return true;
    free_images();
    for (int i = 0; i < 4; ++i) {
        rt.image[i] = rt.NewBufferWithStorage(rt.dev, bytes, DEVICE_STORAGE);
        if (!rt.image[i] || rt.GetDeviceError(rt.dev, NULL)) return false;
    }
    rt.bytes = bytes;
    return true;
}

static bool run_filter(uint32_t w, uint32_t h, void *images[4], bool buffered) {
    const char *names[4] = {"color", "albedo", "normal", "output"};
    const size_t bytes = (size_t)w*h*3*sizeof(float);
    if (buffered && !stage(bytes)) return false;
    for (int i = 0; i < 4; ++i) {
        if (buffered) {
            if (i < 3) rt.WriteBuffer(rt.image[i], 0, bytes, images[i]);
            rt.SetFilterImage(rt.filter, names[i], rt.image[i], FLOAT3_IMAGE, w, h, 0, 0, 0);
        } else {
            rt.SetSharedFilterImage(rt.filter, names[i], images[i], FLOAT3_IMAGE, w, h, 0, 0, 0);
        }
    }
    if (rt.GetDeviceError(rt.dev, NULL)) return false;
    rt.CommitFilter(rt.filter);
    if (rt.GetDeviceError(rt.dev, NULL)) return false;
    rt.ExecuteFilter(rt.filter);
    if (rt.GetDeviceError(rt.dev, NULL)) return false;
    if (buffered) rt.ReadBuffer(rt.image[3], 0, bytes, images[3]);
    for (int i = 0; i < 4; ++i)
        rt.UnsetFilterImage(rt.filter, names[i]);
    return !rt.GetDeviceError(rt.dev, NULL);
}

int32_t skit_oidn(uint32_t w, uint32_t h, const float *rgb, size_t n,
                  const float *alb, size_t na, const float *nrm, size_t nn,
                  float *out, size_t no) {
    if (!w || !h || (size_t)w > SIZE_MAX / h / 3 / sizeof(float) ||
        n != (size_t)w*h*3 || na != n || nn != n || no != n ||
        !rgb || !alb || !nrm || !out)
        return 0;
    void *images[4] = {(void *)rgb, (void *)alb, (void *)nrm, out};
    pthread_mutex_lock(&lock);
    int32_t ok = setup() && run_filter(w,h,images,target != CPU_DEVICE);
    if (!ok) reset();
    register_shutdown();
    pthread_mutex_unlock(&lock);
    return ok;
}

// Query the CPU filter version only for persistent filtered-image reuse.
// A read-only disk hit can exit without ever executing the filter.
int32_t skit_oidn_cpu_version(void) {
    pthread_mutex_lock(&lock);
    const bool ready = rt.dev != NULL;
    int32_t version = 0;
    if (target == CPU_DEVICE && setup()) {
        version = rt.GetDeviceInt(rt.dev, "version");
        if (rt.GetDeviceError(rt.dev, NULL)) version = 0;
    }
    if (!ready) reset();
    pthread_mutex_unlock(&lock);
    return version;
}
