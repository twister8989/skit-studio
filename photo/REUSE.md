# Reusing [feature renders](FEATURE.md)

## Choosing a workflow

- **Review layout.** Ask for a sheet of draft frames. Draft uses rasterization.
- **Check lighting.** Ask for a preview still. Preview uses up to four samples.
- **Export.** Use cinema for a frame range or custom to honor an exact shot budget. An adaptive budget is a maximum.
- **Adjust exposure, grain or bloom.** Keep the session open. A repeat of the same exposure already reuses the previous filtered image.
- **Adjust materials between launches.** Set `cacheDir` in the shot. Reopen the revised scene or shot with the same cache directory. Try this on the frames you plan to revisit.
- **Hold a shot or animate just a finish.** Set `temporalReuse` in the shot for one additional in-memory plate. A moving camera or actor generally requires new samples.

A session or MCP request with `"quality":"auto"` selects draft for sheets, preview for stills and camera lists, and cinema for separate frames. A one-shot CLI export with `auto` uses cinema. Leaving out quality retains the existing defaults. Any explicit mode takes precedence over automatic selection. These are three independent requests.

```jsonl
{"quality":"auto","frames":[0,24],"stride":4,"columns":3,"output":"layout.png"}
{"quality":"auto","time":0.5,"output":"lighting.png"}
{"quality":"auto","frames":[0,24],"output":"final-{frame}.png"}
```

## Local cache

Create a private directory for the current project. Its files contain reconstructible image data. Keep them out of source control and any shared or untrusted directory.

```sh
mkdir -p -m 700 .skit-cache
```

Save the following as `cache-shot.json` in the repository root. It changes the finish of the robot’s head in [Second Wind](../examples/second-wind.skit).

```json
{
  "feature": true, "camera": "Lens", "width": 1280, "height": 640,
  "samples": 32, "shutterSteps": 8, "adaptive": true, "noise": 0.034,
  "denoise": true, "cleanup": 0.93, "time": 1.5,
  "cacheDir": ".skit-cache", "cacheSlots": 4, "temporalReuse": true,
  "materials": {"Head shell": {"rough": 0.28, "color": "#db6c36"}}
}
```

```sh
./skit-photo examples/second-wind.skit cache-shot.json first.png custom
# Change the Head shell finish in cache-shot.json and launch again.
./skit-photo examples/second-wind.skit cache-shot.json edited.png custom
```

Both settings are optional. A one-shot CLI render only uses the disk cache. A session treats the scene, settings, environment and maps as a snapshot. Start a new process after editing one of those files. The cache path is relative to the renderer's working directory. A failed write still leaves a normal render.

There are 1–32 direct-mapped slots, default 4. Each holds a key, receiver signatures, a 92-byte raw lighting sample and 12 bytes of filtered RGB per pixel. One 1536 × 768 entry uses about 117 MiB plus scene metadata. Four slots take about 468 MiB when filled. Lowering the slot count leaves earlier files in place. Delete the scratch directory when finished. Above 2,097,152 pixels, the extra caches are bypassed. Same-session printing remains available at any supported size.

Cold saves add I/O. For a sequence of distinct moving exposures rendered once, use an ordinary session and leave the extra caches off. Use a common renderer build, CPU platform, assets and libraries for cache comparisons. Clear local scratch after changing toolchains or drivers. Changes to the lighting algorithm or record layout require a new version tag in `setup_key`.

## What can be reused

The key covers scene geometry and evaluated world transforms, lamps, camera, shutter samples, path settings and actual HDRI and texture data. Vulkan entries also include the effective backend, device and driver identity, and shader fingerprint. A device error discards the entire in-progress exposure before restarting on CPU. Time-dependent water, beams and lighting curves bind the entry to its time. Camera cuts, geometry changes and light changes naturally require new exposures. Held poses can match across timestamps. Skit never warps a previous frame onto a new viewpoint.

The renderer records two bits per material in each pixel's 64-bit mask, including secondary hits, water reflection and transmission. An edited finish retraces a pixel if its mask can contain that object. Collisions cause extra work. Changes to dielectric rules invalidate the entire exposure because a shadow can pass through glass. All spatial filters run on the complete updated image after a partial retrace. Animated finish curves also update their own receiver signatures.

A matching filtered image can bypass the cleanup and lens passes for a reprint. The filtered disk copy requires matching controls and a matching OIDN CPU version when denoising is enabled. The GPU and guided fallback paths reconstruct from the raw plate. A changed contrast or saturation can reuse raw lighting while rebuilding the filtered image.

Writes replace one slot atomically. Slot collisions, an unmatched exposure, truncated files and bad checksums fall back to full rendering. Concurrent processes may evict each other's entries. The BLAKE3 keys identify inputs and xxHash64 detects accidental damage. These files assume trusted local storage.

## Receipts and verification

For a single cached shot `lightingCache` reports `miss`, `disk`, `history`, `partial`, `print`, `oversize` or `write_failed`. `reusedPixels` counts skipped pixels. `reusedFilter` tells you whether the filtered negative was available. Subtract `reusedPaths` from `paths` for newly traced primary paths. A cache hit still includes print and PNG output time. Range and sheet receipts total path counts across their frames.

```sh
blood test photo
python3 checks/reuse.py ./skit-photo
python3 checks/reuse_assets.py ./skit-photo
```

The checks compare saved PNG bytes against independent renders, including edits through reflective and dielectric materials, moving lights and actors, changing environment maps, animated finish rules, grades, corruption and slot eviction. Compare final frames using the default geometric and sampling paths. [Instances](INSTANCES.md), the [experimental shutter budget](SAMPLING.md) and a [different denoiser](DEVICES.md) can affect pixels and remain opt-in.
