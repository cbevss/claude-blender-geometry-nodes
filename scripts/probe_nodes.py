#!/usr/bin/env python3
"""Ask the running Blender what a geometry node is really called and what sockets it has.

    blender -b --factory-startup --python-exit-code 1 --python probe_nodes.py -- --list curve
    blender -b --factory-startup --python-exit-code 1 --python probe_nodes.py -- \
        --node FunctionNodeCompare --set data_type=VECTOR --json out/compare.json

Run it before writing a tree for a Blender version you have not used: node and
socket names change between releases, and this prints the current ones.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PREFIXES = ("GeometryNode", "FunctionNode", "ShaderNode")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Report node types and sockets from the running Blender.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", metavar="TEXT", help="list node types whose name contains TEXT")
    group.add_argument("--node", help="node type to inspect, e.g. GeometryNodeDistributePointsOnFaces")
    parser.add_argument("--set", action="append", default=[], metavar="PROP=VALUE",
                        help="set a node property first (changes which sockets exist)")
    parser.add_argument("--json", type=Path, help="also write the result to this file")
    return parser


def menu_choices(socket) -> list[str] | None:
    """Values a menu socket accepts. They are not in its RNA, only in the error for a wrong one."""
    try:
        socket.default_value = "?"
    except TypeError as problem:
        _, found, listed = str(problem).partition("not found in ")
        if found:
            return re.findall(r"'([^']*)'", listed)
    return None


def describe_socket(socket) -> dict:
    entry = {"name": socket.name, "identifier": socket.identifier, "type": socket.type,
             "idname": socket.bl_idname, "enabled": socket.enabled}
    value = getattr(socket, "default_value", None)
    if isinstance(value, (bool, int, float, str)):
        entry["default"] = value
    if socket.type == "MENU" and not socket.is_output:
        entry["choices"] = menu_choices(socket)
    return entry


def item_collections(node) -> dict:
    """Collections such as capture_items that must be filled before the node has sockets."""
    found = {}
    for prop in node.bl_rna.properties:
        if prop.type == "COLLECTION" and prop.identifier.endswith("_items"):
            new = getattr(node, prop.identifier).bl_rna.functions.get("new")
            found[prop.identifier] = [p.identifier for p in new.parameters if not p.is_output] if new else []
    return found


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import bpy
    except ImportError:
        print("probe_nodes: run this inside Blender: blender -b --python probe_nodes.py -- ...",
              file=sys.stderr)
        return 2
    if args.list is not None:
        needle = args.list.lower()
        result = {"blender": bpy.app.version_string, "nodes": sorted(
            n for n in dir(bpy.types) if n.startswith(PREFIXES) and needle in n.lower())}
    else:
        tree = bpy.data.node_groups.new("probe", "GeometryNodeTree")
        try:
            node = tree.nodes.new(args.node)
        except RuntimeError as problem:
            print(f"probe_nodes: {problem}", file=sys.stderr)
            return 1
        for assignment in args.set:
            name, _, value = assignment.partition("=")
            try:
                current = getattr(node, name)
                if isinstance(current, bool):
                    value = value.lower() in ("1", "true", "yes")
                elif isinstance(current, int):
                    value = int(value)
                setattr(node, name, value)
            except (AttributeError, TypeError, ValueError) as problem:
                print(f"probe_nodes: cannot set {assignment!r}: {problem}", file=sys.stderr)
                return 1
        shared = {p.identifier for p in bpy.types.Node.bl_rna.properties}
        enums = {p.identifier: {"value": getattr(node, p.identifier),
                                "choices": [i.identifier for i in p.enum_items]}
                 for p in node.bl_rna.properties if p.type == "ENUM" and p.identifier not in shared}
        result = {"blender": bpy.app.version_string, "node": args.node, "enum_properties": enums,
                  "item_collections": item_collections(node),
                  "inputs": [describe_socket(s) for s in node.inputs],
                  "outputs": [describe_socket(s) for s in node.outputs]}
    text = json.dumps(result, indent=2)
    print(text)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    code = main(argv)
    if code:
        sys.exit(code)
