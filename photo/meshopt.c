// Optional meshoptimizer ABI. Blood owns the buffers and sets both budgets.
#include <dlfcn.h>
#include <stddef.h>
#include <stdint.h>

uint64_t skit_simplify(const float *xyz, size_t n, const uint32_t *ix, size_t count,
                       uint64_t target, float error, uint32_t *out, size_t cap) {
    if (!n || n % 3 || !count || count % 3 || cap < count || target > count ||
        !(error > 0 && error <= 1)) return 0;
    for (size_t i = 0; i < count; ++i)
        if (ix[i] >= n / 3) return 0;
    void *lib = dlopen("libmeshoptimizer.so.2d", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return 0;
    typedef size_t (*Simplify)(uint32_t *, const uint32_t *, size_t, const float *,
                               size_t, size_t, size_t, float, unsigned int, float *);
    Simplify simplify = (Simplify)dlsym(lib, "meshopt_simplify");
    size_t result = simplify ? simplify(out, ix, count, xyz, n/3, 3*sizeof(float),
                                         target, error, 0, NULL) : 0;
    dlclose(lib);
    return result <= count && result % 3 == 0 ? result : 0;
}
