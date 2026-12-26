# Skit

A local 3D modeling and animation studio for AI agents and people, written in [Blood](https://github.com/anomalyco/blood). Build a scene, animate it, inspect the result and export it. The standalone browser version works offline.

**Quick start** · Choose **Code → Download ZIP**, extract it, then open **`web/index.html`** in a recent desktop browser with WebGL 2 and DecompressionStream. Press Play to watch the starter robot. Use Open to try another [example scene](examples/) or New to start from scratch. **Save** downloads your work. Browser autosave is off by default.

If your browser blocks local files, run `python3 -m http.server 7788 --bind 127.0.0.1 --directory web` in the extracted folder, visit `http://127.0.0.1:7788/`, and stop it with Ctrl+C. This serves only the browser studio.

- **Everything is a command.** Mouse, keyboard, scripts and agents all send the same typed, undoable commands. Replaying the log rebuilds the same scene.
- **Agents can see.** A software renderer inside the core makes stills and contact sheets with no window or graphics card.
- **Three render modes.** Use Draft for layout, Preview for lighting and Cinema for final stills. The optional [Skit Photo CLI and MCP tool](photo/README.md) can reuse scene data and resume a compatible Preview on Linux.
- **Agents get told.** Errors name the object and suggest the fix. `measure` finds things that float, sink, collide, slide or can't reach.
- **Games can use it.** `file export` writes a `.glb` with meshes, skins, lights, cameras and one animation for each named clip.

## Use it with an agent

Install [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20) for the native tools. From the extracted folder, build the server and register it with a trusted MCP client. For example, with Claude Code installed, run

```sh
blood pkg fetch
blood build skit.main --release -o skit-mcp
claude mcp add skit -- "$PWD/skit-mcp"
```

Other MCP clients can launch the absolute path to `skit-mcp` as a stdio command with no arguments. No port opens in this mode. The agent has eight tools — `scene`, `apply`, `look`, `measure`, `library`, `board`, `history` and `file`. The stdio client can read scenes and write files with your permissions. See [safe operation](SECURITY.md) before connecting agents or opening outside projects.

### Watch agents work together

For a local shared session, run `./live.sh examples/robot-team-2.skit` with Python 3.8+ and Blood installed. Visit `http://127.0.0.1:7788` if the page does not open automatically. In a second terminal, use the commands below to interact with that same scene. Stop the session with Ctrl+C.

The live server listens on loopback only. Other local programs can read and change the scene while it runs. Leave the port private. HTTP clients use inline pictures and in-memory edits. Load a starting scene through the launcher, then save or export a copy in the browser. For a client that owns the process, adding `--live 7788 "$PWD/web"` to its native command shares that process's stdio session with the page.

### Keep calls small

For a local file, use `skit-build --inspect model.skit` for a short overview and [select fields](builder/README.md#inspect-local-files-without-a-server) as needed.

Ask for a command guide only when you need it. The `scene` tool accepts `help` with `build`, `model`, `place`, `animate`, `verify` or `team`. For example, with the live server running and `examples/robot-team-2.skit` open, try these from the repo root.

```sh
export PORT=7788 WHO=Mo
checks/skit scene '{"detail":0,"depth":0}'
checks/skit scene '{"objects":["Head","Hips"],"fields":["name","world","channels"],"time":3.7}'
checks/skit scene '{"object":"Hips","depth":0,"detail":2,"time":3.7,"from_time":3.6,"to_time":3.8,"compact":true}'
checks/skit measure '{"what":"between","object":"Head","other":"Desk top","from_time":3.6,"to_time":3.8,"steps":200,"compact":true}'
checks/skit look '{"focus":"Head","times":[3.6,3.72,3.8],"width":192,"draft":true}'
```

- `scene` with `summary:true` gives a revision, visible object counts, bounds and up to twelve root groups in at most 2 KiB. Use it to decide which group to inspect.
- For specific facts, `scene` accepts `fields` and `objects` (names, ids or `prefix*`). It returns JSON rows, each starting with an id. Use `object` to scope a subtree, or `since` for direct changes.
- `depth:0` returns the named object alone or just the roots. Detail 2 can limit keys and pins to a time window and summarize equal keys. Times can be seconds or named beats.
- `measure between` with `compact:true` gives the closest gap, time and sample count. 200 steps check 201 moments. The limit is 240 steps.
- `measure motion` with `compact:true` gives sampled distance, lowest y, peak speed and when the extrema occurred. Use the full trace to inspect individual frames.
- `measure` with `what:"pose"` reads several objects at several times in one call. Only the requested numbers come back.
- `look` with `draft:true` takes one sample per pixel. Draft is the default. Set `draft:false` for four.
- Batch edits into one `apply`. For quick iterations, `compact:true` skips the diff, library suggestions and automatic problem scan. It keeps validation, conflict checks, renames, notes and undo. Run `measure` when the batch is ready.
- Use [`parts`](builder/README.md#mixed-parts) for mixed shapes with shared finishes, `blocks` for box panels and `array` for identical copies. To reuse a long list of adds, `skit-build --pack input.jsonl packet.jsonl` makes a single verified `apply` request.
- `apply` with `ids:true` groups edits and renames into ranges. It keeps the usual diagnostics unless you also set `compact:true`.

For a shared scene, keep the revision number from each `scene` reply. After revision 12, for example, call `checks/skit scene '{"since":12}'` to see each edited object once, its current parent and any deleted ids. An unchanged scene costs one short line. Use revisions only within the same session. Omit `object` and `depth` for updates. Inspect a moved parent separately if you need derived poses of its children. After a reset notice, read a fresh snapshot.

For a single landing on a flat surface, preview `settle` privately by including it in the `try` list of a `measure` or `look` call. Commit with `apply` and check the result over the whole window.

```json
{"commands":[{"op":"settle","object":"Head","on":"Desk top","from":3.6,"to":3.8}],"compact":true}
```

It samples the lowest point and adds ordinary position keys. It can reject a window if the edit would affect the surrounding curve. Widen the window to include the neighboring keys. Contact uses world bounds, so a sampled pass can miss narrow collisions.

### Check, preview and commit in one call

Use `verify` for a decision that only needs extrema and failures. Save a named check once, use it in a batch, and recheck it after edits. The following tool calls work in a fresh scene.

```jsonl
{"name":"apply","arguments":{"commands":[{"op":"add","shape":"box","name":"Cargo","pos":[0,1,0]}],"compact":true}}
{"name":"measure","arguments":{"what":"verify","watch":"aboveFloor","frames":1,"checks":[{"kind":"min_y","object":"Cargo","min":0}]}}
{"name":"apply","arguments":{"commands":[{"op":"move","object":"Cargo","by":[0,0.2,0]}],"verify":"aboveFloor","compact":true,"look":{"focus":"Cargo","width":192,"height":128}}}
{"name":"measure","arguments":{"what":"verify","watch":"aboveFloor"}}
```

- `verify` accepts a watch name or inline settings such as `{"frames":1,"checks":[{"kind":"height","object":"Cargo","min":0}]}`. With verification, Skit checks the proposed scene and renders the optional inline preview before committing one undo step. A failed check or preview discards the edit. Use `dry_run:true` to see a passing candidate without committing. Use `if_revision` to reject a stale shared edit.
- A verified preview is synchronous. Omit `output`, `try` and `branch` inside it. Ordinary queued previews can still fail after an edit has committed.
- A watch runs when requested. All agents can use it. Only its creator can redefine it. Watches and private drafts last for this scene in this session. Loading or starting a scene clears them. Put the check on the final merge to test the combined work.
- Identical small pose, verification, summary and row replies can be reused at the same revision. The cache holds at most 12 entries of up to 64 KiB per reply. It skips hypothetical changes, drafts, pictures and team updates.
- For rendered sequences, [Skit Review](review/README.md) can return a short report and a PNG of the problem area before, during and after a flagged frame.

### Render while editing

Over trusted stdio, use `look` with `{"draft":true,"output":"check.png"}` to keep the PNG on the server and get its dimensions and path in a small reply. This works for contact sheets and inside `apply.look`. Omit `output` when the agent needs to see the picture in the reply. Use distinct filenames for simultaneous jobs. Writing to an existing PNG replaces it atomically.

Visual reviews in the Skit Photo MCP tool and its line-based session default to Preview. One-shot CLI exports default to Cinema. For a saved shot, `./skit-photo scene.skit shot.json --compare view` renders all three modes. To change exposure, bloom or grain after a traced render, send another request in the same session with the same camera and quality. Skit can reuse both the path samples and the denoised image. The [render guide](photo/README.md) covers quality presets, keeping the scene warm and compact material palettes.

The native MCP server takes a snapshot for each `look`. The picture shows the scene when the server accepted the request. For an edit and its picture in one step, include `look` in `apply`. Edits still commit in order. Clients with several requests in flight should match replies by JSON-RPC id.

Two workers can render at once, with room for four more snapshots in the queue. A full queue rejects the entire request before any edit. Retry that request once a render completes. Up to four workers can shade a large still or draw separate frames of a sheet. Large beauty renders of rigid scenes split depth testing and shading into horizontal bands and share a shadow map. With three or more lamps, the shader evaluates groups of four lights together and sums them in their original order. For five or more frames, a beauty sheet can reuse shadows from stationary objects. Oversized sheets shrink to fit 16 million output pixels and report the new frame size.

The live browser receives changed objects automatically. It fetches a full scene on first connection, after local edits, and when undo, a large change or a server restart makes a patch unsafe or expensive. Use the stdio agent’s `file` tool to load a shared scene. The standalone page can open local files directly.

For several views along the same timeline, send one `look` with `times`. Use individual calls for standalone PNGs.

### Measure a pose across frames

With [Second Wind](examples/second-wind.skit) open, check the lowest point of either foot and the lowest point of either hand or elbow at three beats.

```sh
checks/skit measure '{"what":"pose","object":"Robot","objects":["Foot*",["Hand*","Elbow*"]],"times":["impact","slump","stand"]}'
```

```json
[[3.92,0.0119,-0.0029],[5.65,0.0037,0.0005],[7.4,0.0014,0.7059]]
```

Each row starts with seconds, followed by one value per column in `objects`. At impact the lowest foot point was 11.9 mm above world zero and the lowest hand or elbow point was 2.9 mm below. Use `between` to check a gap to a specific surface.

- Give 1 to 241 `times` in seconds or beats, including offsets such as `"impact + 0.1"`. Order and repeated times are preserved. Start a new batch after an edit.
- Give 1 to 32 columns. An exact name or id includes visible shapes in that subtree. A trailing `*` matches visible shape names by prefix. A list of up to 16 selectors combines their shapes into one column. The optional `object` limits the search to a subtree.
- `field` defaults to `min_y`. Use `bounds` for `[minX,minY,minZ,maxX,maxY,maxZ]` or `position` for a pivot's `[x,y,z]` (exact names or ids only, even for hidden pivots). Coordinates are world metres rounded to four decimal places. Use `try` to measure a private edit.

### Animate and review

Use [spline paths, particle bursts and motion checks](builder/ANIMATION.md) to stage a shot. Sweep [clearance probes](builder/CLEARANCE.md) through tight passages and check the scale of animated parts. [Skit Photo](photo/FEATURE.md) can integrate the camera and the scene over a shutter interval. Its optional film renderer supports focus pulls, rough reflective surfaces, light shafts and water reacting to moving targets. Render ranges in a persistent session and inspect only the intervals that [Skit Review](review/README.md) flags. Confirm the result in playback.

## Several agents in one scene

Four agents built [Second Wind](examples/second-wind.skit) from a blank scene. Open it and choose the camera named `Lens`.

Each agent joins at `http://127.0.0.1:7788/mcp/NAME`, or signs its calls with `who`. Agents hear about teammates' work, can't write over a change they haven't seen, and undo only their own steps. Successful pose queries return plain JSON and leave team updates unread for the next regular reply. The `board` tool holds messages and a job list, and wakes a waiting agent when there is something for it. Name the film's main moments with `beat` ("face lands" at 3.75) and everyone's keys follow when one moves. You can watch and join in on the page's Team tab.

Give `board` a plan once. Each worker calls `{"action":"next"}`, finishes its job with `{"action":"done","job":1,"text":"Head clears desk","next":true}` using the assigned number, and gets its next job with the relevant handoff notes.

```json
{"action":"plan","jobs":[
  {"text":"Fix the landing","about":"Head","from_time":3.6,"to_time":3.8},
  {"text":"Check the props","about":"Pencil"},
  {"text":"Review contact","needs":[1,2]}
]}
```

Jobs on a group also reserve its children. The scheduler skips overlapping work while an owner is active. Adjacent time windows can run together, so agree on any shared boundary pose. A waiting worker leaves the server free for other calls.

## The library

[Browse 25 new models](library/CATALOG.md) for home, lighting, office, outdoor and game scenes. The [native build guide](builder/README.md) covers arrays, cabinets, floors and materials.

`library/` holds finished models and motions, so nobody has to build the same mug twice. Find one with the `library` tool, then:

```json
[{"op":"add","part":"Mug","on":"Table","paint":{"Mug cup":"red"}},
 {"op":"perform","part":"March and wave","object":"Robot","time":2}]
```

Parts are life size, stay fully editable, and are small text files. `library/CONTRIBUTING.md` says how to add one.

## Build

Use [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20). The browser bundle is included. Rebuilding it also needs Python 3.8+ and Clang 20 (`BLOOD_CC=clang-20 BLOOD_WASM_LD=wasm-ld-20`).

```sh
blood pkg fetch && blood check && blood test core
blood build skit.main --release -o skit-mcp        # the MCP server
web/build.sh                             # the browser studio
python3 checks/live_policy.py             # local transport and file access checks
python3 checks/parallel.py                # concurrent editing and replay
```

Built and tested on Linux x86-64. Blood also supports Macs with Apple silicon (macOS 15 or later), but Skit hasn't been built on one yet.

## A soft character that walks, in one batch

```json
[{"op":"add","shape":"group","name":"Blob"},
 {"op":"add","shape":"group","name":"Hips","parent":"Blob","pos":[0,0.6,0]},
 {"op":"add","shape":"group","name":"Thigh L","parent":"Hips","pos":[0.15,0,0]},
 {"op":"add","shape":"group","name":"Shin L","parent":"Thigh L","pos":[0,-0.27,0]},
 {"op":"add","shape":"group","name":"Foot L","parent":"Shin L","pos":[0,-0.25,0]},
 {"op":"copy","object":"Thigh L","name":"Thigh R","pos":[-0.15,0,0]},
 {"op":"add","name":"Body","parent":"Blob","color":"coral","blobs":[
   {"at":[0,0.95,0],"size":[0.6,0.8,0.5]},
   {"from":[0.15,0.6,0],"to":[0.15,0.1,0],"r":0.11,"r_end":0.09,"mirror":true},
   {"at":[0.15,0.06,0.06],"size":[0.2,0.12,0.3],"mirror":true}],"skin":"Hips"},
 {"op":"key","object":"Blob","time":0,"pos":[0,0,0],"ease":"linear"},
 {"op":"key","object":"Blob","time":3,"pos":[0,0,2]},
 {"op":"walk","object":"Blob","feet":["Foot L","Foot L 2"],"from":0,"to":3},
 {"op":"clip","name":"walk","from":0,"to":3}]
```

## What it does

| Area | In it |
|---|---|
| Build | 14 stock shapes, lathes, cut-outs, tubes, raw meshes, and clay (blobs that melt together) |
| Model | Extrude, inset, push, bevel, loop cuts, smoothing, cut, join, keep, taper, twist, bend, mirror, repeat. Steps stay editable |
| Animate | Keys with 9 eases, curves, pins, goals for limbs, walk, repeat, shift, mirror, skins that bend, named clips |
| Light | Sun with soft shadows, sky, six moods, up to 8 lamps |
| Check | Collisions, floating, sinking, foot contact and sliding, gaps, reach, broken surfaces |
| Out | `.glb`, video, pictures |

## Known gaps

- No native Metal window. The person's view is WebGL in a browser.
- In the interactive preview only the sun casts shadows. Skit Photo supports soft shadows for local lights. Skit Photo can also use [local HDR lighting](photo/HDRI.md).
- No `.glb` import or UV editing. Skit Photo applies texture maps in world space. Procedural finishes can also follow local coordinates.
- Cuts and joins between complicated shapes leave a broken edge now and then (3 of 536 random models). `measure mesh` says where.
- Gaps between hollow shapes are measured as if the hollows were filled.
- No general rigid-body or cloth solver. Motion is keyed. Particle bursts bake gravity and drag to ordinary keys.

## Layout

| Folder | What it holds |
|---|---|
| `core/` | Scene, commands, undo, animation, modelling, skins, renderer, measuring, agent tools, glTF. No I/O |
| `builder/` | [Build local JSONL recipes](builder/README.md) and export expanded commands directly in Blood |
| `photo/` | Optional Draft, Preview and Cinema renderer for stills and shot sequences, command line and MCP |
| `review/` | Headless PNG checks for missing frames, jumps, flicker and clipping |
| `capture/` | [Optional local COLMAP importer](capture/README.md) for editable cameras and sparse colored landmarks |
| `mcp/` | The MCP server and the live page's server |
| `web/` | WebAssembly exports, and the page: WebGL drawing and panels in JavaScript |
| `examples/` | Scenes to open |

## License

Skit code and example scenes are available under the [MIT License](LICENSE). The [parts library](library/) declares CC0 in its individual files. The bundled WebAssembly build includes Blood components. Their [license](third-party/blood/LICENSE), [third-party notices](third-party/blood/THIRD-PARTY-NOTICES.md) and [Unicode license](third-party/blood/UNICODE-LICENSE.txt) are included. Optional external tools and libraries retain their own licenses.
