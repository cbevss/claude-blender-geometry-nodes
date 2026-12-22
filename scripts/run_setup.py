#!/usr/bin/env python3
"""Build a bundled geometry node setup, drive its inputs, measure it and render it.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python run_setup.py -- \
        --setup grid-wave --frames 1,7,13 --render out/grid.png --report out/grid.json

Presets are JSON files:

    {"setup": "scatter",
     "inputs": {"Density": 120, "Clear Radius": 0.9},
     "keyframes": {"Growth": [[1, 0.0], [48, 1.0]]},
     "clear_object": "product-block"}

`python run_setup.py --help` works without Blender.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

SETUPS = ("grid-wave", "scatter", "growth", "motes", "tower")
PRESET_KEYS = {"setup", "description", "inputs", "keyframes", "clear_object"}


def parse_frames(text: str) -> list[int]:
    """"1,5,9", "1-24" or "1-48:2" to a sorted list of frame numbers."""
    frames: set[int] = set()
    for part in text.split(","):
        span, _, step = part.strip().partition(":")
        first, dash, last = span.partition("-")
        if not first.isdigit() or (dash and not last.isdigit()) or (step and not step.isdigit()):
            raise ValueError(f"bad frame specification {part!r}")
        lo, hi, stride = int(first), int(last) if dash else int(first), int(step) if step else 1
        if hi < lo or stride < 1:
            raise ValueError(f"bad frame range {part!r}")
        frames.update(range(lo, hi + 1, stride))
    return sorted(frames)


def load_preset(path: Path) -> dict:
    preset = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(preset, dict):
        raise ValueError("a preset is a JSON object")
    unknown = set(preset) - PRESET_KEYS
    if unknown:
        raise ValueError(f"unknown preset keys {sorted(unknown)}; allowed {sorted(PRESET_KEYS)}")
    if preset.get("setup") not in SETUPS:
        raise ValueError(f"preset 'setup' must be one of {list(SETUPS)}")
    for name, keys in preset.get("keyframes", {}).items():
        if not keys or any(len(k) != 2 for k in keys):
            raise ValueError(f"keyframes for {name!r} must be a list of [frame, value] pairs")
    if preset.get("clear_object") not in (None, "product-block"):
        raise ValueError("clear_object must be 'product-block'")
    return preset


def parse_assignment(text: str) -> tuple[str, object]:
    name, sep, raw = text.partition("=")
    if not sep or not name:
        raise ValueError(f"--set expects NAME=VALUE, got {text!r}")
    try:
        return name, json.loads(raw)
    except json.JSONDecodeError:
        return name, raw


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build, drive, measure and render a geometry node setup.")
    parser.add_argument("--setup", choices=SETUPS, help="which setup to build (or take it from --preset)")
    parser.add_argument("--preset", type=Path, help="JSON preset with inputs and keyframes")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                        help="override one modifier input by name; VALUE is JSON")
    parser.add_argument("--frames", default="1", help='frames to evaluate, e.g. "1", "1,12,24", "1-48:2"')
    parser.add_argument("--render", type=Path, help="PNG path; several frames get a _0001 suffix")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--report", type=Path, help="write measured counts per frame as JSON")
    parser.add_argument("--save", type=Path, help="save the scene as a .blend file")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        preset = load_preset(args.preset) if args.preset else {}
        setup = args.setup or preset.get("setup")
        if setup is None:
            raise ValueError("give --setup or --preset")
        if args.setup and preset and args.setup != preset["setup"]:
            raise ValueError(f"--setup {args.setup} does not match the preset's {preset['setup']}")
        frames = parse_frames(args.frames)
        overrides = dict(parse_assignment(a) for a in args.set)
    except (ValueError, OSError) as problem:
        print(f"run_setup: {problem}", file=sys.stderr)
        return 2
    try:
        import bpy
    except ImportError:
        print("run_setup: run this inside Blender: blender -b --python run_setup.py -- ...", file=sys.stderr)
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gnkit
    import setups
    import stage

    stage.empty_scene()
    scene = bpy.context.scene
    scene.render.fps = 24
    last_key = max((frame for keys in preset.get("keyframes", {}).values() for frame, _ in keys), default=1)
    scene.frame_start, scene.frame_end = 1, int(max(frames[-1], last_key))
    obj, modifier = setups.BUILDERS[setup]()
    stage.build(setup, width=args.width, height=args.height, samples=args.samples)
    if preset.get("clear_object") == "product-block":
        gnkit.set_input(obj, modifier, "Clear Object", stage.add_product_block())

    for name, value in {**preset.get("inputs", {}), **overrides}.items():
        gnkit.set_input(obj, modifier, name, value)
    for name, keys in preset.get("keyframes", {}).items():
        if name in overrides:
            continue
        for frame, value in keys:
            gnkit.keyframe_input(obj, modifier, name, value, frame)

    report = {"setup": setup, "blender": bpy.app.version_string, "frames": []}
    # A simulation zone only advances one frame at a time, so walk every frame
    # from the start and do the requested work as each one is reached.
    walk = range(scene.frame_start, frames[-1] + 1) if setup == "motes" else frames
    for frame in walk:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        if frame not in frames:
            continue
        started = time.perf_counter()
        measured = gnkit.evaluate(obj)
        row = {"frame": frame, **measured, "bounds": gnkit.bounds(obj)}
        depsgraph = bpy.context.evaluated_depsgraph_get()
        geometry = obj.evaluated_get(depsgraph).evaluated_geometry()
        mesh, cloud = geometry.mesh, geometry.pointcloud
        if mesh is not None and len(mesh.vertices):
            row["max_z"] = max(v.co.z for v in mesh.vertices)
        if cloud is not None and len(cloud.points):
            z = [p.co.z for p in cloud.points]
            row.update(max_z=max(z), mean_z=sum(z) / len(z), min_z=min(z))
        if args.render:
            target = args.render
            if len(frames) > 1:
                target = target.with_name(f"{target.stem}_{frame:04d}{target.suffix}")
            target.parent.mkdir(parents=True, exist_ok=True)
            scene.render.filepath = str(target.resolve())
            bpy.ops.render.render(write_still=True)
            row["render"] = target.name
            row["render_seconds"] = round(time.perf_counter() - started, 1)
        report["frames"].append(row)
        print("FRAME", json.dumps(row), flush=True)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save.resolve()))
    warnings = [w for row in report["frames"] for w in row["warnings"]]
    if any(w.startswith("ERROR") for w in warnings):
        print(f"run_setup: node errors: {sorted(set(warnings))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    code = main(argv)
    if code:
        sys.exit(code)
