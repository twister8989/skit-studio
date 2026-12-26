# Light a shot with a local panorama

Preview and Cinema can use one equirectangular Radiance HDR file for the background, reflections and bounced light. A single settings file can look like this.

```json
{
  "camera": "three_quarter",
  "hdri": "studio_small_08_1k.hdr",
  "hdriHeading": 90,
  "environment": 0.8,
  "lights": []
}
```

For example, get the 1K HDR version of [Studio Small 08 from Poly Haven](https://polyhaven.com/a/studio_small_08) ([CC0](https://polyhaven.com/license)). Save the settings as `studio.json`, put the panorama in the working directory and run

```sh
./skit-photo examples/robot-1.skit studio.json lit.png preview
```

- `hdri` accepts an absolute path or one relative to the working directory. Skit reads the local file once on the first traced frame and keeps the decoded pixels in memory for the session. Draft skips this step.
- `hdriHeading` rotates the light and background together. Zero degrees puts the middle of the panorama toward −Z. Positive 90 degrees turns that part of the panorama toward +X.
- `environment` is the linear brightness multiplier. With an HDRI it defaults to 1, and the separate `sun` defaults to 0. Use `lights: []` to disable document lamps. Remove `hdri` to restore the original procedural sky and defaults.
- Choose a 2:1 image up to 4096 × 2048 pixels and 40 MiB. RGBE flat pixels and planar run-length encoding in standard `-Y +X` orientation are supported. A 1K file takes about 6 MiB decoded and is a good choice for fast iteration. EXR and old-style repeat packets are unsupported.
- A traced ray samples the map when it escapes the scene. Use a depth of at least 2 for the light to reach opaque surfaces. Small, intense lights in a panorama may need extra samples. The renderer currently samples bounce directions without a separate importance distribution for the panorama.
