// Optional Vulkan ABI for packed Blood mesh and ray batches. No scene state,
// sampling, material evaluation or image processing crosses this boundary.
#include "skit_vk.h"
#include <vulkan/vulkan.h>
#include <math.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#pragma GCC visibility push(hidden)
#include "intersect.h"
#pragma GCC visibility pop

enum { MAX_RAYS = 65536, RAY_STRIDE = 32, THREADS = 64 };
typedef struct {
    VkBuffer buffer;
    VkDeviceMemory memory;
    VkDeviceSize size;
    VkDeviceAddress address;
    void *map;
    bool local;
} Buffer;

typedef struct {
    VkAccelerationStructureKHR handle;
    Buffer store;
    VkAccelerationStructureGeometryKHR geometry;
    VkAccelerationStructureBuildGeometryInfoKHR build;
    VkAccelerationStructureBuildRangeInfoKHR range;
    VkDeviceSize scratch;
} Structure;

typedef struct {
    // Device-local build inputs. The mapped copies are also a record of the
    // exact topology and world positions last sent to the GPU.
    Buffer xyz, index, xyz_src, index_src;
    Buffer instance, scratch;
    Structure bottom, top;
    unsigned updates;
    bool ready;
} Mesh;

typedef struct {
    VkInstance instance;
    VkPhysicalDeviceMemoryProperties memory;
    VkPhysicalDeviceAccelerationStructurePropertiesKHR limits;
    VkDeviceSize max_storage;
    uint64_t identity;
    VkDevice device;
    VkQueue queue;
    VkCommandPool pool;
    VkCommandBuffer cmd;
    VkFence done;
    VkDescriptorPool descriptors;
    VkDescriptorSetLayout layout;
    VkDescriptorSet set;
    VkPipelineLayout params;
    VkPipeline shader;
    PFN_vkCreateAccelerationStructureKHR create_as;
    PFN_vkDestroyAccelerationStructureKHR destroy_as;
    PFN_vkGetAccelerationStructureBuildSizesKHR sizes;
    PFN_vkGetAccelerationStructureDeviceAddressKHR address;
    PFN_vkCmdBuildAccelerationStructuresKHR build_as;
    Buffer rays, hits, gpu_rays, gpu_hits;
    Mesh mesh;
    bool first, failed;
} Context;

static void release_buffer(Context *v, Buffer b) {
    if (b.map) vkUnmapMemory(v->device,b.memory);
    if (b.buffer) vkDestroyBuffer(v->device,b.buffer,NULL);
    if (b.memory) vkFreeMemory(v->device,b.memory,NULL);
}

static void release_mesh(Context *v) {
    Mesh *m=&v->mesh;
    if (m->top.handle) v->destroy_as(v->device,m->top.handle,NULL);
    if (m->bottom.handle) v->destroy_as(v->device,m->bottom.handle,NULL);
    release_buffer(v,m->top.store);
    release_buffer(v,m->bottom.store);
    release_buffer(v,m->scratch);
    release_buffer(v,m->instance);
    release_buffer(v,m->index);
    release_buffer(v,m->xyz);
    release_buffer(v,m->index_src);
    release_buffer(v,m->xyz_src);
    *m=(Mesh){0};
}

void skit_vk_v1_close(void *context) {
    Context *v=context;
    if (!v) return;
    VkDevice d=v->device;
    if (d) {
        vkDeviceWaitIdle(d);
        if (v->done) vkDestroyFence(d,v->done,NULL);
        if (v->pool) vkDestroyCommandPool(d,v->pool,NULL);
        if (v->shader) vkDestroyPipeline(d,v->shader,NULL);
        if (v->params) vkDestroyPipelineLayout(d,v->params,NULL);
        if (v->descriptors) vkDestroyDescriptorPool(d,v->descriptors,NULL);
        if (v->layout) vkDestroyDescriptorSetLayout(d,v->layout,NULL);
        release_mesh(v);
        release_buffer(v,v->gpu_rays);
        release_buffer(v,v->gpu_hits);
        release_buffer(v,v->rays);
        release_buffer(v,v->hits);
        vkDestroyDevice(d,NULL);
    }
    if (v->instance) vkDestroyInstance(v->instance,NULL);
    free(v);
}

static bool allocate(Context *v,Buffer *b,VkDeviceSize bytes,VkBufferUsageFlags usage,bool host) {
    VkDevice d=v->device;
    b->size=bytes;
    VkBufferCreateInfo desc={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=bytes,.usage=usage,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    if (vkCreateBuffer(d,&desc,NULL,&b->buffer)!=VK_SUCCESS) return false;
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(d,b->buffer,&req);
    VkMemoryPropertyFlags needed=host ?
        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT :
        VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
    uint32_t type=UINT32_MAX;
    for (uint32_t i=0;i<v->memory.memoryTypeCount;++i) {
        VkMemoryPropertyFlags flags=v->memory.memoryTypes[i].propertyFlags;
        if (!(req.memoryTypeBits&(1u<<i)) || (flags&needed)!=needed) continue;
        type=i;
        if (!host || (flags&VK_MEMORY_PROPERTY_HOST_CACHED_BIT)) break;
    }
    if (type==UINT32_MAX) return false;
    b->local=(v->memory.memoryTypes[type].propertyFlags&VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)!=0;
    bool addr=(usage&VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT)!=0;
    VkMemoryAllocateFlagsInfo flags={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO,
        .flags=VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT};
    VkMemoryAllocateInfo info={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .pNext=addr?&flags:NULL,.allocationSize=req.size,.memoryTypeIndex=type};
    if (vkAllocateMemory(d,&info,NULL,&b->memory)!=VK_SUCCESS ||
        vkBindBufferMemory(d,b->buffer,b->memory,0)!=VK_SUCCESS) return false;
    if (host && vkMapMemory(d,b->memory,0,VK_WHOLE_SIZE,0,&b->map)!=VK_SUCCESS) return false;
    if (addr) {
        VkBufferDeviceAddressInfo a={.sType=VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO,.buffer=b->buffer};
        b->address=vkGetBufferDeviceAddress(d,&a);
        if (!b->address) return false;
    }
    return true;
}

// Acceleration builds and queries both use the same compute-capable queue.
// Device creation rejects missing extension names without needing a loader SDK
// newer than Vulkan 1.2 on an end user's machine.
static bool try_device(Context *v,VkPhysicalDevice gpu,VkPhysicalDeviceType type) {
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(gpu,&properties);
    if (properties.apiVersion<VK_API_VERSION_1_2 || properties.deviceType!=type ||
        properties.limits.maxPerStageDescriptorStorageBuffers<4) return false;
    VkFormatProperties formats;
    vkGetPhysicalDeviceFormatProperties(gpu,VK_FORMAT_R32G32B32_SFLOAT,&formats);
    if (!(formats.bufferFeatures&VK_FORMAT_FEATURE_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR)) return false;
    VkPhysicalDeviceRayQueryFeaturesKHR ray={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR};
    VkPhysicalDeviceAccelerationStructureFeaturesKHR accel={
        .sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR,.pNext=&ray};
    VkPhysicalDeviceBufferDeviceAddressFeatures bda={
        .sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES,.pNext=&accel};
    VkPhysicalDeviceFeatures2 features={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,.pNext=&bda};
    vkGetPhysicalDeviceFeatures2(gpu,&features);
    if (!ray.rayQuery || !accel.accelerationStructure || !bda.bufferDeviceAddress) return false;
    uint32_t n=0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,NULL);
    VkQueueFamilyProperties *queues=calloc(n,sizeof *queues);
    if (!queues) return false;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,queues);
    uint32_t family=0;
    while (family<n && !(queues[family].queueFlags&VK_QUEUE_COMPUTE_BIT)) ++family;
    free(queues);
    if (family==n) return false;
    const char *extensions[]={VK_KHR_ACCELERATION_STRUCTURE_EXTENSION_NAME,
        VK_KHR_RAY_QUERY_EXTENSION_NAME,VK_KHR_DEFERRED_HOST_OPERATIONS_EXTENSION_NAME};
    float priority=1.0f;
    VkDeviceQueueCreateInfo q={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family,.queueCount=1,.pQueuePriorities=&priority};
    accel.accelerationStructureCaptureReplay=VK_FALSE;
    accel.accelerationStructureIndirectBuild=VK_FALSE;
    accel.accelerationStructureHostCommands=VK_FALSE;
    accel.descriptorBindingAccelerationStructureUpdateAfterBind=VK_FALSE;
    bda.bufferDeviceAddressCaptureReplay=VK_FALSE;
    bda.bufferDeviceAddressMultiDevice=VK_FALSE;
    VkDeviceCreateInfo create={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.pNext=&bda,
        .queueCreateInfoCount=1,.pQueueCreateInfos=&q,.enabledExtensionCount=3,.ppEnabledExtensionNames=extensions};
    VkDevice device;
    if (vkCreateDevice(gpu,&create,NULL,&device)!=VK_SUCCESS) return false;
    v->device=device;
    vkGetDeviceQueue(device,family,0,&v->queue);
    vkGetPhysicalDeviceMemoryProperties(gpu,&v->memory);
    v->max_storage=properties.limits.maxStorageBufferRange;
    // Include all 32 bits of each ID (some vendors use non-PCI IDs) and
    // the implementation's pipeline cache UUID in the disk-cache key.
    uint64_t tag=properties.vendorID;
    tag=tag*0x100000001b3ull ^ properties.deviceID;
    tag=tag*0x100000001b3ull ^ properties.driverVersion;
    for (unsigned i=0;i<VK_UUID_SIZE;++i)
        tag=tag*0x100000001b3ull ^ properties.pipelineCacheUUID[i];
    // A kernel change can alter intersections even with identical inputs.
    for (size_t i=0;i<sizeof skit_intersection_spv/sizeof(uint32_t);++i)
        tag=tag*0x100000001b3ull ^ skit_intersection_spv[i];
    v->identity=tag?tag:1;
    v->limits.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_PROPERTIES_KHR;
    VkPhysicalDeviceProperties2 props={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2,.pNext=&v->limits};
    vkGetPhysicalDeviceProperties2(gpu,&props);
    VkCommandPoolCreateInfo pool={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT,.queueFamilyIndex=family};
    if (vkCreateCommandPool(device,&pool,NULL,&v->pool)!=VK_SUCCESS) {
        vkDestroyDevice(device,NULL);
        v->device=VK_NULL_HANDLE;
        return false;
    }
    return true;
}

static bool choose_device(Context *v,bool software) {
    VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="Skit Photo",
        .apiVersion=VK_API_VERSION_1_2};
    VkInstanceCreateInfo ci={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&app};
    if (vkCreateInstance(&ci,NULL,&v->instance)!=VK_SUCCESS) return false;
    uint32_t n=0;
    if (vkEnumeratePhysicalDevices(v->instance,&n,NULL)!=VK_SUCCESS || !n) return false;
    VkPhysicalDevice *gpus=calloc(n,sizeof *gpus);
    if (!gpus) return false;
    VkPhysicalDeviceType kinds[]={VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU,VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU,
        VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU,VK_PHYSICAL_DEVICE_TYPE_CPU};
    if (vkEnumeratePhysicalDevices(v->instance,&n,gpus)==VK_SUCCESS) {
        for (int k=software?3:0;k<(software?4:3) && !v->device;++k) {
            for (uint32_t i=0;i<n;++i) if (try_device(v,gpus[i],kinds[k])) break;
        }
    }
    free(gpus);
    if (!v->device) return false;
#define LOAD(field,name) do { \
    v->field=(PFN_vk##name)vkGetDeviceProcAddr(v->device,"vk" #name); \
    if (!v->field) return false; \
} while (0)
    LOAD(create_as,CreateAccelerationStructureKHR);
    LOAD(destroy_as,DestroyAccelerationStructureKHR);
    LOAD(sizes,GetAccelerationStructureBuildSizesKHR);
    LOAD(address,GetAccelerationStructureDeviceAddressKHR);
    LOAD(build_as,CmdBuildAccelerationStructuresKHR);
#undef LOAD
    return true;
}

typedef struct { uint32_t count,occlusion; } Batch;
static bool init_pipeline(Context *v) {
    VkDevice d=v->device;
    VkCommandBufferAllocateInfo cb={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=v->pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
    VkFenceCreateInfo f={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    if (vkAllocateCommandBuffers(d,&cb,&v->cmd)!=VK_SUCCESS ||
        vkCreateFence(d,&f,NULL,&v->done)!=VK_SUCCESS) return false;
    VkDescriptorSetLayoutBinding bindings[5];
    for (int i=0;i<5;++i) bindings[i]=(VkDescriptorSetLayoutBinding){.binding=i,
        .descriptorType=i?VK_DESCRIPTOR_TYPE_STORAGE_BUFFER:VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR,
        .descriptorCount=1,.stageFlags=VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo dl={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount=5,.pBindings=bindings};
    if (vkCreateDescriptorSetLayout(d,&dl,NULL,&v->layout)!=VK_SUCCESS) return false;
    VkDescriptorPoolSize sizes[]={{VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR,1},
        {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,4}};
    VkDescriptorPoolCreateInfo dp={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets=1,.poolSizeCount=2,.pPoolSizes=sizes};
    if (vkCreateDescriptorPool(d,&dp,NULL,&v->descriptors)!=VK_SUCCESS) return false;
    VkDescriptorSetAllocateInfo ds={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool=v->descriptors,.descriptorSetCount=1,.pSetLayouts=&v->layout};
    if (vkAllocateDescriptorSets(d,&ds,&v->set)!=VK_SUCCESS) return false;
    VkPushConstantRange args={.stageFlags=VK_SHADER_STAGE_COMPUTE_BIT,.size=sizeof(Batch)};
    VkPipelineLayoutCreateInfo pl={.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount=1,.pSetLayouts=&v->layout,.pushConstantRangeCount=1,.pPushConstantRanges=&args};
    if (vkCreatePipelineLayout(d,&pl,NULL,&v->params)!=VK_SUCCESS) return false;
    VkShaderModuleCreateInfo sm={.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize=sizeof skit_intersection_spv,.pCode=skit_intersection_spv};
    VkShaderModule module;
    if (vkCreateShaderModule(d,&sm,NULL,&module)!=VK_SUCCESS) return false;
    VkComputePipelineCreateInfo cp={.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
        .stage=VK_SHADER_STAGE_COMPUTE_BIT,.module=module,.pName="main"},.layout=v->params};
    VkResult status=vkCreateComputePipelines(d,VK_NULL_HANDLE,1,&cp,NULL,&v->shader);
    vkDestroyShaderModule(d,module,NULL);
    VkDeviceSize bytes=MAX_RAYS*RAY_STRIDE;
    VkBufferUsageFlags ssbo=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    if (status!=VK_SUCCESS ||
        !allocate(v,&v->rays,bytes,ssbo|VK_BUFFER_USAGE_TRANSFER_SRC_BIT,true) ||
        !allocate(v,&v->hits,bytes,ssbo|VK_BUFFER_USAGE_TRANSFER_DST_BIT,true)) return false;
    // On shared memory, dispatch from the mapped buffers directly. Otherwise
    // stage contiguous transfers so traversal does not issue PCIe reads.
#ifndef SKIT_VK_FORCE_STAGING
    if (v->rays.local && v->hits.local) return true;
#endif
    return allocate(v,&v->gpu_rays,bytes,ssbo|VK_BUFFER_USAGE_TRANSFER_DST_BIT,false) &&
        allocate(v,&v->gpu_hits,bytes,ssbo|VK_BUFFER_USAGE_TRANSFER_SRC_BIT,false);
}

void *skit_vk_v1_open(uint32_t software) {
    if (software>1) return NULL;
    Context *v=calloc(1,sizeof *v);
    if (!v) return NULL;
    if (choose_device(v,software) && init_pipeline(v)) return v;
    skit_vk_v1_close(v);
    return NULL;
}

uint64_t skit_vk_v1_identity(void *context) {
    const Context *v=context;
    return v?v->identity:0;
}

void skit_vk_v1_frame(void *context) {
    Context *v=context;
    if (v) v->first=true;
}

static bool begin(Context *v) {
    VkCommandBufferBeginInfo info={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    return vkResetCommandBuffer(v->cmd,0)==VK_SUCCESS &&
        vkBeginCommandBuffer(v->cmd,&info)==VK_SUCCESS;
}

static bool submit(Context *v) {
    VkSubmitInfo info={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&v->cmd};
    return vkEndCommandBuffer(v->cmd)==VK_SUCCESS &&
        vkResetFences(v->device,1,&v->done)==VK_SUCCESS &&
        vkQueueSubmit(v->queue,1,&info,v->done)==VK_SUCCESS &&
        vkWaitForFences(v->device,1,&v->done,VK_TRUE,UINT64_MAX)==VK_SUCCESS;
}

static void barrier(Context *v,VkPipelineStageFlags src,VkAccessFlags write,
                    VkPipelineStageFlags dst,VkAccessFlags read) {
    VkMemoryBarrier dep={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,.srcAccessMask=write,.dstAccessMask=read};
    vkCmdPipelineBarrier(v->cmd,src,dst,0,1,&dep,0,NULL,0,NULL);
}

static bool structure(Context *v,Structure *s,VkAccelerationStructureTypeKHR type,uint32_t count) {
    s->build=(VkAccelerationStructureBuildGeometryInfoKHR){
        .sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR,
        .type=type,.geometryCount=1,.pGeometries=&s->geometry,
        .mode=VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR,
        .flags=VK_BUILD_ACCELERATION_STRUCTURE_ALLOW_UPDATE_BIT_KHR |
               VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR};
    VkAccelerationStructureBuildSizesInfoKHR sizes={
        .sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    v->sizes(v->device,VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR,&s->build,&count,&sizes);
    s->scratch=sizes.buildScratchSize>sizes.updateScratchSize?sizes.buildScratchSize:sizes.updateScratchSize;
    if (!allocate(v,&s->store,sizes.accelerationStructureSize,
                  VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR|
                  VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT,false)) return false;
    VkAccelerationStructureCreateInfoKHR create={.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_CREATE_INFO_KHR,
        .buffer=s->store.buffer,.size=s->store.size,.type=type};
    if (v->create_as(v->device,&create,NULL,&s->handle)!=VK_SUCCESS) return false;
    s->build.dstAccelerationStructure=s->handle;
    s->range.primitiveCount=count;
    return true;
}

static void bind_scene(Context *v) {
    VkWriteDescriptorSetAccelerationStructureKHR accel={
        .sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET_ACCELERATION_STRUCTURE_KHR,
        .accelerationStructureCount=1,.pAccelerationStructures=&v->mesh.top.handle};
    Buffer *storage[]={v->gpu_rays.buffer?&v->gpu_rays:&v->rays,
        v->gpu_hits.buffer?&v->gpu_hits:&v->hits,&v->mesh.xyz,&v->mesh.index};
    VkDescriptorBufferInfo info[4];
    VkWriteDescriptorSet writes[5];
    writes[0]=(VkWriteDescriptorSet){.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,.dstSet=v->set,
        .pNext=&accel,.descriptorCount=1,.descriptorType=VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR};
    for (int i=0;i<4;++i) {
        info[i]=(VkDescriptorBufferInfo){.buffer=storage[i]->buffer,.range=storage[i]->size};
        writes[i+1]=(VkWriteDescriptorSet){.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,.dstSet=v->set,
            .dstBinding=i+1,.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,.descriptorCount=1,
            .pBufferInfo=&info[i]};
    }
    vkUpdateDescriptorSets(v->device,5,writes,0,NULL);
}

static bool prepare(Context *v,uint32_t n,uint32_t k) {
    Mesh *m=&v->mesh;
    VkBufferUsageFlags input=VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR|
        VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
    VkBufferUsageFlags packed=input|VK_BUFFER_USAGE_TRANSFER_DST_BIT|VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    if (!allocate(v,&m->xyz_src,4ULL*n,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,true) ||
        !allocate(v,&m->index_src,4ULL*k,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,true) ||
        !allocate(v,&m->xyz,4ULL*n,packed,false) ||
        !allocate(v,&m->index,4ULL*k,packed,false) ||
        !allocate(v,&m->instance,sizeof(VkAccelerationStructureInstanceKHR),input,true)) return false;
    m->bottom.geometry=(VkAccelerationStructureGeometryKHR){
        .sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR,
        .geometryType=VK_GEOMETRY_TYPE_TRIANGLES_KHR,.flags=VK_GEOMETRY_OPAQUE_BIT_KHR,
        .geometry.triangles={.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR,
            .vertexFormat=VK_FORMAT_R32G32B32_SFLOAT,.vertexData.deviceAddress=m->xyz.address,
            .vertexStride=12,.maxVertex=n/3-1,.indexType=VK_INDEX_TYPE_UINT32,
            .indexData.deviceAddress=m->index.address}};
    if (!structure(v,&m->bottom,VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR,k/3)) return false;
    VkAccelerationStructureDeviceAddressInfoKHR addr={
        .sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_DEVICE_ADDRESS_INFO_KHR,
        .accelerationStructure=m->bottom.handle};
    VkAccelerationStructureInstanceKHR instance={
        .transform.matrix={{1,0,0,0},{0,1,0,0},{0,0,1,0}},
        .mask=0xff,.flags=VK_GEOMETRY_INSTANCE_TRIANGLE_FACING_CULL_DISABLE_BIT_KHR,
        .accelerationStructureReference=v->address(v->device,&addr)};
    if (!instance.accelerationStructureReference) return false;
    memcpy(m->instance.map,&instance,sizeof instance);
    m->top.geometry=(VkAccelerationStructureGeometryKHR){
        .sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR,
        .geometryType=VK_GEOMETRY_TYPE_INSTANCES_KHR,
        .geometry.instances={.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR,
            .data.deviceAddress=m->instance.address}};
    if (!structure(v,&m->top,VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR,1)) return false;
    VkDeviceSize size=m->bottom.scratch>m->top.scratch?m->bottom.scratch:m->top.scratch;
    VkDeviceSize mask=v->limits.minAccelerationStructureScratchOffsetAlignment-1;
    if (size>UINT64_MAX-mask || !allocate(v,&m->scratch,size+mask,
            VK_BUFFER_USAGE_STORAGE_BUFFER_BIT|VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT,false)) return false;
    VkDeviceAddress aligned=(m->scratch.address+mask)&~mask;
    m->bottom.build.scratchData.deviceAddress=aligned;
    m->top.build.scratchData.deviceAddress=aligned;
    bind_scene(v);
    return true;
}

static void build(Context *v,Structure *s,bool update) {
    VkAccelerationStructureBuildGeometryInfoKHR info=s->build;
    if (update) {
        info.srcAccelerationStructure=s->handle;
        info.mode=VK_BUILD_ACCELERATION_STRUCTURE_MODE_UPDATE_KHR;
    }
    const VkAccelerationStructureBuildRangeInfoKHR *range=&s->range;
    v->build_as(v->cmd,1,&info,&range);
}

static void copy(Context *v,Buffer from,Buffer to,VkDeviceSize bytes) {
    VkBufferCopy region={.size=bytes};
    vkCmdCopyBuffer(v->cmd,from.buffer,to.buffer,1,&region);
}

static bool upload(Context *v,const float *xyz,uint32_t n,const uint32_t *indices,uint32_t k) {
    Mesh *m=&v->mesh;
    bool same=m->ready && m->xyz.size==4ULL*n && m->index.size==4ULL*k &&
        !memcmp(m->index_src.map,indices,m->index.size);
    bool first=v->first;
    v->first=false;
    bool moved=!same || memcmp(m->xyz_src.map,xyz,m->xyz.size)!=0;
    // A seek cannot inherit a refitted tree. Keep static geometry when
    // its existing acceleration structures were built at this exact pose.
    if (!moved && !(first && m->updates)) return true;
    if (!same) {
        release_mesh(v);
        if (!prepare(v,n,k)) return false;
        memcpy(m->index_src.map,indices,m->index.size);
    }
    if (moved) memcpy(m->xyz_src.map,xyz,m->xyz.size);
    if (!begin(v)) return false;
    if (!same) copy(v,m->index_src,m->index,m->index.size);
    if (moved) copy(v,m->xyz_src,m->xyz,m->xyz.size);
    const VkPipelineStageFlags as=VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR;
    const VkAccessFlags read=VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR;
    const VkAccessFlags write=VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR;
    if (moved) barrier(v,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT,
            as|VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_ACCESS_SHADER_READ_BIT|read);
    // Periodic rebuilds bound degradation on large moves. Both levels must
    // see new bounds and the shared build scratch must not overlap in time.
    bool update=same && !first && m->updates<7;
    build(v,&m->bottom,update);
    barrier(v,as,read|write,as,read|write);
    build(v,&m->top,update);
    barrier(v,as,write,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT|as,read|write);
    if (!submit(v)) return false;
    m->updates=update?m->updates+1:0;
    m->ready=true;
    return true;
}

int32_t skit_vk_v1_scene(void *context,const float *xyz,uint64_t n,const uint32_t *indices,uint64_t k) {
    Context *v=context;
    if (!v || v->failed || !xyz || !indices || n<9 || k<3 || n%3 || k%3 ||
        n>v->max_storage/4 || k>v->max_storage/4 || k/3>v->limits.maxPrimitiveCount) return 0;
    for (uint64_t i=0;i<k;++i) if (indices[i]>=n/3) return 0;
    for (uint64_t i=0;i<n;++i) if (!isfinite(xyz[i])) return 0;
    if (upload(v,xyz,(uint32_t)n,indices,(uint32_t)k)) return 1;
    v->failed=true;
    return 0;
}

static bool dispatch(Context *v,Batch batch) {
    if (!begin(v)) return false;
    VkDeviceSize bytes=batch.count*RAY_STRIDE;
    if (v->gpu_rays.buffer) {
        copy(v,v->rays,v->gpu_rays,bytes);
        barrier(v,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT,
                VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_ACCESS_SHADER_READ_BIT);
    }
    vkCmdBindPipeline(v->cmd,VK_PIPELINE_BIND_POINT_COMPUTE,v->shader);
    vkCmdBindDescriptorSets(v->cmd,VK_PIPELINE_BIND_POINT_COMPUTE,v->params,0,1,&v->set,0,NULL);
    vkCmdPushConstants(v->cmd,v->params,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof batch,&batch);
    vkCmdDispatch(v->cmd,(batch.count+THREADS-1)/THREADS,1,1);
    if (v->gpu_hits.buffer) {
        barrier(v,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_ACCESS_SHADER_WRITE_BIT,
                VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_READ_BIT);
        copy(v,v->gpu_hits,v->hits,batch.occlusion?batch.count*sizeof(uint32_t):bytes);
        barrier(v,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT,
                VK_PIPELINE_STAGE_HOST_BIT,VK_ACCESS_HOST_READ_BIT);
    } else {
        barrier(v,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_ACCESS_SHADER_WRITE_BIT,
                VK_PIPELINE_STAGE_HOST_BIT,VK_ACCESS_HOST_READ_BIT);
    }
    return submit(v);
}

int32_t skit_vk_v1_trace(void *context,const float *rays,float *hits,uint32_t count,uint32_t occlusion) {
    Context *v=context;
    if (!v || v->failed || !v->mesh.ready || !rays || !hits || !count || count>MAX_RAYS || occlusion>1)
        return 0;
    memcpy(v->rays.map,rays,count*RAY_STRIDE);
    if (!dispatch(v,(Batch){count,occlusion})) {
        v->failed=true;
        return 0;
    }
    if (occlusion) {
        // Expand only the face slots which the caller consumes. A byte copy
        // preserves the UINT32_MAX miss sentinel without float conversion.
        const unsigned char *faces=v->hits.map;
        for (uint32_t i=0;i<count;++i)
            memcpy(hits+8*i,faces+sizeof(uint32_t)*i,sizeof(uint32_t));
    } else {
        memcpy(hits,v->hits.map,count*RAY_STRIDE);
    }
    return 1;
}
