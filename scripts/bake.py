#!/usr/bin/env python3
"""Bake the simulation zones and Bake nodes of one geometry nodes modifier, headless.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python bake.py -- \
        --blend motes.blend --object Motes --frames 1-48 --out motes_baked.blend \
        --report out/bake.json

The .blend is saved to --out first, so a relative bake directory resolves next
to it. After baking, the saved file is reopened, the last frame is evaluated
directly (without playing the frames before it) and compared with the value
measured during the bake session. That is what a render farm does.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def parse_range(text: str) -> tuple[int, int]:
    first, dash, last = text.partition("-")
    if not (first.isdigit() and dash and last.isdigit()) or int(last) < int(first):
        raise ValueError(f"--frames expects START-END, got {text!r}")
    return int(first), int(last)


def directory_stats(path: Path) -> dict:
    files = [p for p in path.rglob("*") if p.is_file()] if path.is_dir() else []
    return {"files": len(files), "bytes": sum(p.stat().st_size for p in files)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bake a geometry nodes modifier's bakes and verify them.")
    parser.add_argument("--blend", type=Path, required=True, help="input .blend (not modified)")
    parser.add_argument("--object", required=True)
    parser.add_argument("--modifier")
    parser.add_argument("--frames", required=True, help="START-END")
    parser.add_argument("--target", choices=("disk", "packed"), default="disk")
    parser.add_argument("--directory", default="bake", help="bake folder relative to --out (disk target)")
    parser.add_argument("--out", type=Path, required=True, help="where to save the baked .blend")
    parser.add_argument("--report", type=Path)
    return parser


def measure(bpy, obj) -> dict:
    """Element counts and position summary of everything the tree outputs, instances included."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    geometry = obj.evaluated_get(depsgraph).evaluated_geometry()
    positions = []
    counts = {}
    if geometry.mesh is not None:
        counts["mesh_verts"] = len(geometry.mesh.vertices)
        positions += [tuple(v.co) for v in geometry.mesh.vertices]
    if geometry.pointcloud is not None:
        counts["points"] = len(geometry.pointcloud.points)
        positions += [tuple(p.co) for p in geometry.pointcloud.points]
    if geometry.curves is not None:
        counts["curve_points"] = len(geometry.curves.points)
        positions += [tuple(p.position) for p in geometry.curves.points]
    instances = geometry.instances_pointcloud()
    if instances is not None:
        counts["instances"] = len(instances.points)
        positions += [tuple(p.co) for p in instances.points]
    result = {"count": len(positions), **{k: v for k, v in counts.items() if v}}
    if positions:
        axes = list(zip(*positions))
        result["mean"] = [round(sum(a) / len(a), 6) for a in axes]
        result["min"] = [round(min(a), 6) for a in axes]
        result["max"] = [round(max(a), 6) for a in axes]
    return result


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        start, end = parse_range(args.frames)
        if not args.blend.is_file():
            raise ValueError(f"no such file: {args.blend}")
    except ValueError as problem:
        print(f"bake: {problem}", file=sys.stderr)
        return 2
    try:
        import bpy
    except ImportError:
        print("bake: run this inside Blender: blender -b --python bake.py -- ...", file=sys.stderr)
        return 2

    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out = args.out.resolve()
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    obj = bpy.data.objects.get(args.object)
    if obj is None:
        print(f"bake: no object {args.object!r}", file=sys.stderr)
        return 1
    modifier = next((m for m in obj.modifiers if m.type == "NODES" and
                     (args.modifier is None or m.name == args.modifier)), None)
    if modifier is None:
        print(f"bake: {obj.name} has no matching geometry nodes modifier", file=sys.stderr)
        return 1
    name = modifier.name
    # The bake operator polls for an active object even though it takes a session_uid.
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    scene = bpy.context.scene
    # Only widen the scene range: the shot may be longer than the part being baked.
    scene.frame_start, scene.frame_end = min(scene.frame_start, start), max(scene.frame_end, end)
    scene.frame_set(start)
    bpy.context.view_layer.update()
    bake_ids = [b.bake_id for b in modifier.bakes]
    if not bake_ids:
        print(f"bake: {name} has no simulation zone or Bake node", file=sys.stderr)
        return 1

    modifier.bake_target = "DISK" if args.target == "disk" else "PACKED"
    modes = []
    for bake_id in bake_ids:
        # Fetch the entry again each time: the collection is rebuilt by Blender.
        entry = next(b for b in obj.modifiers[name].bakes if b.bake_id == bake_id)
        # A Bake node set to Still caches one frame of a static branch; leave that choice alone.
        if entry.node is None or entry.node.bl_idname != "GeometryNodeBake":
            entry.bake_mode = "ANIMATION"
        modes.append(entry.bake_mode)
        entry.use_custom_simulation_frame_range = True
        entry.frame_start, entry.frame_end = start, end
        if args.target == "disk":
            entry.use_custom_path = True
            entry.directory = f"//{args.directory}/{bake_id}"
        result = bpy.ops.object.geometry_node_bake_single(
            session_uid=obj.session_uid, modifier_name=name, bake_id=bake_id)
        if result != {"FINISHED"}:
            print(f"bake: bake {bake_id} returned {sorted(result)}", file=sys.stderr)
            return 1

    scene.frame_set(end)
    baked = measure(bpy, obj)
    bpy.ops.wm.save_as_mainfile(filepath=str(out))

    # Reopen and jump straight to the last frame, as a render farm would.
    bpy.ops.wm.open_mainfile(filepath=str(out))
    bpy.context.scene.frame_set(end)
    bpy.context.view_layer.update()
    reread = measure(bpy, bpy.data.objects[args.object])
    disk = directory_stats(out.parent / args.directory) if args.target == "disk" else None
    matches = baked == reread and baked["count"] > 0
    report = {"blender": bpy.app.version_string, "object": args.object, "modifier": name,
              "bakes": len(bake_ids), "modes": modes, "frames": [start, end], "target": args.target,
              "disk": disk, "blend_bytes": out.stat().st_size,
              "during_bake": baked, "after_reopen": reread, "matches": matches}
    print("BAKE " + json.dumps(report))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not baked["count"]:
        print(f"bake: {args.object} outputs no geometry on frame {end}, so the bake proves nothing", file=sys.stderr)
        return 1
    if not matches:
        print("bake: the reopened file does not reproduce the baked frame", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    code = main(argv)
    if code:
        sys.exit(code)
