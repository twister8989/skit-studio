"""Measure same-size PNGs against a reference, with optional LDR-FLIP."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def load(path):
    with Image.open(path) as src:
        if src.format != "PNG" or src.mode not in ("RGB", "RGBA"):
            raise ValueError(f"Expected an RGB or RGBA PNG at {path}")
        if src.mode == "RGBA" and src.getextrema()[3] != (255, 255):
            raise ValueError(f"Expected an opaque PNG at {path}")
        return np.asarray(src, dtype=np.float32)[:, :, :3].copy()


def measure(reference, candidate, flip):
    test = load(candidate)
    if test.shape != reference.shape:
        raise ValueError(f"Dimensions differ for {candidate}. Use matching camera and resolution.")
    delta = test - reference
    report = dict(file=str(candidate), mae=float(np.abs(delta).mean()),
                  rmse=float(np.sqrt(np.mean(delta**2))), bias=float(delta.mean()),
                  p95=float(np.percentile(np.abs(delta), 95)))
    if flip:
        from flip_evaluator import evaluate
        _, score, _ = evaluate(reference/255, test/255, "LDR", inputsRGB=True,
                               applyMagma=False, parameters={"ppd": 67.0})
        report["mean_ldr_flip_67ppd"] = float(score)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidates", nargs="+", type=Path)
    parser.add_argument("--flip", action="store_true", help="Requires flip-evaluator")
    args = parser.parse_args()
    ref = load(args.reference)
    print(json.dumps(dict(reference=str(args.reference), width=ref.shape[1], height=ref.shape[0],
                          units="8-bit sRGB channel levels, FLIP unitless",
                          images=[measure(ref, path, args.flip) for path in args.candidates]), indent=2))
