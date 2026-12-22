"""Compose one product shot from three of the bundled setups and save it for baking.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python hero_shot.py -- --save out/hero.blend

The product is ringed by a Poisson pebble field (clear zone follows the block), a
vine grows around it, and a simulation zone drops warm motes through the frame.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import gnkit  # noqa: E402
import setups  # noqa: E402
import stage  # noqa: E402

END = 48


def build(args) -> None:
    stage.empty_scene()
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, END

    product = stage.add_product_block()

    ground, scatter = setups.build_scatter()
    gnkit.set_input(ground, scatter, "Clear Object", product)
    gnkit.set_input(ground, scatter, "Clear Radius", 1.15)

    vine, growth = setups.build_growth()
    # Finished by frame 36 so the last twelve frames can hold on the complete form.
    gnkit.keyframe_input(vine, growth, "Growth", 0.0, 1)
    gnkit.keyframe_input(vine, growth, "Growth", 1.0, 36)

    dust, motes = setups.build_motes()
    for name, value in {"Count": 260, "Radius": 0.012, "Extent": 4.0, "Height": 1.4,
                        "Depth": 1.6, "Gravity": 1.2, "Wind": 3.0}.items():
        gnkit.set_input(dust, motes, name, value)

    stage.build("growth", width=args.width, height=args.height, samples=args.samples)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the combined product shot.")
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--samples", type=int, default=48)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    build(args)
    args.save.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.save.resolve()))


if __name__ == "__main__":
    main()
