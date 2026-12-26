# Geometry reuse for [feature shots](FEATURE.md)

Use a session or frame range to share geometry across frames. The default path retains triangle order, mesh offsets and transformed vertices. It compares the complete world transform of each visible part, including its parents. Moving parts refresh their vertices and smooth normals. Skinned shapes refresh on every shutter sample because joints can move independently.

When only lights or cameras move, the renderer can retain an untouched Embree acceleration structure. If the geometry changed or the previous exposure refitted its bounds, the new exposure starts with fresh bounds. This avoids carrying traversal order from a previous pose into a seek through overlapping faces. Set `"refit": false` to rebuild every shutter sample.

## Repeated rigid meshes

For a shot with many copies of a detailed mesh, try adding the following options to the shot JSON.

```json
{"feature": true, "instances": true}
```

Each distinct mesh used by a visible rigid shape gets one local Embree scene. Instances retain individual positions, orientations, nonuniform scales and materials. Blood updates moving transforms and smooth normals, converts geometric normals to world space and resolves the original object for shading and shadows. The instance path skips the expanded world vertex buffer. It still retains per-object shading data, triangle indices and face ownership.

With `instances` enabled, a single traced frame reports `geometry` (`instances` or `flat`), `parts` and `prototypes`. A fully cached frame may skip geometry entirely. Skinned geometry, rejected transforms or a failed instance setup switch the session to flat geometry. Disabling refits also disables instancing. Draft and the regular still tracer are unaffected.

Local-space ray intersections round differently from world-space intersections. These differences can change edge pixels, particularly at coincident surfaces. Keep the default for byte comparisons. Measure your shot before enabling instances for a sequence. Additional hierarchy traversal can outweigh construction savings when there are few repeated meshes or when tracing dominates the frame.

## Reproduce the checks

With Python and Pillow installed, run from the repository root.

```sh
blood test photo
python3 checks/instances.py ./skit-photo
python3 checks/instances.py ./skit-photo --bench
```

The optional benchmark creates 240 rigid spheres on one rotating mount, then moves the camera. It renders five 160 × 96 frames at four samples with four shutter steps, rotating process order across three rounds. Append a path to an older `skit-photo` binary after `--bench` to include it in the comparison. This is a geometry-heavy test. Full-resolution shots spend more time shading.
