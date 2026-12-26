// Optional C ABI bridge, built separately against Intel Open PGL 0.7.1.
// SDK argument structs and C++ references stay on this side of the boundary.
#include <openpgl/openpgl.h>
#include <cmath>
#include <memory>

struct Guide {
    PGLDevice device{};
    PGLField field{};
    ~Guide() {
        if (field) pglReleaseField(field);
        if (device) pglReleaseDevice(device);
    }
};

extern "C" void *skit_pgl_create() try {
#if defined(__x86_64__)
    if (!__builtin_cpu_supports("avx2") || !__builtin_cpu_supports("fma")) return nullptr;
#else
    return nullptr;
#endif
    auto g = std::make_unique<Guide>();
    g->device = pglNewDevice(PGL_DEVICE_TYPE_CPU_8,0);
    if (!g->device) return nullptr;
    PGLFieldArguments args{};
    pglFieldArgumentsSetDefaults(args,PGL_SPATIAL_STRUCTURE_KDTREE,
        PGL_DIRECTIONAL_DISTRIBUTION_PARALLAX_AWARE_VMM,true,2048);
    g->field = pglDeviceNewField(g->device,args);
    return g->field ? g.release() : nullptr;
} catch (...) { return nullptr; }

extern "C" void skit_pgl_close(void *ctx) {
    delete static_cast<Guide *>(ctx);
}

extern "C" int32_t skit_pgl_fit(void *ctx, const float *a, size_t count) {
    auto field = static_cast<Guide *>(ctx)->field;
    auto storage = pglNewSampleStorage();
    if (!storage) return 0;
    pglSampleStorageReserve(storage,count,0);
    for (size_t j = 0; j < count; ++j, a += 9) {
        if (a[6] == 0.0f) continue; // Empty pilot slot.
        PGLSampleData s{};
        s.position = {a[0],a[1],a[2]};
        s.direction = pgl_vec3f{a[3],a[4],a[5]};
        s.weight = a[6];
        s.pdf = a[7];
        s.distance = a[8];
        pglSampleStorageAddSample(storage,s);
    }
    if (pglSampleStorageGetSizeSurface(storage) >= 128 && pglSampleStorageValidate(storage))
        pglFieldUpdateSurface(field,storage);
    pglReleaseSampleStorage(storage);
    return pglFieldGetIteration(field) && pglFieldValidate(field);
}

extern "C" int32_t skit_pgl_query(void *ctx, float *a) {
    // Fixed field type. Reinitialize worker-local SDK scratch on every query,
    // avoiding a heap allocation per path. No region survives initialization.
    auto field = static_cast<Guide *>(ctx)->field;
    struct Scratch {
        PGLSurfaceSamplingDistribution dist{};
        ~Scratch() { if (dist) pglReleaseSurfaceSamplingDistribution(dist); }
    };
    thread_local Scratch local;
    if (!local.dist) local.dist = pglFieldNewSurfaceSamplingDistribution(field);
    auto dist = local.dist;
    if (!dist) return 0;
    bool ok = pglFieldInitSurfaceSamplingDistribution(field,dist,{a[0],a[1],a[2]},&a[9]);
    if (ok) {
        if (pglSurfaceSamplingDistributionSupportsApplyCosineProduct(dist))
            pglSurfaceSamplingDistributionApplyCosineProduct(dist,{a[3],a[4],a[5]});
        pgl_vec3f d{a[6],a[7],a[8]};
        a[13] = a[12] != 0.f
            ? pglSurfaceSamplingDistributionSamplePDF(dist,{a[10],a[11]},d)
            : pglSurfaceSamplingDistributionPDF(dist,d);
        a[6] = d.x;
        a[7] = d.y;
        a[8] = d.z;
        ok = a[13] >= 0.f && std::isfinite(a[13]) && std::isfinite(d.x+d.y+d.z);
    }
    pglSurfaceSamplingDistributionClear(dist);
    return ok;
}
