"""Run FFmpeg and COLMAP locally. Export one text model for skit-capture."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import pycolmap as colmap


def reconstruct(video, output, fps):
    if not video.is_file() or not 0 < fps <= 30:
        raise SystemExit("Expected a local video file and a sample rate in (0, 30].")
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        root = Path(scratch)
        images = root / "images"
        images.mkdir()
        db = root / "frames.db"
        sparse = root / "sparse"
        sparse.mkdir()
        subprocess.run([
            "ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file",
            "-i", str(video.resolve()), "-map", "0:v:0", "-an", "-sn",
            "-vf", f"fps={fps},scale='min(1600,iw)':'min(1600,ih)':force_original_aspect_ratio=decrease",
            "-frames:v", "180", "-q:v", "2", str(images / "%05d.jpg"),
        ], check=True)
        if len(list(images.glob("*.jpg"))) < 4:
            raise SystemExit("Use a longer clip or a higher --fps.")
        colmap.extract_features(
            db, images, camera_mode=colmap.CameraMode.SINGLE,
            reader_options=colmap.ImageReaderOptions(camera_model="SIMPLE_PINHOLE"),
            extraction_options=colmap.FeatureExtractionOptions(num_threads=2),
            device=colmap.Device.cpu,
        )
        colmap.match_sequential(
            db, matching_options=colmap.FeatureMatchingOptions(num_threads=2),
            pairing_options=colmap.SequentialPairingOptions(loop_detection=False),
            device=colmap.Device.cpu,
        )
        options = colmap.IncrementalPipelineOptions(min_model_size=3, num_threads=2, random_seed=0)
        maps = colmap.incremental_mapping(db, images, sparse, options=options)
        if not maps:
            raise SystemExit("COLMAP could not recover camera motion. Try more overlap and sideways motion.")
        best = max(maps.values(), key=lambda m: m.num_reg_images())
        best.write_text(output)
        print(f"Saved {best.num_reg_images()} cameras and {best.num_points3D()} points in {output}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument("output", type=Path, help="New private directory for sparse model files")
    cli.add_argument("--fps", type=float, default=2.0, help="Samples per second, up to 180 frames")
    args = cli.parse_args()
    reconstruct(args.video, args.output, args.fps)
