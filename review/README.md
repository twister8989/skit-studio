# Review a PNG sequence

Skit Review checks the actual images that will play in sequence. It reads numbered PNGs, writes a compact JSON report to standard output and leaves the frames alone. It uses Blood's image package without a window, GPU or renderer.

From the repository root with Blood 0.0.20 installed, build and test the checker.

```sh
blood test review
blood build review.main --release -o skit-review
```

Use the 72 PNGs from the [Skit Photo example](../photo/FEATURE.md#from-a-scene-to-72-frames), or supply your own numbered sequence and frame count.

```sh
./skit-review frames 72 --fps 24
./skit-review frames 24 --start 24 --trace
```

The first command checks `0000.png` through `0071.png`. The second reports individual frames from `0024.png` through `0047.png`. Omit `--cuts` for a first pass that also finds potential edits. Review the frames on both sides of each `jump`. Then pass only the intended hard cuts as the first frame numbers of new shots. Leave joins intended to flow continuously unmarked. Cuts and invalid files stop temporal comparisons in both directions. Every valid frame still gets its own exposure checks.

## Controls

| Argument | Meaning |
| --- | --- |
| `DIR COUNT` | Read exactly COUNT expected frames. The last one is start + count − 1. Missing leading and trailing files count too. |
| `--start N` | First frame number, default 0. Times use the filename number divided by fps. |
| `--digits N` | Minimum zero padding, default 4. Use 1 for unpadded names. |
| `--fps FPS` | Frames per second for ranked times, default 24. Fractional values work. |
| `--cuts N,N` | Increasing filename numbers strictly inside the interval. |
| `--top N` | Up to 100 ranked events, default 8. Use 0 for counts and summary statistics only. |
| `--jobs N` | Decode 1–4 PNGs per batch, default 4. Use 1 to save memory. |
| `--trace` | Include a row per expected frame for graphing or narrowing the playback range. |
| `--brief` | Return validity and ranked findings for a scan, or only counts and new findings for a comparison. Mutually exclusive with `--trace`. |
| `--evidence PATH` | Write a PNG of problem areas when there are eligible warnings. Use a name such as `focus.png`. Names consisting of digits and `.png` are reserved for input frames. |
| `--crop N` | Edge length for evidence cells in pixels, 32–256, default 128. Requires `--evidence`. |

Exit 0 means every expected file decoded at the dimensions of the first valid PNG. Check `counts` for visual warnings even on success. Exit 1 means incomplete input or an output error. Exit 2 means invalid arguments. Input is bounded to 1,000,000 frames, 64 MiB and 16,777,216 pixels per PNG.

## Reading a report

`counts` gives the number of affected frames by category. Empty categories are omitted. `events` counts runs of adjacent findings of the same kind within each shot. The `ranked` list prioritizes file failures, then exact repeats, then visual severity. Each entry gives the strongest frame and its time in seconds. For a run, `range` gives the inclusive first frame and exclusive end. Scrub a few frames on either side to see the transition.

| Finding | What to check |
| --- | --- |
| `missing`, `unreadable`, `bad_png`, `size` | Missing file, read failure, invalid or unsupported PNG, or changed dimensions. Limits can also cause a read or decode failure. |
| `duplicate` | Decoded RGBA is identical to the preceding frame. Check whether the hold is deliberate. |
| `jump` | Mean absolute change in tile RGB reaches 10 levels and exceeds 3 × the nearby median + 2. Up to four steps on each side form the baseline. An isolated frame differing strongly from two similar neighbors gets `returns:true`. |
| `cadence` | A possible skipped step or near hold. A change at least 1.7 × the largest or at most ¼ the smallest of six steady flanking steps merits review. |
| `flicker` | A one-frame luma excursion recovers on the next frame. The affected tiles cover at least 3% of the grid. The signed pulse must reach two levels averaged across the image and a quarter of the RGB change, with a matching change in mean luma. |
| `sparks` | At least five isolated bright pixels and 20 per megapixel. Their four immediate neighbors and both adjacent frames at those positions are dark. Inspect specular sparkle, sampling noise and intentionally animated particles. |
| `black_pct`, `white_pct`, `channel_pct` | At least 10% of pixels at luma ≤ 4, 3% at ≥ 251, or 20% with any channel at 255. White warnings take precedence over channel warnings. Check fades, skies, borders and emissive materials. |

All levels are display RGB8, with alpha over black and approximate Rec. 709 luma weights. Clipping and isolated highlights use full-resolution pixels. Motion uses a grid of up to 32 × 18 tile means to reduce the effect of grain. `steps` counts compared transitions. `motion` gives the median and 95th percentile of frame-to-frame RGB change plus its peak. Peaks, clipping maxima and the largest signed pulse use `[frame, value]`. `mean_y` gives the minimum and maximum frame-average luma. A raw peak can fall below the threshold for a ranked warning.

`trace[i]` corresponds to filename number start + i. Invalid frames give `null`. Each valid row contains `[change, mean_y, pulse, affected_tile_pct, black_pct, white_pct, channel_pct, sparks]`. Change is −1 when no comparison is possible. Pulse and spark counts need both neighbors and otherwise read zero.

A warning is a cue for playback. Exposure choices, held poses, camera moves and visual effects can be deliberate. The checker can miss tiny moving features, slow flicker and drops during changing motion. Consecutive PNGs alone cannot establish encoded timestamps, display stutter, audio sync or the cause of a lighting change.

## Compare two passes in one call

Save a second pass with the same frame numbers in `revised/`. Give Skit the revised PNGs first and use `--against` for the earlier take. The same numbering, timing and edit list apply to both takes. Each pass may have its own resolution. Comparison reads one pass at a time with the usual decode batch size.

```sh
./skit-review revised 24 --start 24 --against frames --reject-new
```

Pairs in `valid`, `sizes`, `counts`, `white_pct` and `pulse_abs` are ordered **earlier, revised**. Counts are affected frame numbers per warning type. The last two measures are the peak near-white area percentage and the largest absolute luminance pulse. With `--trace` the additional rows are pairs of frame-to-frame RGB change values. A negative value means the step crosses a cut or starts the sequence.

The checker matches each warning by type and frame number. `retained` counts matches. `new` and `gone` show the strongest runs introduced or removed. A warning that moves by a frame can appear in both lists. `new_runs` and `gone_runs` count every run even with `--top 0`. Matched warnings remain matched regardless of severity. Use a single-pass trace for closer investigation.

Use `--reject-new` to return code 3 for any newly flagged frame. Input errors still return 1 with single-pass findings and no claims about improvements. Changing resolution, timing or framing can change the measurements. Use playback to judge the visual result.

## Send an agent only the problem areas

Run the check next to the renderer. Send the JSON to the agent and attach the PNG only when `evidence.png` is present in the result.

```sh
./skit-review frames 24 --start 24 --brief --evidence focus.png
./skit-review revised 24 --start 24 --against frames --reject-new --brief --evidence new.png
```

The first command selects up to four distinct peak frames in severity order. Lower `--top` to 1–3 to restrict the image further. `--top 0` cannot produce an evidence sheet. A comparison selects only newly detected peaks in the revised pass. Its `retained` count includes all matching warning/frame pairs. A comparison with incomplete inputs skips evidence.

The sheet contains four equal square cells per row. From left to right they show the peak with a red locator, the previous frame's crop, the peak crop and the next frame's crop. The corresponding `evidence.rows` entry has the warning kind, ranking score, three filename numbers and the crop area `xywh` in source pixels measured from the upper left. A missing neighbor, cut or boundary produces an empty black cell and a null frame number. Crops preserve the original pixels and are centered in the cell when the source is smaller. The default maximum sheet size is 512 × 512.

Localization is a hint for inspection. Exposure and spark warnings use the densest affected bin. Motion warnings target the strongest changing tile. Flicker follows the strongest returning tile in the direction of the pulse. Identical frames show the center. Several different warnings can peak at one frame. Only the highest-ranked one gets a row. The sheet omits file errors and can miss other problem areas.

For a clean scan, `--brief --evidence focus.png` can return just `{"frames":24,"valid":24,"events":0,"ranked":[],"evidence":null}`. A null result leaves any previous file alone. A nonempty sheet atomically replaces the named file. Give concurrent jobs different names. An image write or reread failure returns `evidence_error` and exit 1 while preserving the findings in the JSON.

Evidence costs up to 12 extra PNG decodes after ranking and can hold three full frames together even with `--jobs 1`. Keep the sequence stable until the review exits. Normal scans skip the extra reads. Use `--brief` alone when an agent needs only the frame numbers and measurements.
