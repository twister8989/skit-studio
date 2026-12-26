# Local sparse survey

Turn an overlapping video or a [COLMAP text model](https://colmap.github.io/format.html) into a regular editable Skit document. Use the recovered cameras to check model alignment and the colored landmarks to place geometry. This is a sparse reference. You still supply real dimensions and model the surfaces.

## Build

From the workspace root, run the following commands.

```sh
blood build capture.main --release -o skit-capture
blood test capture
```

The importer requires only Blood and Skit's existing dependencies. The optional video step uses FFmpeg on PATH and pycolmap in a local Python environment. Neither is needed by the editor, renderer or MCP server.

## Recover poses locally

Keep media, sparse models and derived Skit files in a private directory outside the repository. All three can reveal the layout. Use a fixed zoom and move sideways with overlapping views. Reflections, moving subjects and pure rotation can prevent reconstruction.

```sh
python3 -m venv ~/.venvs/skit-capture
~/.venvs/skit-capture/bin/python -m pip install pycolmap==4.2.1
~/.venvs/skit-capture/bin/python capture/reconstruct.py ~/sample.mp4 ~/private-map --fps 2
```

Choose a new output directory. FFmpeg samples up to 180 frames at a maximum of 1600 pixels on the long edge. COLMAP uses a shared pinhole lens, CPU feature extraction and sequential matching. It saves the component with the most registered images. Extracted frames and the feature database are temporary. The model and camera metadata remain on disk.

Already have a binary reconstruction? Skip the video step and export the text tables.

```sh
mkdir ~/private-map
colmap model_converter --input_path sparse/0 --output_path ~/private-map --output_type TXT
```

## Set scale and import

Choose **one** calibration method. Replace the example values with your measurements.

```sh
# Points 41 and 44 in points3D.txt are 2 metres apart.
./skit-capture ~/private-map ~/survey.skit --distance 41 44 2.0

# Alternatively, one reconstruction unit is 0.1 metres.
./skit-capture ~/private-map ~/survey.skit --scale 0.1 --cell 0.03 --radius 50 --points 2000 --cameras 32
```

Both anchor IDs must refer to distinct positions with reprojection error at most 4 pixels. A monocular recording does not determine real scale automatically. The importer writes the document atomically and prints the output path and object counts as one JSON line.

* The lowest image ID defines the origin, with +Y up and −Z forward. Level the scene manually if the camera was tilted. **Views** contains cameras spaced across sorted image IDs (default 32, maximum 128). Select **View 1** if the first registered image ID is 1.
* **Survey points** contains colored boxes named by original point ID. Defaults keep points within 50 metres and 4 pixels of reprojection error. The first point in each 3 cm grid cell survives. If needed, the importer samples the survivors evenly in file order (default 2,000, maximum 8,192). Box side length equals cell size.
* The importer reads `cameras.txt`, `images.txt` and `points3D.txt` up to 64 MiB each. It approximates SIMPLE_PINHOLE, PINHOLE, SIMPLE_RADIAL, RADIAL and OPENCV lenses with a centered field of view across the shorter image dimension. For accurate alignment with distorted footage, use COLMAP's undistorted pinhole model and corresponding frames.
