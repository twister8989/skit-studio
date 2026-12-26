// Thin ABI for Embree 4. Scene construction, sampling, and shading live in Blood.
#include <embree4/rtcore.h>
#include <stdint.h>
#include <string.h>

static uint64_t rtc_open_mode(const float *xyz, size_t n, const uint32_t *idx, size_t k, int animated, RTCScene parent) {
    if (!n || !k || n%3 || k%3 || k/3 >= UINT32_MAX) return 0;
    for (size_t i=0;i<k;i++) if (idx[i]>=n/3) return 0;
    RTCDevice dev=parent ? rtcGetSceneDevice(parent) : rtcNewDevice(NULL);
    if (!dev) return 0;
    RTCScene scene=rtcNewScene(dev);
    RTCGeometry geo=rtcNewGeometry(dev,RTC_GEOMETRY_TYPE_TRIANGLE);
    if (!scene || !geo) goto fail;
    if (animated) {
        rtcSetSceneFlags(scene, RTC_SCENE_FLAG_DYNAMIC);
        rtcSetSceneBuildQuality(scene, RTC_BUILD_QUALITY_LOW);
        rtcSetGeometryBuildQuality(geo, RTC_BUILD_QUALITY_REFIT);
        rtcSetGeometryUserData(geo, (void *)(uintptr_t)n);
    }
    void *p=rtcSetNewGeometryBuffer(geo, RTC_BUFFER_TYPE_VERTEX,0,RTC_FORMAT_FLOAT3,12,n/3);
    void *i=rtcSetNewGeometryBuffer(geo, RTC_BUFFER_TYPE_INDEX,0,RTC_FORMAT_UINT3,12,k/3);
    if (!p || !i) goto fail;
    memcpy(p,xyz,n*sizeof(float)); memcpy(i,idx,k*sizeof(uint32_t));
    rtcCommitGeometry(geo);
    rtcAttachGeometry(scene,geo);
    rtcCommitScene(scene);
    if (rtcGetDeviceError(dev)!=RTC_ERROR_NONE) goto fail;
    rtcReleaseGeometry(geo);
    rtcReleaseDevice(dev);
    return (uint64_t)(uintptr_t)scene;
fail:
    if (geo) rtcReleaseGeometry(geo);
    if (scene) rtcReleaseScene(scene);
    rtcReleaseDevice(dev);
    return 0;
}
uint64_t skit_rtc_open(const float *xyz, size_t n, const uint32_t *idx, size_t k) {
    return rtc_open_mode(xyz,n,idx,k,0,NULL);
}
uint64_t skit_rtc_animated(const float *xyz, size_t n, const uint32_t *idx, size_t k) {
    return rtc_open_mode(xyz,n,idx,k,1,NULL);
}
// Each rigid prototype has one local-space triangle buffer on the stage's
// device. Blood owns the mesh table, affine transforms and normal conversion.
uint64_t skit_rtc_stage(void) {
    RTCDevice dev=rtcNewDevice(NULL);
    if (!dev) return 0;
    RTCScene scene=rtcNewScene(dev);
    if (scene) {
        rtcSetSceneFlags(scene,RTC_SCENE_FLAG_DYNAMIC);
        rtcSetSceneBuildQuality(scene,RTC_BUILD_QUALITY_MEDIUM);
        if (rtcGetDeviceError(dev)!=RTC_ERROR_NONE) { rtcReleaseScene(scene); scene=NULL; }
    }
    rtcReleaseDevice(dev);
    return (uint64_t)(uintptr_t)scene;
}
uint64_t skit_rtc_prototype(uint64_t stage, const float *xyz, size_t n, const uint32_t *idx, size_t k) {
    return stage ? rtc_open_mode(xyz,n,idx,k,0,(RTCScene)(uintptr_t)stage) : 0;
}
int32_t skit_rtc_attach(uint64_t stage, uint64_t child, uint32_t slot, uint32_t offset, const float *xf, size_t n) {
    if (!stage || !child || n!=12 || slot==RTC_INVALID_GEOMETRY_ID) return 0;
    RTCScene scene=(RTCScene)(uintptr_t)stage;
    RTCDevice dev=rtcGetSceneDevice(scene);
    RTCGeometry g=rtcNewGeometry(dev,RTC_GEOMETRY_TYPE_INSTANCE);
    if (g) {
        rtcSetGeometryInstancedScene(g,(RTCScene)(uintptr_t)child);
        rtcSetGeometryTransform(g,0,RTC_FORMAT_FLOAT3X4_COLUMN_MAJOR,xf);
        rtcSetGeometryUserData(g,(void *)(uintptr_t)offset);
        rtcCommitGeometry(g);
        rtcAttachGeometryByID(scene,g,slot);
        rtcReleaseGeometry(g);
    }
    int ok=g && rtcGetDeviceError(dev)==RTC_ERROR_NONE;
    rtcReleaseDevice(dev);
    return ok;
}
int32_t skit_rtc_shift(uint64_t stage, uint32_t slot, const float *xf, size_t n) {
    if (!stage || n!=12) return 0;
    RTCGeometry g=rtcGetGeometry((RTCScene)(uintptr_t)stage,slot);
    if (!g) return 0;
    rtcSetGeometryTransform(g,0,RTC_FORMAT_FLOAT3X4_COLUMN_MAJOR,xf);
    rtcCommitGeometry(g);
    return 1;
}
int32_t skit_rtc_seal(uint64_t stage) {
    if (!stage) return 0;
    RTCScene scene=(RTCScene)(uintptr_t)stage;
    rtcCommitScene(scene);
    RTCDevice dev=rtcGetSceneDevice(scene);
    int ok=rtcGetDeviceError(dev)==RTC_ERROR_NONE;
    rtcReleaseDevice(dev);
    return ok;
}

// Instance-local face numbers map to Skit's dense per-object face order.
static uint32_t skit_face(RTCScene scene,const struct RTCHit *hit) {
    unsigned slot=hit->instID[0];
    if (slot==RTC_INVALID_GEOMETRY_ID) return hit->primID;
    uintptr_t offset=(uintptr_t)rtcGetGeometryUserDataFromScene(scene,slot);
    return (uint32_t)offset + hit->primID;
}
int32_t skit_rtc_refit(uint64_t id, const float *xyz, size_t n) {
    RTCScene scene=(RTCScene)(uintptr_t)id;
    if (!scene || !n || n%3) return 0;
    // A dynamic scene has exactly one geometry, attached at slot zero.
    RTCGeometry geo=rtcGetGeometry(scene,0);
    if (!geo || (uintptr_t)rtcGetGeometryUserData(geo)!=n) return 0;
    void *p=rtcGetGeometryBufferData(geo,RTC_BUFFER_TYPE_VERTEX,0);
    if (!p) return 0;
    memcpy(p,xyz,n*sizeof(float));
    rtcUpdateGeometryBuffer(geo,RTC_BUFFER_TYPE_VERTEX,0);
    rtcCommitGeometry(geo);
    rtcCommitScene(scene);
    RTCDevice dev=rtcGetSceneDevice(scene);
    int ok=rtcGetDeviceError(dev)==RTC_ERROR_NONE;
    rtcReleaseDevice(dev);
    return ok;
}
void skit_rtc_close(uint64_t scene) { rtcReleaseScene((RTCScene)(uintptr_t)scene); }

uint32_t skit_rtc_hit(uint64_t scene,float x,float y,float z,float a,float b,float c,float *o,size_t n) {
    if (n<6) return RTC_INVALID_GEOMETRY_ID;
    struct RTCRayHit hit={.ray={.org_x=x,.org_y=y,.org_z=z,.tnear=0.00002f,
        .dir_x=a,.dir_y=b,.dir_z=c,.tfar=1e20f,.mask=~0u},.hit={.geomID=RTC_INVALID_GEOMETRY_ID,.instID={RTC_INVALID_GEOMETRY_ID}}};
    rtcIntersect1((RTCScene)(uintptr_t)scene,&hit,NULL);
    if (hit.hit.geomID==RTC_INVALID_GEOMETRY_ID) return RTC_INVALID_GEOMETRY_ID;
    o[0]=hit.ray.tfar; o[1]=hit.hit.u; o[2]=hit.hit.v;
    o[3]=hit.hit.Ng_x; o[4]=hit.hit.Ng_y; o[5]=hit.hit.Ng_z;
    return skit_face((RTCScene)(uintptr_t)scene,&hit.hit);
}
int32_t skit_rtc_blocked(uint64_t scene,float x,float y,float z,float a,float b,float c,float end) {
    struct RTCRay r={.org_x=x,.org_y=y,.org_z=z,.tnear=0.00002f,
        .dir_x=a,.dir_y=b,.dir_z=c,.tfar=end,.mask=~0u};
    rtcOccluded1((RTCScene)(uintptr_t)scene,&r,NULL);
    return r.tfar<0;
}

// Return the nearest candidate blocker up to the lamp. The caller only
// needs its face and range to continue through a dielectric layer.
uint32_t skit_rtc_shadow(uint64_t scene,float x,float y,float z,float a,float b,float c,float end,float *o,size_t n) {
    if (!n || end<=0.00002f) return RTC_INVALID_GEOMETRY_ID;
    struct RTCRayHit hit={.ray={.org_x=x,.org_y=y,.org_z=z,.tnear=0.00002f,
        .dir_x=a,.dir_y=b,.dir_z=c,.tfar=end,.mask=~0u},.hit={.geomID=RTC_INVALID_GEOMETRY_ID,.instID={RTC_INVALID_GEOMETRY_ID}}};
    rtcIntersect1((RTCScene)(uintptr_t)scene,&hit,NULL);
    if (hit.hit.geomID==RTC_INVALID_GEOMETRY_ID || hit.ray.tfar>=end) return RTC_INVALID_GEOMETRY_ID;
    o[0]=hit.ray.tfar;
    return skit_face((RTCScene)(uintptr_t)scene,&hit.hit);
}
