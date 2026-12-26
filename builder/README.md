# Skit Build

Build a scene from a local recipe without an agent server. Run from the checkout root with Blood 0.0.20.

See [Animation and motion checks](ANIMATION.md) to fit a camera path, emit particles from a moving object, and check framing, contact and continuity with `--motion`. Use [clearance and scale checks](CLEARANCE.md) to sweep camera and actor probes against moving meshes between frames.

```sh
blood build builder.main --release -o skit-build
printf '%s\n' '{"op":"add","part":"Mug","name":"Cup"}' > example.jsonl
./skit-build example.jsonl still.skit --library library --expand commands.jsonl
./skit-build commands.jsonl copy.skit
cmp still.skit copy.skit
python3 checks/builder.py ./skit-build
```

Each nonempty line holds one JSON command, an array or an apply envelope containing `commands`. Use a separate line per independently authored batch. Skit starts empty and runs batches in order using the editor's typed command layer. It prints one receipt. Invalid input reports the line number before writing any scene. Input must be a regular UTF-8 file of at most 64 MiB. This local authoring format excludes MCP features such as preview images, board ownership and dry runs.

Library loading is explicit. Supply `--library DIR` if the recipe references parts. Optional `--expand FILE.jsonl` writes ordinary commands with resolved IDs so you can inspect, version or replay a generated assembly without the library. Choose distinct paths. Each output is replaced atomically after all input succeeds. Keep personal recipes, expansions and renders outside public checkouts.

## Mixed parts

Use `parts` to describe a cut list of different stock shapes. For example, a small radio with a row of metal grille bars, a walnut housing and a tuning dial fits on one JSONL line.

```jsonl
{"op":"parts","units":"mm","palette":[["#b9975c",0.34,0.8]],"rows":[["Case","box",0,90,0,320,180,120,"walnut",9],["Bar","box",-132,90,63,6,132,6,0,2,null,{"count":14,"by":[13,0,0],"start":1}],["Dial","cylinder",98,90,69,64,18,64,0,2,[90,0,0]]]}
```

Each row is `[name, shape, x, y, z, width, height, depth, finish?, bevel?, turn?, repeat?]`. Omit trailing fields or use `null` to skip one. All objects share the command's optional `parent` (name or ID). Positions use the parent's coordinate system. Lengths, bevels and spacing use meters by default or millimeters with `"units":"mm"`. Angles are XYZ degrees.

- Finish accepts a material preset, a hex color or a zero-based index into `palette`. Each entry is `[color, roughness?, metallic?, glow?]`. Roughness and metallic range from 0 to 1, glow from 0 to 3. The defaults are 0.6, 0 and 0.
- Repeat creates `count` pieces including the first. Each successive center advances by `by`. A space and a number starting at `start` (default 0) are appended to each name. Here the bars run from `Bar 1` through `Bar 14`.
- One command accepts up to 512 objects after repeats and up to 512 finishes. Use `array` for repeated templates and `blocks` for boxes with a common finish. Use ordinary `add` for lights, cameras and custom meshes.

### Packing existing builds

Agents can write rows directly. For an existing build, convert the expanded commands once and reuse the packet. This example uses `commands.jsonl` from the mug recipe above.

```sh
./skit-build --pack commands.jsonl packet.jsonl
./skit-build packet.jsonl scene.skit --expand expanded.jsonl
# To apply it to a live, empty scene instead
checks/skit apply - < packet.jsonl
```

The packer groups consecutive eligible adds, shares finishes and recognizes evenly spaced numbered runs. Other scene commands keep their order. It builds the input and replays the output from empty, then checks that the saved scene bytes match before replacing the destination. Use a separate output path. The result contains one `commands` array with `compact:true`. Applying it makes a single undo step even if the input had multiple batches. Keep the original to preserve those boundaries.

The converter takes ordinary JSONL commands, arrays or envelopes with only `commands` and optional `compact`. Expand library builds first. Attach live options such as branch or verification when submitting the packet. A small recipe can get longer when packed. Check the byte counts in the receipt.

## Editable arrays

```jsonl
{"op":"array","part":"Mug","name":"Cup","count":4,"pos":[0,0,0],"by":[0.2,0,0]}
{"op":"array","items":[{"name":"Rod","shape":"cylinder","size":[0.04,1,0.04],"material":"steel","pos":[0,0.5,0]}],"at":[[1,0,0],[2,0,0]]}
{"op":"blocks","material":"oak","rows":[["Top",1.5,1,0,1.3,0.04,0.5,null,0.005]]}
```

Choose a static library model with `part` or one to 32 object templates in `items`. Use a list of `at` positions or `count` and a spacing vector `by` with optional starting `pos`. Positions and offsets are in meters, relative to the specified parent. Templates can include their own position offset. Part arrays take `name`, `paint`, `turn` and `scale` like a single part. Animated parts, clips, skins and constraints require individual placement. A template array can create up to 512 objects. A part array allows up to 512 placements totaling 2,048 objects.

A `blocks` row holds a name, center XYZ, width, height, depth, optional color and optional bevel. Use null to keep the shared color. Specify shared parent, turn, material, color, rough, metal, glow or decor on the command. Each block rotates around its own pivot. Each command accepts up to 512 rows.

All generated parts are normal objects. Editing a copy leaves its siblings alone. Undo and redo operate on the original batch. Agents can call the same commands through `apply` with `compact:true`.

### Cabinets

One `cabinet` command creates an editable group with a case, recessed base, door shelf or drawer trays and metal pulls. Undo removes the whole assembly. The base pivot is centered on the bottom with the fronts facing local +Z.

```json
[
  {"op":"cabinet","name":"Base","doors":2,"top":"#594f46"},
  {"op":"cabinet","name":"Stack","drawers":3,"size":[0.64,0.9,0.6],"pos":[0.721,0,0],"color":"#618284","top":"#594f46"}
]
```

- Set `size` to [width, height, depth] in meters, default [0.8, 0.9, 0.6]. It includes the top and plinth and excludes projecting handles. Set `parent`, `pos` and `turn` to place the group.
- Choose `doors` from 1 to 4 (default 2) or `drawers` from 1 to 8. Each front needs a space at least 123 mm wide and 83 mm high, including the gap. Use `style` of `shaker` (default) or `slab`.
- Set `color` for the case and fronts. `top` defaults to false. `plinth` and `pulls` default to true. Each takes a boolean or a color to enable and tint the feature.
- Door numbers run left to right, drawer numbers bottom to top. Each front carries its hardware. Try `{"op":"edit","object":"Base door 1","turn":[0,-70,0]}` or `{"op":"move","object":"Stack drawer 3","by":[0,0,0.35]}`.

### Flooring and finish presets

```json
[
  {"op":"floor","name":"Deck","size":[3,4],"material":"walnut","boardWidth":0.14,"boardLength":1.8,"seed":18},
  {"op":"edit","object":"Deck plank 1.1","material":"oak","rough":0.25},
  {"op":"add","shape":"cylinder","material":"warm brass","size":[0.08,0.25,0.08],"pos":[0,0.125,0]}
]
```

`floor` makes an editable group and a staggered run of individually named planks. One undo removes the entire batch. The group's origin is the centre of the finished surface. `size` gives width along X and depth along Z in metres. `parent`, `pos` and `turn` work in the local frame. Planks run along Z. A dark backing fills nonzero gaps.

- `boardWidth` (0.17 m) sets the approximate row pitch. Skit adjusts it to fit the outer edges. `boardLength` (1.5 m) sets the nominal plank length. The last plank absorbs short offcuts. The limit is 1,024 planks per floor.
- `thickness` (0.014 m), `gap` (0.001 m) and `bevel` (0.0006 m) control the profile. Set `bevel` to 0 for simple boxes.
- `seed` (unsigned 32-bit integer, default 1) controls stagger and plank finish. `variation` (0 to 0.5, default 0.12) adjusts brightness and roughness. Set it to 0 for uniform boards.

The `material` field on `add` and `edit` shapes or `floor` sets base colour, roughness and metallic fraction. Explicit `color`, `rough` and `metal` values override the preset before any floor variation. Presets become ordinary properties when saved. The `glass` preset gives an opaque glossy tint. Set the refractive index, texture maps and special shading in the Photo shot settings.

| Family | Materials |
|---|---|
| Timber | oak (floor default), walnut, maple, ash, pine, cherry, ebony |
| Metal | steel, brushed steel, brass, warm brass, copper, chrome, gold, aluminum |
| Other | ceramic, marble, slate, concrete, linen, leather, rubber, painted white, glass |

## Compact review

Use `checks/skit scene '{"summary":true}'` for a JSON overview capped at 2 KiB. Only `who` and `time` (seconds or beat) can accompany this mode. The response includes the revision, time, visible object counts by kind and world-space `bounds` as `[min,max]` in meters. Hidden objects and their descendants are excluded. A scene with no visible shapes has null bounds.

Each `rootGroups` row is `[id,name,visibleDescendants,size]`. The count excludes the group itself. Size is the world-aligned width, height and depth of visible descendant shapes, or null for no geometry. Up to 12 top-level groups appear in ID order. Long names are shortened to 40 UTF-8 bytes and `omitted` counts unlisted top-level groups. Inspect a group with its numeric ID, for example `checks/skit scene '{"object":3,"depth":1}'`. Machine-readable summaries leave team notices unread until the next ordinary reply.

## Inspect local files without a server

```sh
./skit-build --inspect examples/robot-team-2.skit
./skit-build --inspect examples/robot-team-2.skit '{"time":1.5,"objects":["Head","Eye*"],"fields":["name","world","size","color"]}'
./skit-build --inspect examples/robot-team-2.skit '[{"time":0},{"time":2,"object":"Head","depth":1,"fields":["name","turn"]}]'
```

The default gives bounds, visible counts and at most twelve root groups. Run it first on an unfamiliar scene. Use `objects` to select names, IDs or prefixes ending in `*`. Use `fields` to request columns such as `name`, `world`, `turn`, `size` and `color`. Every row starts with `id`. A query with only `time` returns an overview at that instant. For several instants or objects, send an array of up to sixteen queries and receive one array in the same order. The file is read once and remains unchanged. A file query begins at revision one. Use the live server for authorship and changes since a revision.
