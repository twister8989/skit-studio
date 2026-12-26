# Shooting animation with Skit Photo

Build [Skit Photo](README.md). The optional motion checks also use [Skit Build](../builder/README.md). A feature shot opts into a different renderer for `preview`, `cinema` and `custom`. Draft uses the existing CPU rasterizer. The regular path tracer stays available by omitting `feature`. The lightweight legacy film pass uses `flight`.

## From a scene to 72 frames

Save this example as `shot.json` in the repository root. It uses the `Lens` camera and focuses on the robot’s head in [Second Wind](../examples/second-wind.skit). Use metres for length and seconds for time.

```json
{
  "camera": "Lens", "feature": true, "width": 1280, "height": 640,
  "fps": 24, "shutterAngle": 144, "shutterSteps": 8, "samples": 32,
  "focusTarget": "Head", "focusOffset": [[0, -0.24], [2, 0]],
  "irisRadius": 0.016, "adaptive": true, "noise": 0.034,
  "denoise": true, "cleanup": 0.93, "lensFilter": 0.9,
  "contrast": 1.1, "saturation": 1.06, "bloom": 0.11, "grain": 0.0016
}
```

```sh
mkdir -p frames
./skit-photo examples/second-wind.skit shot.json still.png custom
./skit-photo examples/second-wind.skit shot.json --session <<'REQUESTS'
{"time":1.5,"quality":"preview","output":"check.png"}
{"frames":[0,72],"quality":"custom","output":"frames/{frame}.png"}
REQUESTS
```

The session loads the scene once. It accepts one JSON request per line and emits one receipt per request. `--mcp` exposes the same options through the render tool. A range includes the first index and excludes the second. The example writes 0000 through 0071 at times 0 through 71/24. Each request can cover 1 to 2,400 frames inside the clip. The range uses the camera and grade in the shot. Set those in the preset. A single time may override the camera and the print settings. A successful write replaces the requested PNG atomically. After an I/O error, earlier frames remain available. Resume from the first missing index.

Pick `custom` to use an exact sample budget from the preset. Preview caps samples at four and limits the longest edge to 800 pixels unless `fullSize` is true. Cinema starts at 32 samples. Base dimensions are limited to 1600 on either axis. For larger feature prints, set `filmScale` to 2 or 3 in the shot JSON. Cinema and custom render directly at that many pixels per axis, up to 4096 per edge and 8,388,608 pixels. For example a 1280 × 640 shot at scale 3 renders 3840 × 1920. The lens and aspect ratio stay the same. Draft and preview ignore this setting. Scaling by three costs roughly nine times the pixel work and uses substantially more memory. Start with one worker. Frame statistics give the sample budget per pixel, actual primary paths and elapsed milliseconds. `depth` counts the primary and secondary shading stages. It excludes shadow probes and extra dielectric interfaces.

## Exposure and moving subjects

- The shutter duration is the angle divided by 360 and the frame rate. A 180° exposure at 24 fps integrates 1/48 s. It is centered on frame time and clipped at scene boundaries and held camera keys. The opening and closing samples remain inside the shot. Use zero degrees to freeze time.
- `shutterSteps` selects up to 64 midpoint samples over time. Each poses the scene, lights and camera together. A single slice uses frame time. Prefer a sample count divisible by the number of steps. Each slice contributes equal exposure even when adaptive sampling reduces its budget.
- A camera named in the scene follows its full transform and field of view. A free camera stays in place. `focusTarget` reads the world pivot along the optical axis. An explicit `focusDistance` overrides that reading. `focusOffset` then shifts the focal plane. `irisRadius` is a physical aperture radius. Zero is a pinhole. Lens samples cover a disk.
- Many shot settings accept either a scalar or increasing `[seconds,value]` pairs. They ease between adjacent values and hold outside the range. Use this for a focus pull, exposure compensation or a change in scattering through a doorway. Camera position, rotation and field of view remain editable scene tracks.

## Materials and lighting

The renderer evaluates textured surfaces with a GGX direct lobe, visible emission, lamp and solar shadow rays, bounded glossy reflection, dielectric transmission and one diffuse bounce. The diffuse bounce uses cosine sampling, distance-weighted contact occlusion and a lighting estimate at the second surface. Emission contributes to that bounce. This is an approximation for production animation. Use the regular path tracer for deep indirect transport and explicit multiple-importance light sampling.

- Set the scene's sun, sky and lamp objects in the document. The feature path reads the scene lamps, up to the scene's eight-light limit. Adjust `sunStrength`, `sunRadius` in radians, `lamps`, `lampRadius` in metres, `emissive`, `skyEnergy`, `disk`, `fill`, `occlusion`, `bounce`, `mirror` and `highlightLimit`. The still path's custom fixture list and path guiding do not apply to feature shots.
- [Local HDR panoramas](HDRI.md) light the sky, reflections and unobstructed diffuse samples. An explicit `sun` enables the additional directional light. Set `lightTo` to another scene light configuration and animate `lightMix` from zero to one to interpolate daylight. `shadowTint`, `lightTint`, `shadowToTint` and `lightToTint` accept a color object such as `{"color":"#ffe6cb"}`.
- Use `materials` for exact name overrides and `prefixes` for families. The longest matching prefix wins after exact overrides. For example, `{"prefixes":{"Gear":{"patina":"alloy","amount":0.8,"rough":0.28,"metal":0.76}}}`. Options include enamel, polymer, alloy, turned, glass, aperture, cast, deck, bronze, rock, cave, foliage, crystal, shell and masonry. `amount`, `scale`, `wear`, `panels`, `blades` and `space` control the recipes. Object space carries detail through motion. World space joins a continuous surface across separate shapes. Set the shot’s `patinaOrigin` to the XYZ position of the local origin in the common world, for example `{"x":0,"y":-6,"z":19.2}`. The offset is in metres, before texture scaling. This keeps the grain aligned when adjoining shots have different origins. By default, luminous objects retain clear markings. Use `includeGlow` to change this. The glass finish controls surface texture. Set `ior` above one for actual transmission through a closed shape.
- `density` sets exponential extinction. Use `mist`, `towards` and `mistMix` to change atmospheric color. `clearance` holds the near field clear. `scatter` adds sampled sun shafts. The optional `fogBox` uses x, y, z, width, height, depth, density and color. It replaces the covered portion of uniform extinction along primary rays.
- `spot` takes x, y, z, aimX, aimY, aimZ, angle in degrees, penumbra, radius, color, power and volume. Surfaces and participating air share a cone with inverse-square falloff and ray-tested occluders. The `signal` effect is a separate analytic two-sided rotating beam, suitable for a lighthouse.
- `contrast`, `saturation`, `gain`, `exposure`, `vignette`, `bloom`, `diffusion` and `grain` control the print. Skit uses its own filmic response, with a highlight shoulder and gamut compression.

## Water

Use a broad box with its horizontal top at `waterY`. Name it in `waterObject`. Replace the object names below with those in your water scene. The wave spectrum supplies a changing normal and height correction to the reflection origin. Reflections follow the scene and transmission traces toward submerged geometry. The underlying mesh and collision plane remain flat. The box bottom limits the visible depth. Choose adequate thickness for the submerged scenery.

```json
{
  "waterObject":"Bay", "waterY":0, "wakeTarget":"Craft",
  "washLeft":"Fan A", "washRight":"Fan B", "wash":1.1,
  "buoys":["Marker"], "shore":0.8, "swell":0.42, "chop":0.55,
  "depthColor":{"color":"#008599"}, "clarity":0.8, "reflectance":0.18
}
```

The wake uses up to twelve earlier positions of the target, with separate pressure patterns under the two fans. Wall-clock order does not matter. `buoys` accepts up to 16 names. `shore` uses the first submerged surface to modulate foam. Use `waveTime`, `waveX` and `waveZ` to maintain phase when neighboring scenes use different local origins. Use `depthTo` with `lightMix` for changing water color.

## Throughput and review

- Fixed mesh topology lets the renderer update moved vertices and refit Embree within the shutter. Skinned shapes update every slice. Moving exposures rebuild their initial bounds. Unchanged geometry can retain an unrefitted scene across frames. See [geometry reuse and instancing](INSTANCES.md). Set `refit:false` to rebuild for every slice, including when investigating coplanar tie differences.
- An open film session reuses mesh recipes, appearance lookup, maps, the panorama and the optional Open Image Denoise runtime. By default only the last resolved exposure is retained for reprinting. [Lighting reuse and automatic quality](REUSE.md) explains opt-in matching across time, selective material edits and persistent reprints.
- `adaptive` and `noise` enable a variance estimate for the next time interval. Stable pixels keep at least one primary path in each interval. `filter` controls an edge-aware pass over indirect light. `denoise` uses the existing Open Image Denoise interface or a guided fallback. `cleanup` controls the blend. `lensFilter` smooths residual noise according to the physical circle of confusion.
- For fresh camera, diffuse bounce and sun visibility queries, [Vulkan ray tracing](vulkan/README.md) can offload batches to a supported GPU. CPU traversal remains the default.
- [GPU denoising](DEVICES.md) and the [experimental shutter budget](SAMPLING.md) are separate opt-ins. Both can change the image.
- Check the scene before rendering with `skit-build --motion`. Afterward use [Skit Review](../review/README.md) to rank suspect transitions and lighting problems. Replay suspect frames with the same preset and compare against a fixed-sampling render. The review reports candidates for inspection.
- Run `blood test photo` and `python3 checks/cinema.py ./skit-build ./skit-photo` from the repository root.

## Review a sparse set of frames

In a feature session or through the Photo render tool, add a positive integer `stride` to a frame range. For the ten-second scene above, the first request saves 0000, 0024, 0048 and so on through 0216. The second writes a contact sheet at the same times.

```jsonl
{"frames":[0,240],"stride":24,"output":"check-{frame}.png"}
{"frames":[0,240],"stride":24,"columns":3,"edge":344,"output":"review.png"}
```

A sheet contains up to 36 frames in 1–8 columns, in time order across each row. Unused cells are black. `edge` sets the maximum length of a tile's long side, between 64 and 800 pixels. It defaults to 384. Skit renders at the reduced size with the selected camera, grade and quality. Skit never enlarges a smaller frame. The grid is limited to 16,777,216 pixels. The session assembles the result in memory and writes a single PNG atomically. `stride` defaults to one and has an upper limit of 2,400. The receipt for a sheet includes its dimensions, source range, step, count, columns, paths and milliseconds. Use adjacent frames when judging timing.

Run `python3 checks/sheets.py ./skit-photo` with Pillow installed to check pixel parity, sizing and recovery.

## Time a material change

In a feature shot, material rules accept an animated `amount` and `emissionGain` in seconds. The gain multiplies the current object glow or a fixed material emission override. It only modifies the surface. Scene lamps remain independently keyed. Use `includeGlow` when applying a finish to a glowing shape. Replace `Signal` below with the name of a light-emitting shape in your scene. The `fresnel` finish adds concentric ridges to a circular lens around the local Y axis. `blades` controls ring count. The shading is a surface approximation of the grooves.

```json
{
  "materials": {
    "Signal": {
      "patina":"fresnel", "includeGlow":true, "blades":11,
      "amount":[[0,0],[1,1],[2,0]],
      "emissionGain":[[0,1],[1,0.2],[2,1]]
    }
  }
}
```

These curves are sampled inside the shutter. If the rest of the input is unchanged, a curve with neutral endpoints permits a limited pickup. Include neighboring frames with overlapping exposure intervals and compare a frame just outside each end before replacing frames in a cut.

## Reprint a single exposure

A persistent feature session keeps one linear RGB image after denoising and lens filtration. At a matching time, lens, output size, sample count and sampling settings, changing only exposure, bloom or grain uses the retained image. Moving the camera, changing time or switching the sampling budget invalidates the match. With the optional lighting caches disabled a new timestamp gets new samples and a one-shot CLI render retains no copy. At 1536 × 768 the persistent image takes 13.5 MiB. The snapshot stays immutable for the whole session.

```jsonl
{"time":1.5,"quality":"custom","output":"first.png"}
{"time":1.5,"quality":"custom","output":"cool.png","bloom":0.03,"exposure":0.87,"grain":0.002}
```

For single requests `paths` counts all primary samples contributing to the image. `reusedPaths` counts those already computed. For a sequence or contact sheet the same totals apply across frames. Zero reuse is omitted from the compact range receipt.
