# Animated clearance and scale

Use `skit-build --clearance` when a camera or prop can pass through a wall between sampled poses. This read-only check follows one or more spherical probes through the scene, compares their swept paths to the rendered mesh triangles, and checks world scale and an optional distance between pivots. Use [the motion report](ANIMATION.md) for framing, visibility rays and landing contacts.

Follow the [build instructions](README.md) and run this command from the repository root. It checks the camera and both eyes of the [wind-up robot](../examples/robot-team-2.skit) during its fall. Each eye has a radius of 73 mm. The eye pivots are 170 mm apart.

```sh
./skit-build --clearance examples/robot-team-2.skit '{"object":"Robot","probes":[["Film camera",0.05],["Eye L",0.073],["Eye R",0.073]],"scale":1,"span":["Eye L","Eye R",0.17],"fps":48,"from":2.9,"to":4}'
```

## Positions and scope

- `object` names the actor root. A probe on that object or one of its descendants ignores geometry in the entire actor subtree. An external camera still tests the actor. An external probe excludes its own subtree. Use names or IDs.
- `probes` takes 1–16 rows of `[object, radius_m]`. The default centre is the pivot. Add a third value, e.g. `["Head",0.15,[0,0.16,0]]`, to shift the centre in the probe object's local coordinates. Radius is a fixed world-space distance in metres, including any desired safety margin. Zero tests the pivot path itself.
- For a spinning fan, use a sphere at its hub big enough to contain all blade tips throughout rotation. This checks the surrounding space even at speeds above one revolution per frame. A narrow tip probe needs enough samples to follow the arc.
- The checker includes visible scene shapes. Hidden shapes and objects marked `decor` are skipped by default. Set `decor:true` to include decorative meshes. Use `"ignore":["Pencil"]` to omit the pencil and all its parts.
- `from` and `to` default to zero and the scene length in seconds. Both endpoints are included. Named beats work. Equal endpoints check a single pose. `fps` is the sampling rate, default 24, maximum 1000, with up to 100,000 regular steps. Changed hold keys on probes, obstacles and their parents split the sweep. The checker samples both sides of each cut.
- `scale` accepts a positive scalar or three axis lengths. `span` takes two named pivots, optionally followed by the intended separation in metres. Without explicit targets the first pose supplies the references. `tolerance` is fractional, default 0.001 or 0.1%.

## Read the result

The command writes one JSON object. Each `paths` entry names the probe, shows its radius and returns `min` as `[surface_gap_m, time_s, obstacle_id, obstacle_name]`. A negative value means the swept sphere reaches past the nearest triangle. The time locates closest approach. A null result means no eligible surface was found. `risks` counts distinct objects within the probe radius. `ids` gives up to eight of their IDs. For example, reduce the interval and raise `fps` to inspect a close approach.

```sh
./skit-build --clearance examples/robot-team-2.skit '{"object":"Robot","probes":[["Eye L",0.073],["Eye R",0.073]],"from":3.6,"to":3.8,"fps":240}'
```

`reference` gives the target lengths of the actor's world-space axes, including parent scale. `scale_error_pct` and optional `span_error_pct` give the largest absolute percentage deviation and its time. `scale_ok` tests both against the tolerance. Check that flag and each path's `risks` even on exit 0. Invalid inputs exit 1.

## Limits

The checker uses transformed bounding boxes to reject distant obstacles. For static and translating triangles the closest approach along each straight chord is a face, edge or vertex distance. For rotating or scaling obstacles it linearly interpolates triangle vertices between sampled poses and subdivides until the edge changes are below 1 mm or eight subdivisions deep. Skinned obstacles use posed triangles only at sample times and are counted in `sampled_skins`.

Curved trajectories, fast turns and rapid deformations need a higher sample rate. The metric is unsigned distance to a surface minus the probe radius. A path starting and remaining wholly inside a closed mesh can miss the surface. Sign reversals of a scale axis can preserve its length. The test covers only the chosen probes and scene triangles. It leaves out procedural render displacement, implicit ground and motion blur. Use playback and targeted probes to assess any flagged contact.

To run the analytic cases from the repository root, use `blood test -k clearance core`.
