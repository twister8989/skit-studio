# Vulkan ray queries for [Skit Photo](../README.md)

This optional Linux plugin sends batches of triangle queries to a Vulkan compute shader. Blood supplies world-space geometry and rays and handles animation, sampling, material evaluation and image processing. The regular Blood build does not need Vulkan headers or a shader compiler.

## Build

Use a C11 compiler, Vulkan development headers and loader, and `glslangValidator` with `GL_EXT_ray_query` support. On Debian the relevant packages include `libvulkan-dev` and `glslang-tools`. Run from the repository root after building Skit Photo.

```sh
mkdir -p .blood/vulkan
./photo/vulkan/build.sh .blood/vulkan/libskit_vk.so
export LD_LIBRARY_PATH="$PWD/.blood/vulkan${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
./skit-photo --devices
```

The script compiles [intersect.comp](intersect.comp) to SPIR-V for Vulkan 1.2 and embeds it in the shared object. It accepts `GLSLANG`, `CC`, `CPPFLAGS`, `CFLAGS` and `LDFLAGS` overrides. Only put trusted directories on the loader search path.

The driver must expose a Vulkan 1.2 compute queue, buffer device addresses, `VK_KHR_acceleration_structure`, `VK_KHR_deferred_host_operations` and `VK_KHR_ray_query`. Matching devices can use dedicated traversal units when supported by their driver. A GPU selected for [OIDN](../DEVICES.md) does not imply Vulkan ray-query support.

## Request a device

Set `rayDevice` in the [feature shot](../FEATURE.md) JSON loaded when opening a process. A minimal preset for a scene containing a camera named Lens is

```json
{"feature":true,"camera":"Lens","rayDevice":"vulkan","width":1280,"height":640,"samples":32,"shutterSteps":8,"adaptive":true,"noise":0.034}
```

| Value | Selection |
| --- | --- |
| omitted or `cpu` | Existing Embree renderer. No plugin is loaded during rendering. |
| `vulkan` or `auto` | Prefer discrete, then integrated, then virtual GPUs with the required features. Fall back to CPU on failure. |
| `software` | Explicitly require a CPU Vulkan implementation such as Mesa lavapipe for validation, with Embree fallback. |

Preview, cinema and custom feature exposures can use the plugin. Leave `refit` enabled and `instances` off. Draft uses the rasterizer. Unsupported configurations use CPU tracing. `--devices` shows available ray backends in `rayDevices` and available [denoisers](../DEVICES.md) in `oidn`. The legacy `renderer` and `default` fields describe the CPU default. Device discovery cannot guarantee enough memory to render a particular shot.

Blood generates the same lens samples, adaptive per-pixel budgets and shutter times for both paths. It submits camera rays, diffuse interreflection and ambient occlusion probes, and opaque sun shadows in batches. The CPU retains shading, glossy reflection, water, glass, local-light shadows and secondary visibility. Embree remains available in the same process. A device failure discards the partial exposure, including any prior samples loaded for it, and restarts that frame from the first shutter interval on CPU. Subsequent frames stay on CPU. Earlier successful frame files remain intact.

### Read the receipt

Explicit requests include the actual `rayDevice` and `deviceRays`. Draft returns `off`. A range can report `mixed` after falling back mid-sequence. Zero device rays can indicate a fully reused negative. For traced batches, `devicePrimary` counts camera rays, `deviceShadows` counts sun queries, and the balance of `deviceRays` counts diffuse probes. `deviceUploads` counts mesh submissions, including refits. Existing `paths` and `reusedPaths` count primary samples across both backends. No scene data is included in these receipts.

A `rayFallback` value of `unavailable` means the runtime could not start. Check the library path and driver features. `configuration` indicates an unsupported mode. `geometry` and `dispatch` indicate a failed mesh build or ray submission. The [lighting cache](../REUSE.md) separates CPU and Vulkan entries and fingerprints the shader, driver and device.

## Data flow

- The [ABI](skit_vk.h) takes flat arrays of three floats per vertex and three 32-bit indices per triangle. Face IDs keep their input order. Nearest-hit results include distance, barycentrics and an unnormalized geometric normal. A visibility query can stop at any hit. Interpret the first word as raw unsigned bits, including `0xffffffff` for misses.
- The first upload builds a triangle acceleration structure and a single identity instance in the top-level structure. The plugin retains index and vertex buffers. An identical upload can reuse the existing structures. A topology change replaces them. Moving vertices allow up to seven consecutive refits inside an exposure before a fresh build. An exposure starts with fresh bounds if its first pose moved or the previous structures were refitted.
- Calls are synchronous and serialized within one context. A batch holds 1–65,536 rays. The shader can read and write mapped buffers directly on shared memory. Other memory configurations use contiguous transfers through persistent device-local buffers. A completed fence makes the results safe to consume.
- A visibility result occupies one 32-bit word in the GPU result buffer. At 65,536 rays this is 256 KiB of output. The host scatters those words into the face slots of the ordinary 2 MiB ABI buffer, leaving the unused fields untouched. A nearest-hit batch of the same size still returns 2 MiB. Both operations send 32 bytes per ray to the device. These figures describe payload size, which excludes synchronization and driver overhead.
- Each packed geometry array must fit the device's maximum storage-buffer range. The triangle count must fit the implementation's acceleration-structure limits. Failure returns control to the renderer. There is no universal guarantee of identical rounding or tie-breaking between CPU and Vulkan drivers. Compare representative frames before changing production settings.

## Validate

With Embree 4 available, run the independent probe suite from the repository root using the loader path above.

```sh
cc -std=c11 -O2 checks/vulkan_rays.c -lembree4 -ldl -lm -o .blood/vulkan/check-rays
.blood/vulkan/check-rays --gpu
```

Use `--software` for a CPU Vulkan implementation. Exit 77 means the requested device path did not open. To exercise the separate transfer path on shared memory, build a second plugin and use it for only the test process.

```sh
mkdir -p .blood/staged
CFLAGS=-DSKIT_VK_FORCE_STAGING ./photo/vulkan/build.sh .blood/staged/libskit_vk.so
LD_LIBRARY_PATH="$PWD/.blood/staged:$LD_LIBRARY_PATH" .blood/vulkan/check-rays --software
```

If the Khronos validation layer is installed, run the suite with `VK_INSTANCE_LAYERS=VK_LAYER_KHRONOS_validation` and `VK_LAYER_ENABLES=VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT`. Software execution tests the shader, builds, refits and transfers. Measure hardware performance on a real GPU with fresh exposures and identical shot settings.

### Benchmark the actual renderer

Install Pillow for the CLI checks. Supply a real scene, a matching feature preset and a frame range inside the shot. For example, run the following from the repository root with the plugin on the loader path.

```sh
python3 checks/ray_device.py ./skit-photo --require vulkan
python3 checks/ray_bench.py ./skit-photo movie.skit shot.json --frame 0 --count 3 --runs 2
```

The benchmark uses the shot's custom settings, disables persistent and temporal reuse, fixes the denoiser to CPU and alternates session order. It fails if the requested device falls back or misses fresh primary rays. It reports median times to the first PNG and for later frames, primary and device ray counts, RGB error and PSNR. A null PSNR means zero pixel error. Add `--software` to the benchmark or use `--require software` on the CLI checks to validate with a software driver. Those timings describe CPU emulation only. GPU acceleration depends on scene complexity, transfer cost, hardware and drivers. Test a representative sequence before selecting it for final production.
