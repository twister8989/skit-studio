// Compare real Vulkan queries against Skit's CPU intersection library.
// cc -std=c11 -O2 checks/vulkan_rays.c -lembree4 -ldl -lm -o check-rays
// LD_LIBRARY_PATH=.:$LD_LIBRARY_PATH ./check-rays --gpu  (or --software)
#include "../photo/embree.c"
#include "../photo/vk_loader.c"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#define LEN(a) (sizeof(a)/sizeof((a)[0]))
#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "%s:%d: %s failed\n", __FILE__, __LINE__, #expr); exit(1); \
} } while (0)

enum { MAX_RAYS = 65536 };
static float rays[8 * (MAX_RAYS + 1)], results[8 * (MAX_RAYS + 2)];
static unsigned tested, hits, misses;

static uint32_t face(const float *result) {
    uint32_t id;
    memcpy(&id, result, sizeof(id)); // IDs use raw bits including 0xffffffff.
    return id;
}

// Compare a bounded visibility probe and all six nearest-hit components.
// Neither backend promises tie-breaking at coincident faces or shared edges.
static void compare(uint64_t vk, uint64_t cpu, uint32_t count) {
    for (unsigned any=0; any<2; ++any) {
        memset(results, 0x5a, sizeof(results));
        float *out=results+8;
        CHECK(skit_rtc_vk_trace(vk,rays,8*count,out,8*count,any)==1);
        for (unsigned j=0; j<8; ++j) {
            CHECK(face(results+j)==0x5a5a5a5au);
            CHECK(face(out+8*count+j)==0x5a5a5a5au);
        }
        for (unsigned i=0; i<count; ++i) {
            const float *r=rays+8*i, *h=out+8*i;
            uint32_t got=face(h);
            ++tested;
            if (any) {
                int blocked=skit_rtc_blocked(cpu,r[0],r[1],r[2],r[4],r[5],r[6],r[7]);
                CHECK((got!=UINT32_MAX)==blocked);
                continue;
            }
            float ref[6];
            uint32_t want=skit_rtc_hit(cpu,r[0],r[1],r[2],r[4],r[5],r[6],ref,LEN(ref));
            if (want!=UINT32_MAX && ref[0]>r[7]) want=UINT32_MAX;
            if (got!=want) {
                fprintf(stderr,"ray %u/%u: face %u, expected %u\n",i,count,got,want);
                exit(1);
            }
            if (got==UINT32_MAX) { ++misses; continue; }
            ++hits;
            for (unsigned j=0; j<6; ++j) {
                float tol=2e-5f*fmaxf(1.0f,fabsf(ref[j]));
                if (!isfinite(h[1+j]) || fabsf(h[1+j]-ref[j])>tol) {
                    fprintf(stderr,"ray %u/%u: component %u is %.9g, expected %.9g\n",
                            i,count,j,h[1+j],ref[j]);
                    exit(1);
                }
            }
        }
    }
}

static void view(uint64_t vk, uint64_t cpu, float camera_x, unsigned count) {
    // Subpixel offsets keep all reference probes away from exact edges.
    for (unsigned i=0; i<count; ++i) {
        float x=((float)(i%257)-88.8f)*0.041f;
        float y=((float)((i*97)%263)-131.6f)*0.021f;
        float ray[]={camera_x,0.21f,5,0.00002f,(x-camera_x)*0.25f,(y-0.21f)*0.25f,-1,
                     i%4==0 ? 3.75f : 1e20f};
        memcpy(rays+8*i,ray,sizeof(ray));
    }
    compare(vk,cpu,count);
}

int main(int argc,char **argv) {
    if (argc!=2 || (strcmp(argv[1],"--software") && strcmp(argv[1],"--gpu"))) {
        fprintf(stderr,"usage: %s --gpu|--software\n",argv[0]);
        return 2;
    }
    uint64_t vk=skit_rtc_vk_open(strcmp(argv[1],"--software")==0);
    if (!vk) {
        fprintf(stderr,"Cannot open Vulkan ray queries for %s\n",argv[1]);
        return 77;
    }
    uint64_t identity=skit_rtc_vk_identity(vk);
    CHECK(identity);
    // A smaller foreground triangle, an opposite winding behind it, and
    // a slanted surface with all three components of the normal nonzero.
    float xyz[]={-3,-2,0, 3,-2,0, 0,3,0,
                 -1,-1,2, 1,-1,2, 0,1,2,
                 3,-1,1, 6,-1,1.5f, 4,2,2};
    uint32_t ix[]={0,2,1, 3,4,5, 6,7,8};
    uint64_t cpu=skit_rtc_animated(xyz,LEN(xyz),ix,LEN(ix));
    CHECK(cpu);
    CHECK(!skit_rtc_vk_trace(vk,rays,8,results,8,0));
    CHECK(skit_rtc_vk_scene(vk,xyz,LEN(xyz),ix,LEN(ix)));
    CHECK(!skit_rtc_vk_trace(vk,rays,0,results,8,0));
    CHECK(!skit_rtc_vk_trace(vk,rays,7,results,8,0));
    CHECK(!skit_rtc_vk_trace(vk,rays,8,results,7,0));
    CHECK(!skit_rtc_vk_trace(vk,rays,LEN(rays),results,LEN(results),0));
    CHECK(!skit_rtc_vk_trace(vk,rays,8,results,8,2));
    CHECK(!skit_rtc_vk_scene(vk,xyz,LEN(xyz)-1,ix,LEN(ix)));
    CHECK(!skit_rtc_vk_scene(vk,xyz,LEN(xyz),ix,LEN(ix)-1));
    const uint32_t invalid[]={0,1,9};
    CHECK(!skit_rtc_vk_scene(vk,xyz,LEN(xyz),invalid,LEN(invalid)));

    const float invalid_xyz[]={0,0,0, 1,NAN,0, 0,1,0};
    CHECK(!skit_rtc_vk_scene(vk,invalid_xyz,LEN(invalid_xyz),ix,3));
    // Layered, clipped, reverse, miss, parallel, nonunit, near threshold,
    // and oblique hits. Malformed requests above must leave the scene valid.
    const float fixed[][8]={
        {0,0,5,.00002f, 0,0,-1,8}, {0,0,5,.00002f, 0,0,-1,2.75f},
        {0,0,-3,.00002f, 0,0,1,8}, {10,0,5,.00002f,0,0,-1,8},
        {0,0,5,.00002f, 1,0,0,8}, {0,0,5,.00002f,.17f,.11f,-2,8},
        {0,0,1.f/65536,.00002f,0,0,-1,1}, {0,0,1.f/32768,.00002f,0,0,-1,1},
        {4.3f,.1f,6,.00002f, 0,0,-1,8}
    };
    memcpy(rays,fixed,sizeof(fixed));
    compare(vk,cpu,1);
    compare(vk,cpu,LEN(fixed));
    const float limits[][8]={
        {0,0,5,3.25f,0,0,-1,8}, // near plane excludes only the first hit
        {0,0,5,4,0,0,-1,3}, {0,0,5,0,0,0,0,8},
        {NAN,0,5,0,0,0,-1,8}, {0,0,5,0,0,0,-1,INFINITY}
    };
    CHECK(skit_rtc_vk_trace(vk,limits[0],8*LEN(limits),results,8*LEN(limits),0));
    CHECK(face(results)==0 && fabsf(results[1]-5)<0.00002f);
    for (unsigned i=1; i<LEN(limits); ++i) CHECK(face(results+8*i)==UINT32_MAX);

    view(vk,cpu,0,MAX_RAYS);
    view(vk,cpu,-2.3f,4099);
    // Cross the periodic full rebuild after seven refits and revisit both poses.
    for (int step=0; step<10; ++step) {
        for (unsigned j=9; j<18; j+=3) xyz[j]+=(step&1) ? -5 : 5;
        CHECK(skit_rtc_refit(cpu,xyz,LEN(xyz)));
        CHECK(skit_rtc_vk_scene(vk,xyz,LEN(xyz),ix,LEN(ix)));
        memcpy(rays,fixed,sizeof(fixed));
        compare(vk,cpu,LEN(fixed));
        if (step<2) view(vk,cpu,0,1025);
    }
    skit_rtc_close(cpu);
    // Reordering faces without resizing the arrays must refresh primitive IDs.
    const uint32_t reordered[]={3,4,5, 0,2,1, 6,7,8};
    cpu=skit_rtc_open(xyz,LEN(xyz),reordered,LEN(reordered));
    CHECK(cpu && skit_rtc_vk_scene(vk,xyz,LEN(xyz),reordered,LEN(reordered)));
    view(vk,cpu,1.5f,257);
    skit_rtc_close(cpu);
    cpu=skit_rtc_open(xyz,9,ix,3);
    CHECK(cpu && skit_rtc_vk_scene(vk,xyz,9,ix,3));
    memcpy(rays,fixed,sizeof(fixed));
    compare(vk,cpu,LEN(fixed));
    skit_rtc_close(cpu);
    CHECK(skit_rtc_vk_identity(vk)==identity);
    skit_rtc_vk_close(vk);
    CHECK(hits && misses);
    printf("%s: %u queries matched Embree (%u nearest hits, %u misses and %u visibility probes).\n",
           argv[1],tested,hits,misses,tested/2);
    return 0;
}
