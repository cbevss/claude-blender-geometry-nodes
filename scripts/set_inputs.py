#!/usr/bin/env python3
"""List and set geometry node modifier inputs in a .blend file by their visible names.

    blender -b --factory-startup --python-exit-code 1 --python set_inputs.py -- \
        --blend scene.blend --object Scatter --list
    blender -b --factory-startup --python-exit-code 1 --python set_inputs.py -- \
        --blend scene.blend --object GridWave --set Amplitude=1.4 \
        --keyframe Speed=1:0.5 --keyframe Speed=48:2.0 --out scene_v2.blend

Datablock inputs (object, collection, material, image) take the datablock's name.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DATABLOCKS = {"NodeSocketObject": "objects", "NodeSocketCollection": "collections",
              "NodeSocketMaterial": "materials", "NodeSocketImage": "images"}


def parse_value(raw: str) -> object:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def parse_set(text: str) -> tuple[str, object]:
    name, sep, raw = text.partition("=")
    if not sep or not name:
        raise ValueError(f"--set expects NAME=VALUE, got {text!r}")
    return name, parse_value(raw)


def parse_keyframe(text: str) -> tuple[str, float, object]:
    name, sep, rest = text.partition("=")
    frame, colon, raw = rest.partition(":")
    if not sep or not colon or not name:
        raise ValueError(f"--keyframe expects NAME=FRAME:VALUE, got {text!r}")
    return name, float(frame), parse_value(raw)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="List or set geometry node modifier inputs by name.")
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--object", required=True)
    parser.add_argument("--modifier", help="modifier name (default: the first geometry nodes modifier)")
    parser.add_argument("--list", action="store_true", help="print the inputs as JSON")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--keyframe", action="append", default=[], metavar="NAME=FRAME:VALUE")
    parser.add_argument("--out", type=Path, help="save to this file (default: leave the input unchanged)")
    return parser


def resolve(bpy, socket, value):
    collection = DATABLOCKS.get(socket.bl_socket_idname)
    if collection is None or value is None:
        return value
    block = getattr(bpy.data, collection).get(str(value))
    if block is None:
        raise ValueError(f"no datablock named {value!r} in bpy.data.{collection}")
    return block


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        sets = [parse_set(s) for s in args.set]
        keys = [parse_keyframe(k) for k in args.keyframe]
        if not args.blend.is_file():
            raise ValueError(f"no such file: {args.blend}")
    except ValueError as problem:
        print(f"set_inputs: {problem}", file=sys.stderr)
        return 2
    try:
        import bpy
    except ImportError:
        print("set_inputs: run this inside Blender: blender -b --python set_inputs.py -- ...",
              file=sys.stderr)
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gnkit

    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    obj = bpy.data.objects.get(args.object)
    if obj is None:
        print(f"set_inputs: no object {args.object!r}; have {sorted(bpy.data.objects.keys())}",
              file=sys.stderr)
        return 1
    modifiers = [m for m in obj.modifiers if m.type == "NODES" and m.node_group]
    if args.modifier:
        modifiers = [m for m in modifiers if m.name == args.modifier]
    if not modifiers:
        print(f"set_inputs: {obj.name} has no matching geometry nodes modifier", file=sys.stderr)
        return 1
    modifier = modifiers[0]
    group = modifier.node_group
    try:
        for name, value in sets:
            gnkit.set_input(obj, modifier, name,
                            resolve(bpy, gnkit.interface_socket(group, name), value))
        for name, frame, value in keys:
            gnkit.keyframe_input(obj, modifier, name,
                                 resolve(bpy, gnkit.interface_socket(group, name), value), frame)
        if args.list:
            rows = []
            for socket in gnkit.interface_sockets(group):
                if socket.socket_type == "NodeSocketGeometry":
                    continue
                value = gnkit.get_input(modifier, socket.name)
                if isinstance(value, bpy.types.ID):
                    value = value.name
                row = {"name": socket.name, "identifier": socket.identifier,
                       "type": socket.socket_type, "value": value}
                for key, attr in (("min", "min_value"), ("max", "max_value")):
                    if hasattr(socket, attr) and socket.socket_type in ("NodeSocketFloat", "NodeSocketInt"):
                        row[key] = getattr(socket, attr)
                rows.append(row)
            print("INPUTS " + json.dumps(rows))
    except (gnkit.TreeError, ValueError) as problem:
        print(f"set_inputs: {problem}", file=sys.stderr)
        return 1
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.out.resolve()))
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    code = main(argv)
    if code:
        sys.exit(code)
