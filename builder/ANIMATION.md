# Animation and motion checks

Follow the [build instructions](README.md) and run the commands from the repository root. The same animation commands work in editor batches. Positions are in metres, rotations in degrees and times in seconds. Positive Y points up.

## Animate a landing

Save this as `hop.jsonl`. The ball makes a full turn, lands at two seconds and kicks up dust. The final key holds through the end of the scene.

```jsonl
{"op":"scene","length":3}
{"op":"add","name":"Lens","shape":"camera","pos":[0,0.75,4],"fov":50}
{"op":"add","name":"Hero","shape":"ball","size":0.5}
{"op":"beat","name":"Land","time":2}
{"op":"key","object":"Hero","time":0,"pos":[-1,0.25,0],"turn.z":0}
{"op":"key","object":"Hero","time":1,"pos":[0,1.5,0],"turn.z":180}
{"op":"key","object":"Hero","time":"Land","pos":[1,0.25,0],"turn.z":360}
{"op":"spline","object":"Hero","start_rate":0,"end_rate":0}
{"op":"burst","name":"Dust","emitter":"Hero","from":"Land","to":"Land + 0.12","plane":0,"velocity":[0,1.2,0],"spread":[0.4,0.2,0.4],"radial":1,"drag":0.8,"count":8,"seed":17}
```

Build, replay the expanded commands, then check all 72 frames.

```sh
./skit-build hop.jsonl hop.skit --expand keys.jsonl
./skit-build keys.jsonl replay.skit
cmp hop.skit replay.skit
./skit-build --motion hop.skit '{"object":"Hero","camera":"Lens","on":"ground","contact":["Land",3],"probes":["Hero"]}'
```

## Shape the motion

`key` records a pose or selected channels. Its `ease` governs the segment to the next key. Use `smooth` for ordinary motion, `linear` for constant speed, `rest` for a stop at each end or `hold` for a cut. A `beat` names a moment and a `clip` names a range. Use `shift` to move or stretch keys, `repeat` for cycles and `pin` to plant a limb.

`spline` fits cubic curves through existing smooth keys. Velocity and acceleration agree across interior waypoints. Holds separate shots. Linear segments keep their speed. The operation changes slopes and preserves times, values and whole turns.

- By default it fits position, rotation and camera field of view. Set `channel` to `pos`, `turn`, `scale` or a single channel such as `pos.z` or `fov`. Optional `from` and `to` select keys inclusively.
- Free ends have zero acceleration. Use `start_rate` and `end_rate` for signed endpoint speeds, or `tangent` on a single key for its slope on adjoining smooth segments. Units are channel units per second.
- Refit after moving waypoints. Splines can overshoot between keys. Check clearance and framing after edits.

## Emit particles

`burst` creates a group and editable particle tracks in one undoable batch. Set `count` from 1 to 512 and use an unsigned 32-bit `seed` for repeatable variation. Births span `from` to `to`. Omit `to` for simultaneous emission.

An `emitter` transforms the local `pos` at each birth. Without an emitter, `pos` is a world point. `radius` spreads births over a horizontal disc. Motion then uses world-space `velocity`, per-axis `spread`, outward speed `radial`, `acceleration` and linear `drag`. Gravity defaults to −9.81 m/s² on Y. Regenerate the burst after changing the emitter path.

`life` sets the maximum lifetime in seconds. The optional `plane` sets the birth height and ends a particle on its return. All sampled vertical launch speeds must be positive with a plane. Choose a stock `shape`, `size`, `color`, `rough`, `metal` and `glow` for the particles.

## Read the report

`--motion` reads a saved scene without changing it. Set `from` and `to` for a range with an exclusive end. Defaults are the full timeline at 24 `fps`, with `width` 1600 and `height` 800. Each extremum is `[value,time]` or null when unavailable.

- Differences restart at hold cuts on the subject, camera or their parents. Acceleration uses world positions. Screen acceleration and jerk use second and third differences of the projected pivot in pixels per frame squared or cubed.
- `near_clips` counts near-plane risks. Negative `margin_px` flags possible cropping using conservative part bounds. Optional `probes` trace up to 16 named pivots per frame. `first_block` gives time, pivot ID and blocking object ID. Missed rays are counted separately.
- `on` measures vertical clearance above ground or a flat object's top where horizontal bounds overlap. `min_gap_m` spans the sampled range. `max_contact_gap_m` and `off_support` use the optional `contact` interval. Both should be zero during this landing.

To check a continuous cut, save this next shot as `hold.jsonl`. Its origin shifts both objects by one metre along negative X.

```jsonl
{"op":"add","name":"Lens","shape":"camera","pos":[-1,0.75,4],"fov":50}
{"op":"add","name":"Hero","shape":"ball","size":0.5,"pos":[0,0.25,0]}
```

```sh
./skit-build hold.jsonl hold.skit
./skit-build --motion hop.skit '{"object":"Hero","camera":"Lens","offset":[-1,0,0]}' --next hold.skit
```

`join` compares the requested endpoint with time zero of the next scene after applying `offset`. Velocity uses one-sided estimates. All differences are zero in this example.
