# Skit Photo

An optional CPU path tracer for stills and a [shutter-sampled renderer for animation](FEATURE.md) on Linux. In still mode, it reads Skit's own document, evaluates the scene at one time and uses the same meshes and camera as `look`. The Blood renderer talks to Embree 4 through a small C ray intersection interface. Neither this build nor its libraries are needed by the agent server or browser.

The feature renderer supports [optional Vulkan ray tracing](vulkan/README.md). For iteration, see [lighting reuse and automatic quality](REUSE.md), [geometry reuse and instancing](INSTANCES.md), [denoiser devices](DEVICES.md) and [experimental shutter sampling](SAMPLING.md).

## Build and run

Use the repository's Blood 0.0.20 toolchain with Clang 20. Install the Embree 4 development headers and library (for example Debian 13's `libembree-dev`). For the neural denoiser, make the Open Image Denoise 2 CPU runtime visible to the dynamic loader. Without it the renderer uses a two-pass guide filter.

From the repository root run

```sh
blood pkg fetch
blood test photo
blood build photo.main --release -o skit-photo
printf '%s\n' '{"camera":"three_quarter","width":640,"height":440,"samples":8}' > still.json
./skit-photo examples/robot-1.skit still.json still.png preview
```

The renderer writes one opaque sRGB PNG. It reports the resolved size, sample count, elapsed render time and file size on stdout. For a quick check use 4–8 samples and a small image. For a finished indoor still start at 32–64 samples and 8–10 interactions.

For realistic outdoor light and reflections, see [HDR lighting with local panoramas](HDRI.md).

## Three modes

Choose one mode as the last argument, set `quality` in the shot file or request all three. A positional mode takes priority. A one-shot CLI export defaults to Cinema. A review in a session or the Photo MCP tool defaults to Preview unless the request sets a mode. The main editing server uses Draft for `look` and `apply.look` unless you pass `draft:false`. For the original unrestricted sample count and depth, pass `custom` to the CLI.

```sh
./skit-photo examples/robot-1.skit still.json check.png draft
./skit-photo examples/robot-1.skit still.json light.png preview
./skit-photo examples/robot-1.skit still.json final.png cinema
./skit-photo examples/robot-1.skit still.json --compare view
```

| Mode | Longest side | Work per pixel | Use |
|---|---:|---|---|
| Draft | 640 px | One raster sample | Check framing and placement using the document's preview lighting and colours. |
| Preview | 800 px | Four paths | Check materials, shadows, reflections, refraction and depth of field. |
| Cinema | 1600 px | 16 to the sample budget, default budget 48 | Finish at the requested size. The budget is at least 32. |

The caps preserve the aspect ratio and never upscale. Set `width` and `height` for the final camera, since a shot with no dimensions defaults to 640 × 400. Use `"fullSize":true` for the same dimensions in all three modes. Both traced presets use the same `depth`, default 9. Draft skips the tracing structures, textures and photographic finish, so the appearance of lamps can differ from the shot overrides.

`--compare view` writes `view-draft.png`, `view-preview.png` and `view-cinema.png` in order. Each line of stdout is a small JSON receipt with the actual dimensions, sample and reuse counts per pixel, render time in milliseconds and file size. Render time starts after scene loading. The first traced frame also includes acceleration structure setup. PNG output replaces the destination atomically.

Cinema checks the estimated standard error of compressed luminance every eight paths after the first 16. A pixel that passes stops early. The receipt's `samples` is the budget, `paths` is the total actually traced including reuse. Divide paths by width × height for the mean. The heuristic can miss rare highlights. Lower `noise` (default 0.045, maximum 0.1) for more work, or set `"adaptive":false` for a fixed count. Custom uses a fixed count unless explicitly enabled. Preview collects statistics for a later refinement.

### Keep the snapshot loaded

For shell clients use `./skit-photo examples/robot-1.skit still.json --session`. Read the ready line, then write one JSON object per line on stdin. Each request returns one JSON line. A bad request returns an error and the loop continues. Start a new process after editing geometry, lighting, materials or lens settings. For MCP clients, launch the same command with `--mcp` in place of `--session`. The single `render` tool takes the same fields. Choose an accessible output folder on the server.

```jsonl
{"quality":"draft","output":"layout.png"}
{"camera":"Cam","fullSize":true,"output":"proof.png"}
{"quality":"cinema","camera":"Cam","output":"print.png"}
```

Omit `camera` to use the saved shot. In a single process Skit caches meshes and lazily builds the ray tracing scene once. It retains one raw floating-point accumulation with per-pixel random state. A subsequent request with identical camera, lens, dimensions and at least as many samples resumes that accumulation. The receipt reports the prior per-pixel budget as `reused` and the number of paths carried forward as `reusedPaths`. A smaller preview of a larger final frame needs a new accumulation. Draft never alters the last traced accumulation. Identical repeated requests can reuse every sample, while still developing and writing the PNG.

### Adjust a traced image

In a session or via MCP, each Preview or Cinema request can override `exposure`, `bloom` and `grain` with finite nonnegative numbers. Omitted fields use the original shot. Use the same framing, resolution and quality to develop a new print without tracing or denoising again.

```jsonl
{"quality":"cinema","output":"first.png"}
{"quality":"cinema","output":"brighter.png","exposure":1.4,"grain":0.001}
{"quality":"cinema","output":"soft.png","bloom":0.08}
```

The session retains one clean linear RGB image (12 bytes per pixel) alongside the accumulation. Additional sampling or a new traced view invalidates that image. The one-shot CLI skips this cache. Check that `reusedPaths` equals `paths` for an edit that only redevelops the frame.

### Review several cameras together

For a review in a session or the Photo MCP tool, pass 1–16 names in `cameras` and a numbered output pattern. This sends one request and returns one compact receipt. Files are numbered from 1 in input order. Skit checks every camera before rendering. An I/O failure can still leave earlier images on disk.

```json
{"cameras":["front","three_quarter"],"output":"view-{n}.png"}
```

The views run in order using the same meshes, Embree scene and parallel pixel workers. Open Image Denoise can reuse its device and filter between frames. Only the last view retains samples for refinement.

### Pack repeated finishes

```sh
printf '%s\n' '{"materials":{"Eye L":{"rough":0.2},"Eye R":{"rough":0.2}}}' > eyes.json
./skit-photo examples/robot-1.skit eyes.json --pack packed.json
./skit-photo examples/robot-1.skit packed.json proof.png preview
```

Packing stores each distinct material override once in `styles` and assigns it to an array of object IDs in the corresponding `members` entry. Keep the packed shot with its scene. Renames preserve IDs. Repack after changing IDs, rebuilding the scene or deleting referenced objects. Both formats work in every mode. Sending the path saves more traffic than copying the JSON into each client request.

### Test and measure

```sh
python3 checks/photo_cli.py ./skit-photo
python3 checks/photo_perf.py examples/robot-1.skit still.json --exe ./skit-photo --out comparison
python3 checks/photo_pair.py examples/robot-1.skit still.json front three_quarter --out pair
# Optional comparison with a previous build saved as ./old-photo
python3 checks/photo_compare.py examples/robot-1.skit still.json --before ./old-photo --after ./skit-photo --out trials
```

The preset harness expects a preset shot without `fullSize`. It times separate processes from launch through PNG write and exit. It runs Draft and Preview three times each, reporting the median, and Cinema once. It repeats at the Preview size and verifies that session outputs match fresh renders byte for byte. Run it in the working directory used for the shot's assets.

The two-build comparison alternates fresh processes three times per preset. It requires a new output folder and keeps every PNG. A changed size, sample budget, path count, depth or PNG fails the comparison. Use the same libraries and hardware on both sides.

The pair harness accepts two camera names and a new directory. It rotates the order of sequential processes, concurrent processes and a single multi-camera call. It verifies each PNG against the first run and records pair wall times including initialization, plus the total MCP tool request and reply bytes excluding initialization. It runs three trials per method by default.

For optional image measurements, install NumPy and Pillow in a Python environment. Add the [NVIDIA FLIP](https://github.com/NVlabs/flip) package `flip-evaluator==1.7` to use `--flip`. No measurement dependencies are needed to render. Use a fixed-count reference from the same camera with `"adaptive":false`, or compare against the matched Cinema output from the preset harness.

```sh
python3 checks/photo_quality.py comparison/control-Cinema.png comparison/control-Preview.png comparison/control-Draft.png --flip
```

The script requires equal-sized, opaque PNGs. It reports mean absolute and root mean squared channel differences, signed bias and the 95th percentile absolute difference on the 8-bit sRGB scale. Mean LDR-FLIP estimates visible differences at 67 pixels per degree. Smaller values mean closer agreement with the reference. A render sharing samples with the reference can score better than an independent one.

## Shot settings

Camera, size and time use Skit's normal framing controls. Use a named camera, a fitted view or a camera object. The longest side is capped at 1600 pixels. This example places a soft downlight 2.4 metres above the scene origin.

```json
{
  "camera": {"from": [2,1.5,4], "look_at": [0,1,0], "fov": 48},
  "width": 1200, "height": 800, "time": 0,
  "samples": 32, "depth": 8,
  "distance": 4.5, "aperture": 0.003,
  "sun": 0, "environment": 0.2,
  "lights": [
    {"x": 0, "y": 2.4, "z": 0, "down": 1, "radius": 0.12, "power": 2, "color": "#fff4e7"}
  ],
  "materials": {
    "Oak plank": {"kind": "oak", "color": "#967c63", "rough": 0.3},
    "Tap": {"kind": "brushed", "metal": 0.96, "rough": 0.22},
    "Vase": {"ior": 1.5, "color": "#e4fcff"},
    "Lamp lens": {"emission": 20, "fixture": true}
  },
  "exposure": 1.2, "denoise": true, "bloom": 0.04, "grain": 0.0025
}
```

- `samples` counts paths per pixel (1–4096). `depth` is the maximum number of surface interactions per path (1–32). Seeds are stable per pixel regardless of how workers divide the image.
- `distance` sets the focal plane along the camera axis. `aperture` is the lens radius in metres. Zero gives a pinhole camera.
- `sun` scales the document sun. `environment` scales the document sky and defaults to its fill. An explicit `lights` array replaces the document's local lamps and accepts up to 64 lights. The power is a relative intensity with inverse square falloff. Radius is in metres. With `down` at 1, a horizontal disk shines down. At 0 the source radiates in all directions. Keep source points outside occluding geometry.
- `materials` overrides exact object names for this render only. Unspecified properties inherit the scene's colours, metalness, roughness and glow. Set `fixture` when an emissive mesh is backed by an explicit light, so it does not also act as a second emitter.
- Surface presets include `oak`, `wood`, `stone`, `brushed`, `tile`, `plaster`, `paint`, `linen`, `leather`, `fruit` and `food`. Grain and microtexture use world coordinates in metres. An optional `assets` directory relative to the working directory can supply `oak.rgba`, a 1024-square texture packed as four bytes per texel (luminance, roughness, tangent normal X and Y). Missing or incorrectly sized maps fall back to procedural grain.
- An `ior` from 1 to 4 selects smooth glass. Its colour specifies the tint transmitted through five centimetres. Use closed, non-overlapping solids. Refraction uses a single active medium and shadow transmission uses a straight-line approximation.
- Exposure is a linear multiplier. Denoising uses albedo and normal guides. Bloom spreads highlights before an AgX-inspired tone curve, followed by subtle monochrome grain.

## Scope

This is an offline beauty pass for explicit geometry. Model the floor with a mesh if it needs to catch shadows. Editor helpers, the preview ground, labels, outlines and contact sheets are omitted. This first version bounds high-energy samples to limit fireflies, uses a sky gradient or an HDRI and soft lights, and handles a single refractive medium at a time. It does not simulate volumes or focused caustics. Changes to a shot file do not change the source document.

### Directional highlights and cloth

Set `anisotropy` and `sheen` separately from 0 through 1 on any opaque finish. Brushed uses 0.4 anisotropy and linen uses 0.3 sheen. Set them to zero to restore the original response. Anisotropic GGX follows the procedural world-space brush direction. The neutral Charlie sheen has a fixed roughness of √0.5. See the Khronos references on [anisotropy](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Khronos/KHR_materials_anisotropy) and [sheen](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Khronos/KHR_materials_sheen).

### Optional path guiding

On Linux x86-64 with AVX2 and FMA, build [Intel Open PGL 0.7.1](https://github.com/OpenPathGuidingLibrary/openpgl/releases/tag/v0.7.1) with its AVX2 CPU backend, shared library and default sample format. The separate bridge needs a C++17 compiler and a writable local installation prefix. The usual Photo build needs neither the Open PGL SDK nor the bridge.

```sh
# After installing Open PGL into $HOME/.local/openpgl, from the Skit root
prefix="$HOME/.local/openpgl"
sh photo/build-guide.sh "$prefix"
export LD_LIBRARY_PATH="$prefix/lib:$prefix/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
blood test photo
```

Set `"guiding": true` in the shot file to try guided indirect lighting. Photo learns incident light from up to 65,536 independent pilot paths and mixes Open PGL with cosine sampling at the first diffuse camera hit. An unchanged traced view reuses the frozen field as samples accumulate. Changing camera, lens or resolution starts fresh. The field and its samples live in memory only. The receipt reports `"guided": true` when the field was fitted. Draft, paths of depth one, missing libraries and too few useful samples fall back to ordinary rendering.

Guiding adds training and per-ray costs. Test at the intended sample count and compare noise in indirectly lit areas before enabling it for a job. It is off by default.

### Optional draft mesh reduction

For dense shots, install [meshoptimizer](https://github.com/zeux/meshoptimizer) 0.22 (Debian 13 `libmeshoptimizer2d`, runtime `libmeshoptimizer.so.2d`) and set `"draftError":1` in the **shot file**. The value is a target screen-space error in pixels at draft resolution. Start at 0.5–1 and check silhouettes and shadows. Values from 0 to 16 are accepted. The default 0 bypasses reduction. A missing library leaves geometry unchanged.

The renderer considers meshes with at least 512 triangles. It estimates the allowed error from camera distance, field of view and object scale. The closest or most enlarged visible instance limits simplification for a shared mesh. Meshes used by visible skins stay intact. A session caches one simplified version per source mesh and reuses it while the error budget stays in the same range. The draft receipt includes `trianglesSaved` when the triangle count falls, counted once per visible instance. Preview and Cinema always use the original geometry.

### Finishes for generated objects

Use a shot's `prefixes` to assign a procedural surface to many named shapes at once. For example, `{"prefixes":{"Deck plank":{"kind":"oak"},"Seat":{"kind":"linen"}}}` covers the boards of a floor named Deck and shapes beginning with Seat. Names are case-sensitive. The longest matching nonempty prefix wins. An exact `materials` entry replaces the whole preset for that object. Ordinary base colors, roughness and metallic values from the scene remain in effect unless the chosen finish overrides them.
