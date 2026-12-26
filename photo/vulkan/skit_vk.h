#ifndef SKIT_VK_H
#define SKIT_VK_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// One serial caller per context. All inputs and outputs are borrowed for the
// duration of a call. software=0 requires a GPU, software=1 requires a CPU ICD.
void *skit_vk_v1_open(uint32_t software);
uint64_t skit_vk_v1_identity(void *context);
void skit_vk_v1_close(void *context);

// Before the first scene upload of a new exposure, discard refit history
// while retaining reusable allocations and static, unmodified structures.
void skit_vk_v1_frame(void *context);

// The mesh is a flat list of xyz vertices and uint32 triangle indices. Counts
// are numbers of scalars, not bytes. The face ID is the triangle's input order.
int32_t skit_vk_v1_scene(void *context, const float *xyz, uint64_t nfloats,
                         const uint32_t *indices, uint64_t nindices);

// One to 65536 rays, each [ox,oy,oz,near,dx,dy,dz,far]. Each result is
// [face bits,t,u,v,Ng.x,Ng.y,Ng.z,0]. UINT32_MAX denotes a miss. occlusion
// selects any-hit (1) or nearest (0). Only the face slot is written for any-hit.
int32_t skit_vk_v1_trace(void *context, const float *rays, float *hits,
                         uint32_t count, uint32_t occlusion);

#ifdef __cplusplus
}
#endif
#endif
