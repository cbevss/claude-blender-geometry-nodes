#!/usr/bin/env python3
"""Turn rendered PNG frames into a looping GIF, or a render into a compact JPEG.

    python make_previews.py gif out/basic/wave_00*.png --width 400 --out wave.gif
    python make_previews.py still out/intermediate/scatter.png --out scatter.jpg

Frames are used in the order of their file names. Needs Pillow.
"""
from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path


def expand(patterns: list[str]) -> list[Path]:
    """Expand wildcards ourselves, so the command also works in shells that do not."""
    found: list[str] = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        if not matches:
            raise ValueError(f"no file matches {pattern!r}")
        found.extend(matches)
    return [Path(p) for p in found]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Make preview files from rendered frames.")
    sub = parser.add_subparsers(dest="command", required=True)
    gif = sub.add_parser("gif", help="looping GIF with one shared palette")
    gif.add_argument("frames", nargs="+")
    gif.add_argument("--width", type=int, default=400)
    gif.add_argument("--fps", type=float, default=24.0)
    gif.add_argument("--hold", type=float, default=0.0, help="extra seconds on the last frame")
    gif.add_argument("--colours", type=int, default=128)
    gif.add_argument("--out", type=Path, required=True)
    still = sub.add_parser("still", help="JPEG no wider than --width")
    still.add_argument("frames", nargs=1)
    still.add_argument("--width", type=int, default=960)
    still.add_argument("--quality", type=int, default=88)
    still.add_argument("--out", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        from PIL import Image
    except ImportError:
        print("make_previews: install Pillow (python -m pip install pillow)", file=sys.stderr)
        return 2
    try:
        paths = expand(args.frames)
    except ValueError as problem:
        print(f"make_previews: {problem}", file=sys.stderr)
        return 2

    def load(path: Path):
        image = Image.open(path).convert("RGB")
        if image.width <= args.width:
            return image
        height = round(image.height * args.width / image.width)
        return image.resize((args.width, height), Image.LANCZOS)

    images = [load(p) for p in paths]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.command == "still":
        images[0].save(args.out, "JPEG", quality=args.quality, optimize=True, progressive=True)
    else:
        # One palette built from every frame stops colours flickering between frames.
        # Median cut spends it on the background and leaves a small subject one flat colour.
        width, height = images[0].size
        strip = Image.new("RGB", (width, height * len(images)))
        for index, image in enumerate(images):
            strip.paste(image, (0, index * height))
        palette = strip.quantize(colors=args.colours, method=Image.Quantize.MAXCOVERAGE, kmeans=3)
        frames = [i.quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG) for i in images]
        # GIF stores delays in hundredths of a second.
        durations = [max(20, round(100 / args.fps) * 10)] * len(frames)
        durations[-1] += round(args.hold * 1000)
        frames[0].save(args.out, save_all=True, append_images=frames[1:], duration=durations,
                       loop=0, optimize=True)
    print(f"{args.out.name}: {args.out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
