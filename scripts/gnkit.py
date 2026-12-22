"""Build and drive geometry node trees from Python by name.

Import it from a script that runs inside Blender:

    import sys; sys.path.insert(0, "path/to/scripts")
    import gnkit

Design rules, each of which prevents a real failure:

* Sockets are found by their visible name among *enabled* sockets, never by a
  hard-coded index or identifier: identifiers change between releases.
* Node properties that change the socket list (data_type, operation, mode) are
  set before any input is touched.
* Rebuilding a group keeps its interface items, so modifier values and keyframes
  survive a second run of the build script.
* Nothing holds a `modifier.properties.inputs.X` reference across an interface
  edit; Blender rebuilds those structs and a stale one can crash the process.
"""
from __future__ import annotations

import bpy
from mathutils import Vector

SOCKET_TYPES = {
    "float": "NodeSocketFloat", "int": "NodeSocketInt", "bool": "NodeSocketBool",
    "vector": "NodeSocketVector", "color": "NodeSocketColor", "rotation": "NodeSocketRotation",
    "matrix": "NodeSocketMatrix", "string": "NodeSocketString", "menu": "NodeSocketMenu",
    "geometry": "NodeSocketGeometry", "object": "NodeSocketObject",
    "collection": "NodeSocketCollection", "material": "NodeSocketMaterial",
    "image": "NodeSocketImage",
}
# Socket.type values that Blender converts into one another across a link.
_NUMERIC = {"VALUE", "INT", "BOOLEAN", "VECTOR", "RGBA"}
_ROTATION_PAIRS = ({"ROTATION", "MATRIX"}, {"ROTATION", "VECTOR"})  # a matrix does not convert to a vector


class TreeError(RuntimeError):
    """A tree could not be built or driven; the message says what to change."""


# ---------------------------------------------------------------- interface

def ensure_group(name: str, *, is_modifier: bool = True):
    """Return the geometry node group called `name`, emptied of nodes but keeping its interface."""
    group = bpy.data.node_groups.get(name)
    if group is None:
        group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    elif group.bl_idname != "GeometryNodeTree":
        raise TreeError(f"node group {name!r} exists and is a {group.bl_idname}")
    group.nodes.clear()
    group.is_modifier = is_modifier
    return group


def interface_sockets(group, in_out: str = "INPUT") -> list:
    return [i for i in group.interface.items_tree if i.item_type == "SOCKET" and i.in_out == in_out]


def interface_socket(group, name: str, in_out: str = "INPUT"):
    found = [s for s in interface_sockets(group, in_out) if s.name == name]
    if len(found) != 1:
        names = [s.name for s in interface_sockets(group, in_out)]
        raise TreeError(f"{group.name}: {len(found)} {in_out.lower()} sockets named {name!r}; have {names}")
    return found[0]


def declare_interface(group, inputs: list[dict], outputs: list[dict]) -> None:
    """Make the interface match the declaration, reusing sockets that already fit.

    Each entry is {"name", "type"} plus optional "default", "min", "max",
    "subtype", "description", "panel". A socket with the same name, direction
    and type is kept (so its identifier, and everything keyed to it, survives);
    anything not declared is removed. The order follows the declaration, with
    sockets outside panels above the panels.
    """
    interface = group.interface
    wanted = [(e, "INPUT") for e in inputs] + [(e, "OUTPUT") for e in outputs]
    keep, added = [], []
    for entry, in_out in wanted:
        kind = SOCKET_TYPES[entry["type"]]
        match = next((s for s in interface_sockets(group, in_out)
                      if s.name == entry["name"] and s.bl_socket_idname.startswith(kind)
                      and s.identifier not in keep), None)
        if match is None:
            match = interface.new_socket(entry["name"], in_out=in_out, socket_type=kind)
            if in_out == "INPUT" and "default" in entry:
                added.append(entry)
        keep.append(match.identifier)
    for item in list(interface.items_tree):
        if item.item_type == "SOCKET" and item.identifier not in keep:
            interface.remove(item)
    for entry, identifier in zip([w[0] for w in wanted], keep):
        socket = _by_identifier(interface, identifier)
        # Subtype first: changing it can reset the limits.
        for key, attr in (("subtype", "subtype"), ("min", "min_value"), ("max", "max_value"),
                          ("default", "default_value"), ("description", "description")):
            if key in entry:
                setattr(socket, attr, entry[key])
    _arrange(interface, wanted, keep)
    # Modifiers already using the group picked up a new input while its default
    # was still zero, and later changes to a default never reach them.
    users = [(o, m) for o in bpy.data.objects for m in o.modifiers
             if m.type == "NODES" and m.node_group == group] if added else []
    for obj, modifier in users:
        for entry in added:
            set_input(obj, modifier, entry["name"], entry["default"])


def _by_identifier(interface, identifier: str):
    return next(i for i in interface.items_tree
                if i.item_type == "SOCKET" and i.identifier == identifier)


def _panel(interface, name: str):
    return next((i for i in interface.items_tree if i.item_type == "PANEL" and i.name == name), None)


def _arrange(interface, wanted: list, identifiers: list[str]) -> None:
    """Put sockets into their panels and in declaration order.

    Reused sockets keep their old position and new ones are appended, so without
    this a rebuilt group could end up with its Geometry input last. Blender shows
    sockets outside panels above the panels. Items are fetched again before each
    move because the item list is rebuilt.
    """
    layout: dict = {None: []}
    for (entry, in_out), identifier in zip(wanted, identifiers):
        layout.setdefault(entry.get("panel"), []).append((in_out, identifier))
    layout[None].sort(key=lambda pair: pair[0] != "OUTPUT")  # outputs first, as Blender lists them
    for name in [i.name for i in interface.items_tree if i.item_type == "PANEL"]:
        if name not in layout:
            interface.remove(_panel(interface, name), move_content_to_parent=True)
    names = [n for n in layout if n is not None]
    for name in names:
        if _panel(interface, name) is None:
            interface.new_panel(name, default_closed=False)
    root = next((i.parent for i in interface.items_tree if i.parent.index == -1), None)
    for name, members in layout.items():
        for _, identifier in members:
            socket = _by_identifier(interface, identifier)
            parent = root if name is None else _panel(interface, name)
            if socket.parent.index != parent.index:
                interface.move_to_parent(socket, parent, len(parent.interface_items))
    # Moving each item to the front, last one first, leaves them in order.
    for name in reversed(names):
        interface.move(_panel(interface, name), 0)
    for members in layout.values():
        for _, identifier in reversed(members):
            interface.move(_by_identifier(interface, identifier), 0)


# ---------------------------------------------------------------- nodes

def socket_of(node, key, *, outputs: bool = False):
    """Find an enabled socket by name, "Name#2" for a repeated name, or position."""
    sockets = [s for s in (node.outputs if outputs else node.inputs)
               if s.enabled and s.bl_idname != "NodeSocketVirtual"]
    if isinstance(key, int):
        if -len(sockets) <= key < len(sockets):
            return sockets[key]
    else:
        name, _, ordinal = key.partition("#")
        named = [s for s in sockets if s.name == name]
        index = int(ordinal) - 1 if ordinal else 0
        if index < len(named):
            return named[index]
    side = "output" if outputs else "input"
    raise TreeError(f"{node.bl_idname} has no enabled {side} {key!r}; enabled: {[s.name for s in sockets]}")


def compatible(source, target) -> bool:
    a, b = source.type, target.type
    if a == b or "CUSTOM" in (a, b):
        return True
    return (a in _NUMERIC and b in _NUMERIC) or {a, b} in _ROTATION_PAIRS


class Tree:
    """Thin builder over one node group."""

    def __init__(self, group):
        self.group = group
        self._input_node = None
        self._output_node = None

    def add(self, idname: str, inputs: dict | None = None, *, label: str | None = None, **props):
        """Add a node, set its properties, then link or set its inputs."""
        node = self.group.nodes.new(idname)
        if label:
            node.label = label
        for key, value in props.items():
            if not hasattr(node, key):
                raise TreeError(f"{idname} has no property {key!r}")
            setattr(node, key, value)
        for key, value in (inputs or {}).items():
            self.feed(node, key, value)
        return node

    def feed(self, node, key, value) -> None:
        """Link `value` into an input if it is a socket (or list of sockets), else set the constant."""
        target = socket_of(node, key)
        if isinstance(value, bpy.types.NodeSocket):
            self.link(value, target)
        elif isinstance(value, list) and value and isinstance(value[0], bpy.types.NodeSocket):
            # A multi-input socket draws the most recent link first.
            for source in reversed(value):
                self.link(source, target)
        else:
            target.default_value = value

    def link(self, source, target) -> None:
        if not compatible(source, target):
            raise TreeError(f"cannot link {source.node.bl_idname}.{source.name} ({source.type}) "
                            f"to {target.node.bl_idname}.{target.name} ({target.type})")
        self.group.links.new(source, target)

    def out(self, node, key=0):
        return socket_of(node, key, outputs=True)

    # group boundary ------------------------------------------------------
    def input(self, name: str):
        if self._input_node is None:
            self._input_node = self.group.nodes.new("NodeGroupInput")
        return socket_of(self._input_node, name, outputs=True)

    def output(self, name: str, source) -> None:
        if self._output_node is None:
            self._output_node = self.group.nodes.new("NodeGroupOutput")
            self._output_node.is_active_output = True
        self.link(source, socket_of(self._output_node, name))

    # common field nodes --------------------------------------------------
    def math(self, operation: str, a, b=None, c=None, *, label: str | None = None):
        node = self.add("ShaderNodeMath", operation=operation, label=label)
        for index, value in enumerate(v for v in (a, b, c) if v is not None):
            self.feed(node, index, value)
        return self.out(node)

    def vmath(self, operation: str, a, b=None, *, scale=None, label: str | None = None):
        node = self.add("ShaderNodeVectorMath", operation=operation, label=label)
        self.feed(node, 0, a)
        if b is not None:
            self.feed(node, 1, b)
        if scale is not None:
            self.feed(node, "Scale", scale)
        return self.out(node, "Value" if operation in ("LENGTH", "DISTANCE", "DOT_PRODUCT") else "Vector")

    def combine(self, x=0.0, y=0.0, z=0.0):
        return self.out(self.add("ShaderNodeCombineXYZ", {"X": x, "Y": y, "Z": z}))

    def separate(self, vector):
        node = self.add("ShaderNodeSeparateXYZ", {"Vector": vector})
        return self.out(node, "X"), self.out(node, "Y"), self.out(node, "Z")

    def random(self, data_type: str, low, high, *, seed=0, ident=None):
        inputs = {"Min": low, "Max": high, "Seed": seed}
        if ident is not None:
            inputs["ID"] = ident
        return self.out(self.add("FunctionNodeRandomValue", inputs, data_type=data_type))

    # zones ---------------------------------------------------------------
    def _zone(self, input_type: str, output_type: str, collection: str, items: list[tuple[str, str]]):
        inp = self.group.nodes.new(input_type)
        out = self.group.nodes.new(output_type)
        if not inp.pair_with_output(out):
            raise TreeError(f"could not pair {input_type} with {output_type}")
        state = getattr(out, collection)
        for socket_type, name in items:
            if state.get(name) is None:
                state.new(socket_type, name)
        return inp, out

    def simulation_zone(self, items: list[tuple[str, str]] = ()):
        """(input, output). A "Geometry" state item exists already; items are (TYPE, name)."""
        return self._zone("GeometryNodeSimulationInput", "GeometryNodeSimulationOutput",
                          "state_items", list(items))

    def repeat_zone(self, items: list[tuple[str, str]] = ()):
        return self._zone("GeometryNodeRepeatInput", "GeometryNodeRepeatOutput",
                          "repeat_items", list(items))

    # readability ---------------------------------------------------------
    def layout(self, dx: float = 220.0, dy: float = 180.0) -> None:
        """Arrange nodes in columns by link depth so the saved file can be read and edited."""
        depth = {n.name: 0 for n in self.group.nodes}
        for _ in range(len(depth)):
            changed = False
            for link in self.group.links:
                need = depth[link.from_node.name] + 1
                if depth[link.to_node.name] < need:
                    depth[link.to_node.name] = need
                    changed = True
            if not changed:
                break
        rows: dict[int, int] = {}
        for node in self.group.nodes:
            column = depth[node.name]
            node.location = (column * dx, -rows.get(column, 0) * dy)
            rows[column] = rows.get(column, 0) + 1


# ---------------------------------------------------------------- modifier

def add_modifier(obj, group, name: str | None = None):
    name = name or group.name
    modifier = obj.modifiers.get(name)
    if modifier is None:
        modifier = obj.modifiers.new(name, "NODES")
    modifier.node_group = group
    return modifier


def _uses_rna_inputs(modifier) -> bool:
    return hasattr(modifier, "properties")  # Blender 5.2 and later


def set_input(obj, modifier, name: str, value) -> None:
    """Set a modifier input by the socket's visible name."""
    socket = interface_socket(modifier.node_group, name)
    identifier = socket.identifier
    if socket.socket_type in ("NodeSocketFloat", "NodeSocketInt") and isinstance(value, (int, float)):
        if not socket.min_value <= value <= socket.max_value:
            raise TreeError(f"input {name!r} takes {socket.min_value:g} to {socket.max_value:g}, got {value!r}")
    try:
        if _uses_rna_inputs(modifier):
            prop = getattr(modifier.properties.inputs, identifier)
            prop.value = value
            if hasattr(prop, "type") and prop.type == "ATTRIBUTE":
                prop.type = "VALUE"
        else:  # 4.x and 5.0/5.1: ID properties keyed by identifier
            modifier[identifier] = value
    except (TypeError, ValueError, AttributeError) as problem:
        raise TreeError(f"input {name!r} ({socket.socket_type}) rejected {value!r}: {problem}") from problem
    obj.update_tag()


def get_input(modifier, name: str):
    identifier = interface_socket(modifier.node_group, name).identifier
    if _uses_rna_inputs(modifier):
        value = getattr(modifier.properties.inputs, identifier).value
    else:
        value = modifier[identifier]
    if isinstance(value, (str, int, float, bool, type(None))) or isinstance(value, bpy.types.ID):
        return value
    return tuple(value)


def input_data_path(obj, modifier, name: str) -> str:
    """RNA path, relative to the object, of the input value: for keyframes and drivers."""
    identifier = interface_socket(modifier.node_group, name).identifier
    if _uses_rna_inputs(modifier):
        return getattr(modifier.properties.inputs, identifier).path_from_id("value")
    return f'modifiers["{modifier.name}"]["{identifier}"]'


def keyframe_input(obj, modifier, name: str, value, frame: float) -> None:
    set_input(obj, modifier, name, value)
    path = input_data_path(obj, modifier, name)
    if not obj.keyframe_insert(data_path=path, frame=frame):
        raise TreeError(f"could not keyframe {name!r} at {path}")


def bind_attribute(obj, modifier, name: str, attribute: str) -> None:
    """Read an input from a named attribute on the object's geometry instead of a constant."""
    identifier = interface_socket(modifier.node_group, name).identifier
    if _uses_rna_inputs(modifier):
        prop = getattr(modifier.properties.inputs, identifier)
        prop.type = "ATTRIBUTE"
        prop.attribute_name = attribute
    else:
        modifier[f"{identifier}_use_attribute"] = True
        modifier[f"{identifier}_attribute_name"] = attribute
    obj.update_tag()


def name_output_attribute(obj, modifier, name: str, attribute: str) -> None:
    """Choose the attribute name under which a field output is written to the result."""
    identifier = interface_socket(modifier.node_group, name, "OUTPUT").identifier
    if _uses_rna_inputs(modifier):
        getattr(modifier.properties.outputs, identifier).attribute_name = attribute
    else:
        modifier[f"{identifier}_attribute_name"] = attribute
    obj.update_tag()


# ---------------------------------------------------------------- inspection

def invalid_links(group, _seen: set | None = None) -> list[str]:
    """Links Blender ignores, in this group and the groups nested in it.

    Type mismatches are refused by Tree.link. A field wired into a socket that
    takes a single value (a primitive's size, a resample count) can only be seen
    once the tree is complete, and Blender reports it nowhere: the node silently
    gets one default value instead of the field.
    """
    seen = _seen if _seen is not None else set()
    if group is None or group.name in seen:
        return []
    seen.add(group.name)
    found = [f"{group.name}: {l.from_node.name}.{l.from_socket.name} -> {l.to_node.name}.{l.to_socket.name}"
             for l in group.links if not l.is_valid]
    for node in group.nodes:
        if node.type == "GROUP":
            found += invalid_links(node.node_tree, seen)
    return found


def bounds(obj) -> dict | None:
    """World-space {"min", "max"} of the evaluated geometry, instances included; None if empty.

    Instanced objects count by their bounding box corners, so a rotated copy is
    slightly overestimated. A point cloud's box includes the point radius.
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    geometry = evaluated.evaluated_geometry()
    corners = []
    for component, elements, attribute in ((geometry.mesh, "vertices", "co"),
                                           (geometry.pointcloud, "points", "co"),
                                           (geometry.curves, "points", "position")):
        if component is not None:
            corners += [evaluated.matrix_world @ getattr(e, attribute) for e in getattr(component, elements)]
    # The object itself is skipped here: a curve object keeps the bounding box of
    # its original curve, radius included, even when the tree outputs nothing.
    for item in depsgraph.object_instances:
        if not item.is_instance or item.parent is None or item.parent.original != obj:
            continue
        if item.object.type == "MESH" and not len(item.object.data.vertices):
            continue
        corners += [item.matrix_world @ Vector(c) for c in item.object.bound_box]
    if not corners:
        return None
    axes = list(zip(*corners))
    return {"min": [round(min(a), 4) for a in axes], "max": [round(max(a), 4) for a in axes]}


def evaluate(obj) -> dict:
    """Count what the modifier stack actually produced; collect node warnings and invalid links.

    "instances" counts the top-level instances the tree output. The dependency
    graph is not used for that number: it also reports a mesh on a curve object,
    or a point cloud on a mesh object, as an instance of its own.
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    result = {"mesh_verts": 0, "mesh_faces": 0, "points": 0, "curves": 0, "instances": 0, "warnings": []}
    # Keep the GeometrySet referenced while reading from it: its components are
    # freed with it, and a chained call raises "StructRNA ... has been removed".
    geometry = evaluated.evaluated_geometry()
    if geometry.mesh is not None:
        result["mesh_verts"] = len(geometry.mesh.vertices)
        result["mesh_faces"] = len(geometry.mesh.polygons)
    if geometry.pointcloud is not None:
        result["points"] = len(geometry.pointcloud.points)
    if geometry.curves is not None:
        result["curves"] = len(geometry.curves.curves)
    instances = geometry.instances_pointcloud()
    if instances is not None:
        result["instances"] = len(instances.points)
    # Warnings are recorded on the original object's modifier. The evaluated
    # copy's list stays empty, which would read as "no problems".
    for modifier in obj.modifiers:
        if modifier.type == "NODES":
            result["warnings"] += [f"{w.type}: {w.message}" for w in modifier.node_warnings]
            result["warnings"] += [f"ERROR: invalid link {l}" for l in invalid_links(modifier.node_group)]
    return result
