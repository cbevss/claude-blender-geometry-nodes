"""Render chosen frames of a saved .blend in the given order, without playing the timeline.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python render_frames.py -- \
        --blend out/hero_baked.blend --frames 48,30 --out out/hero

With baked simulations the order does not matter; without a bake, a frame reached
by jumping shows the wrong simulation state.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy


def main() -> None:
    parser = argparse.ArgumentParser(description="Render listed frames of a .blend.")
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--frames", required=True, help="comma-separated, rendered in this order")
    parser.add_argument("--out", type=Path, required=True, help="path prefix for the PNG files")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    for frame in (int(f) for f in args.frames.split(",")):
        scene.frame_set(frame)
        scene.render.filepath = str(args.out.resolve()) + f"_{frame:04d}.png"
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
