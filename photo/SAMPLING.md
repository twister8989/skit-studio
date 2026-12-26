# Experimental shutter sampling

The [feature renderer](FEATURE.md) ordinarily waits for five primary samples before using luminance variance to reduce the next shutter interval's budget. Leave `edgeBudget` off for this behavior. The experimental option can change pixels. Check thin silhouettes, highlights and adjacent frames before using it for a final shot.

To try it, add these settings to a feature shot and render in `custom` mode.

```json
{
  "feature": true, "samples": 32, "shutterSteps": 8, "shutterAngle": 144,
  "adaptive": true, "noise": 0.034, "edgeBudget": true
}
```

At a shutter boundary with exactly four samples, the renderer compares the samples' depth, normal and unlit albedo as well as brightness variance. A detected edge or large variance keeps the full next interval. On quiet pixels, the next interval can use one or half of its planned samples. Later intervals follow ordinary adaptation. Every interval still contributes equal exposure. Decisions depend only on this pixel, so partial redraws need no neighboring samples.

The option has no effect with fixed sampling, a single interval, or an interval schedule that never reaches a boundary at four samples. Four observations can miss a fine edge or a rare reflection. This is a speed and quality tradeoff.

## Check quality on a shot

Render the same frame twice with `edgeBudget` off and on. Use a third render with `"adaptive":false`, `"samples":128` and `"shutterSteps":32` as a reference. Keep the camera, shutter angle, resolution and time fixed across all three renders.

Compare the primary path counts in the receipts. Those counts exclude secondary rays, denoising and printing, so measure wall time separately. Inspect adjacent frames for flicker and missed edges. You can also compare both PNGs with the reference using [the image quality check](README.md#test-and-measure).

Run `blood test -k "feature edge budget" photo` to check the pilot, edge and fixed-budget rules.
