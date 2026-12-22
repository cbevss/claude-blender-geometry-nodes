"""The bundled geometry node setups. Runs inside Blender; see run_setup.py for the command line.

Each build_* function creates (or rebuilds in place) one node group, puts it on
one object, and returns that object and modifier. The numbers in each tree match
the functions in gnmath.py.
"""
from __future__ import annotations

import math
import random

import bpy

import gnkit

GOLDEN_ANGLE = 360.0 * (1.0 - 1.0 / ((1.0 + 5.0 ** 0.5) / 2.0))  # 137.507764...

_GEOMETRY_OUT = [{"name": "Geometry", "type": "geometry"}]


def _float(name, default, low=None, high=None, **extra):
    entry = {"name": name, "type": "float", "default": default, **extra}
    if low is not None:
        entry["min"] = low
    if high is not None:
        entry["max"] = high
    return entry


def _int(name, default, low=None, high=None, **extra):
    return {**_float(name, default, low, high, **extra), "type": "int"}


def _material(name: str, **extra):
    return {"name": name, "type": "material", **extra}


def make_material(name: str, color, *, roughness: float = 0.45, metallic: float = 0.0,
                  emission: float = 0.0):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if emission:
        shader.inputs["Emission Color"].default_value = (*color, 1.0)
        shader.inputs["Emission Strength"].default_value = emission
    return material


def ramp_material(name: str, attribute: str, low, high):
    """Principled material whose base colour follows a 0..1 attribute written by the node tree."""
    material = make_material(name, low, roughness=0.35)
    tree = material.node_tree
    shader = tree.nodes["Principled BSDF"]
    read = tree.nodes.new("ShaderNodeAttribute")
    # The value was stored on the points the bars are instanced on, so for the
    # renderer it belongs to the instancer, not to the cube's own mesh.
    read.attribute_type = "INSTANCER"
    read.attribute_name = attribute
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (*low, 1.0)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = (*high, 1.0)
    tree.links.new(read.outputs["Fac"], ramp.inputs["Fac"])
    tree.links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    return material


def _object(name: str, data):
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
    return obj


def _empty_mesh_object(name: str):
    return _object(name, bpy.data.meshes.get(name) or bpy.data.meshes.new(name))


# ---------------------------------------------------------------- grid wave

def build_grid_wave(name: str = "GW Grid Wave"):
    """A floor of instanced bars driven by a travelling radial sine."""
    group = gnkit.ensure_group(name)
    gnkit.declare_interface(group, [
        _float("Size", 8.0, 0.5, 100.0, subtype="DISTANCE", panel="Layout"),
        _float("Spacing", 0.25, 0.05, 10.0, subtype="DISTANCE", panel="Layout"),
        _float("Fill", 0.72, 0.05, 1.0, subtype="FACTOR", panel="Layout"),
        _float("Base Height", 0.08, 0.001, 10.0, subtype="DISTANCE", panel="Wave"),
        _float("Amplitude", 0.9, 0.0, 10.0, subtype="DISTANCE", panel="Wave"),
        _float("Wavelength", 2.4, 0.1, 100.0, subtype="DISTANCE", panel="Wave"),
        _float("Speed", 1.0, -20.0, 20.0, description="Cycles per second", panel="Wave"),
        _float("Time Offset", 0.0, description="Seconds added to the scene time", panel="Wave"),
        _material("Material"),
    ], _GEOMETRY_OUT)
    t = gnkit.Tree(group)

    cells = t.math("CEIL", t.math("SUBTRACT", t.math("DIVIDE", t.input("Size"), t.input("Spacing")), 1e-4))
    side = t.math("ADD", cells, 1.0, label="Vertices per side")
    grid = t.add("GeometryNodeMeshGrid", {"Size X": t.input("Size"), "Size Y": t.input("Size"),
                                          "Vertices X": side, "Vertices Y": side})
    step = t.math("DIVIDE", t.input("Size"), cells, label="Actual spacing")

    x, y, _ = t.separate(t.out(t.add("GeometryNodeInputPosition")))
    distance = t.vmath("LENGTH", t.combine(x, y, 0.0))
    seconds = t.math("ADD", t.out(t.add("GeometryNodeInputSceneTime"), "Seconds"), t.input("Time Offset"))
    turns = t.math("SUBTRACT", t.math("DIVIDE", distance, t.input("Wavelength")),
                   t.math("MULTIPLY", seconds, t.input("Speed")))
    wave = t.math("MULTIPLY_ADD", t.math("SINE", t.math("MULTIPLY", turns, math.tau)), 0.5, 0.5)

    # Store the field on the grid points once. Instances inherit point attributes,
    # so the same number drives the height here and the colour in the shader.
    stored = t.add("GeometryNodeStoreNamedAttribute", {"Geometry": t.out(grid, "Mesh"), "Name": "wave",
                                                       "Value": wave}, data_type="FLOAT", domain="POINT")
    named = t.out(t.add("GeometryNodeInputNamedAttribute", {"Name": "wave"}, data_type="FLOAT"), "Attribute")
    height = t.math("MULTIPLY_ADD", named, t.input("Amplitude"), t.input("Base Height"))

    cube = t.add("GeometryNodeMeshCube")
    bar = t.add("GeometryNodeTransform", {"Geometry": t.out(cube, "Mesh"), "Translation": (0.0, 0.0, 0.5)})
    shaded = t.add("GeometryNodeSetMaterial", {"Geometry": t.out(bar), "Material": t.input("Material")})
    width = t.math("MULTIPLY", step, t.input("Fill"))
    bars = t.add("GeometryNodeInstanceOnPoints", {
        "Points": t.out(stored), "Instance": t.out(shaded), "Scale": t.combine(width, width, height)})
    t.output("Geometry", t.out(bars))
    t.layout()

    obj = _empty_mesh_object("GridWave")
    modifier = gnkit.add_modifier(obj, group, "GridWave")
    gnkit.set_input(obj, modifier, "Material",
                    ramp_material("GW Ramp", "wave", (0.015, 0.02, 0.035), (0.95, 0.35, 0.04)))
    return obj, modifier


# ---------------------------------------------------------------- scatter

def make_pebbles(name: str = "Pebbles", count: int = 4, seed: int = 7):
    """A collection of low-poly stones to instance. Linked to no scene, so it never renders itself."""
    collection = bpy.data.collections.get(name)
    if collection is not None and len(collection.objects):
        return collection
    # An emptied collection (its objects were deleted) would scatter nothing, silently.
    collection = collection or bpy.data.collections.new(name)
    rng = random.Random(seed)
    palette = [(0.32, 0.29, 0.25), (0.12, 0.13, 0.14), (0.55, 0.50, 0.42), (0.20, 0.17, 0.15)]
    import bmesh
    for index in range(count):
        mesh = bpy.data.meshes.new(f"{name}.{index}")
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        squash = (rng.uniform(0.8, 1.25), rng.uniform(0.7, 1.0), rng.uniform(0.4, 0.65))
        for vert in bm.verts:
            jitter = 1.0 + rng.uniform(-0.09, 0.09)
            vert.co = [c * s * jitter * 0.09 for c, s in zip(vert.co, squash)]
        for face in bm.faces:
            face.smooth = True
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(make_material(f"{name} {index}", palette[index % len(palette)], roughness=0.6))
        collection.objects.link(bpy.data.objects.new(f"{name}.{index}", mesh))
    return collection


def build_scatter(name: str = "SC Scatter"):
    """Poisson scatter of a collection over the object's own faces, with a clear zone."""
    group = gnkit.ensure_group(name)
    gnkit.declare_interface(group, [
        {"name": "Geometry", "type": "geometry"},
        {"name": "Instances", "type": "collection"},
        _float("Density", 90.0, 0.0, 10000.0, description="Points per square metre", panel="Distribution"),
        _float("Min Distance", 0.11, 0.0, 10.0, subtype="DISTANCE", panel="Distribution"),
        _int("Seed", 3, 0, 1000000, panel="Distribution"),
        {"name": "Clear Object", "type": "object", "panel": "Distribution"},
        _float("Clear Radius", 0.0, 0.0, 100.0, subtype="DISTANCE", panel="Distribution"),
        _float("Scale Min", 0.45, 0.0, 100.0, panel="Instances"),
        _float("Scale Max", 1.15, 0.0, 100.0, panel="Instances"),
        _float("Align", 1.0, 0.0, 1.0, subtype="FACTOR",
               description="0 stands upright, 1 follows the surface normal", panel="Instances"),
    ], _GEOMETRY_OUT)
    t = gnkit.Tree(group)

    distribute = t.add("GeometryNodeDistributePointsOnFaces", distribute_method="POISSON")
    t.feed(distribute, "Mesh", t.input("Geometry"))
    t.feed(distribute, "Distance Min", t.input("Min Distance"))
    t.feed(distribute, "Density Max", t.input("Density"))
    t.feed(distribute, "Seed", t.input("Seed"))

    # The clear zone is measured in the ground plane, so tall products clear correctly.
    info = t.add("GeometryNodeObjectInfo", {"Object": t.input("Clear Object")}, transform_space="RELATIVE")
    offset = t.vmath("SUBTRACT", t.out(t.add("GeometryNodeInputPosition")), t.out(info, "Location"))
    flat = t.vmath("MULTIPLY", offset, (1.0, 1.0, 0.0))
    inside = t.add("FunctionNodeCompare", {"A": t.vmath("LENGTH", flat), "B": t.input("Clear Radius")},
                   operation="LESS_THAN", data_type="FLOAT")
    cleared = t.add("GeometryNodeDeleteGeometry", {"Geometry": t.out(distribute, "Points"),
                                                   "Selection": t.out(inside)}, domain="POINT")

    collection = t.add("GeometryNodeCollectionInfo", {
        "Collection": t.input("Instances"), "Separate Children": True, "Reset Children": True})

    # Random Value uses the stable "id" attribute that Distribute Points writes,
    # so editing the density or the clear zone does not reshuffle survivors.
    align = t.add("FunctionNodeAlignRotationToVector", {
        "Factor": t.input("Align"), "Vector": t.out(distribute, "Normal")}, axis="Z")
    yaw = t.random("FLOAT", 0.0, math.tau, seed=t.math("ADD", t.input("Seed"), 1.0))
    spin = t.add("FunctionNodeRotateRotation", {
        "Rotation": t.out(align),
        "Rotate By": t.out(t.add("FunctionNodeEulerToRotation", {"Euler": t.combine(0.0, 0.0, yaw)})),
    }, rotation_space="LOCAL")
    size = t.random("FLOAT", t.input("Scale Min"), t.input("Scale Max"),
                    seed=t.math("ADD", t.input("Seed"), 2.0))
    choice = t.random("INT", 0, 1000, seed=t.math("ADD", t.input("Seed"), 3.0))

    instances = t.add("GeometryNodeInstanceOnPoints", {
        "Points": t.out(cleared), "Instance": t.out(collection), "Pick Instance": True,
        "Instance Index": choice, "Rotation": t.out(spin), "Scale": t.combine(size, size, size)})
    joined = t.add("GeometryNodeJoinGeometry", {"Geometry": [t.input("Geometry"), t.out(instances)]})
    t.output("Geometry", t.out(joined))
    t.layout()

    mesh = bpy.data.meshes.get("ScatterGround")
    if mesh is None:
        mesh = bpy.data.meshes.new("ScatterGround")
        half = 3.0
        mesh.from_pydata([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)], [],
                         [(0, 1, 2, 3)])
        mesh.materials.append(make_material("SC Sand", (0.42, 0.33, 0.23), roughness=0.85))
    obj = _object("Scatter", mesh)
    modifier = gnkit.add_modifier(obj, group, "Scatter")
    gnkit.set_input(obj, modifier, "Instances", make_pebbles())
    return obj, modifier


# ---------------------------------------------------------------- growth

def default_vine(name: str = "Vine", points: int = 48):
    """A rising S-curve used when the growth setup is not given a curve of its own."""
    curve = bpy.data.curves.get(name)
    if curve is None:
        curve = bpy.data.curves.new(name, "CURVE")
        curve.dimensions = "3D"
        spline = curve.splines.new("POLY")
        spline.points.add(points - 1)
        for index in range(points):
            u = index / (points - 1)
            angle = u * 2.3 * math.pi
            radius = 0.95 - 0.45 * u
            spline.points[index].co = (radius * math.cos(angle), radius * math.sin(angle), 2.3 * u, 1.0)
    return _object(name, curve)


def build_growth(name: str = "GR Growth"):
    """A stem that grows along a curve, with leaves that open behind the tip."""
    group = gnkit.ensure_group(name)
    gnkit.declare_interface(group, [
        {"name": "Geometry", "type": "geometry"},
        _float("Growth", 1.0, 0.0, 1.0, subtype="FACTOR", panel="Animation"),
        _float("Window", 0.2, 0.01, 1.0, description="Arc-length fraction over which a leaf opens",
               panel="Animation"),
        _float("Stem Radius", 0.045, 0.001, 10.0, subtype="DISTANCE", panel="Form"),
        _float("Tip Length", 0.22, 0.01, 1.0, subtype="FACTOR", panel="Form"),
        _float("Leaf Spacing", 0.11, 0.01, 10.0, subtype="DISTANCE", panel="Form"),
        _float("Leaf Size", 1.0, 0.0, 20.0, panel="Form"),
        _material("Stem Material"),
        _material("Leaf Material"),
    ], _GEOMETRY_OUT)
    t = gnkit.Tree(group)

    fine = t.add("GeometryNodeResampleCurve", {"Curve": t.input("Geometry"), "Mode": "Length",
                                               "Length": 0.025})
    # Capture arc-length factor on the whole curve. After Trim Curve, Spline
    # Parameter would be relative to the shortened curve.
    capture = t.group.nodes.new("GeometryNodeCaptureAttribute")
    capture.domain = "POINT"
    capture.capture_items.new("FLOAT", "u")
    t.feed(capture, "Geometry", t.out(fine))
    t.feed(capture, "u", t.out(t.add("GeometryNodeSplineParameter"), "Factor"))
    curve = t.out(capture, "Geometry")
    u = t.out(capture, "u")

    front = t.math("MULTIPLY", t.input("Growth"), t.math("ADD", t.input("Window"), 1.0), label="Front")
    trim = t.add("GeometryNodeTrimCurve", {"Curve": curve, "Start": 0.0,
                                           "End": t.math("MINIMUM", front, 1.0)}, mode="FACTOR")
    taper = t.add("ShaderNodeMapRange", {
        "Value": u, "From Min": t.math("SUBTRACT", front, t.input("Tip Length")), "From Max": front,
        "To Min": 1.0, "To Max": 0.06}, interpolation_type="SMOOTHSTEP")
    profile = t.add("GeometryNodeCurvePrimitiveCircle", {"Resolution": 14, "Radius": 1.0})
    stem = t.add("GeometryNodeCurveToMesh", {
        "Curve": t.out(trim), "Profile Curve": t.out(profile, "Curve"), "Fill Caps": True,
        "Scale": t.math("MULTIPLY", t.input("Stem Radius"), t.out(taper, "Result"))})
    stem = t.add("GeometryNodeSetShadeSmooth", {"Mesh": t.out(stem)}, domain="FACE")
    stem = t.add("GeometryNodeSetMaterial", {"Geometry": t.out(stem), "Material": t.input("Stem Material")})
    # At Growth 0 the trimmed curve is a single point; hide the stem cleanly.
    started = t.add("FunctionNodeCompare", {"A": t.input("Growth"), "B": 0.0},
                    operation="GREATER_THAN", data_type="FLOAT")
    stem_switch = t.add("GeometryNodeSwitch", {"Switch": t.out(started), "True": t.out(stem)},
                        input_type="GEOMETRY")

    # Leaf: a flattened sphere with its base at the origin, pointing along +X.
    sphere = t.add("GeometryNodeMeshUVSphere", {"Segments": 16, "Rings": 8, "Radius": 1.0})
    flat = t.add("GeometryNodeTransform", {"Geometry": t.out(sphere, "Mesh"),
                                           "Translation": (0.15, 0.0, 0.0), "Scale": (0.15, 0.07, 0.009)})
    tilted = t.add("GeometryNodeTransform", {
        "Geometry": t.out(flat),
        "Rotation": t.out(t.add("FunctionNodeEulerToRotation", {"Euler": (0.0, math.radians(-30.0), 0.0)}))})
    leaf = t.add("GeometryNodeSetShadeSmooth", {"Mesh": t.out(tilted)}, domain="FACE")
    leaf = t.add("GeometryNodeSetMaterial", {"Geometry": t.out(leaf), "Material": t.input("Leaf Material")})

    nodes = t.add("GeometryNodeCurveToPoints", {"Curve": curve, "Length": t.input("Leaf Spacing")},
                  mode="LENGTH")
    age = t.math("SUBTRACT", front, u)
    opened = t.add("ShaderNodeMapRange", {"Value": age, "From Min": 0.0, "From Max": t.input("Window"),
                                          "To Min": 0.0, "To Max": 1.0}, interpolation_type="SMOOTHSTEP")
    open_factor = t.out(opened, "Result")
    hidden = t.add("FunctionNodeBooleanMath", operation="OR")
    t.feed(hidden, 0, t.out(t.add("FunctionNodeCompare", {"A": open_factor, "B": 1e-4},
                                  operation="LESS_THAN", data_type="FLOAT")))
    t.feed(hidden, 1, t.out(t.add("FunctionNodeCompare", {"A": u, "B": 0.05},
                                  operation="LESS_THAN", data_type="FLOAT")))
    # Capture the index before deleting, or the leaf angles shift as points go.
    index = t.group.nodes.new("GeometryNodeCaptureAttribute")
    index.domain = "POINT"
    index.capture_items.new("INT", "i")
    t.feed(index, "Geometry", t.out(nodes, "Points"))
    t.feed(index, "i", t.out(t.add("GeometryNodeInputIndex")))
    visible = t.add("GeometryNodeDeleteGeometry", {"Geometry": t.out(index, "Geometry"),
                                                   "Selection": t.out(hidden)}, domain="POINT")

    along = t.add("FunctionNodeAlignRotationToVector", {"Vector": t.out(nodes, "Tangent")}, axis="Z")
    around = t.math("MULTIPLY", t.out(index, "i"), math.radians(GOLDEN_ANGLE))
    phyllotaxis = t.add("FunctionNodeRotateRotation", {
        "Rotation": t.out(along),
        "Rotate By": t.out(t.add("FunctionNodeEulerToRotation", {"Euler": t.combine(0.0, 0.0, around)})),
    }, rotation_space="LOCAL")
    smaller = t.math("MULTIPLY_ADD", u, -0.45, 1.0)
    size = t.math("MULTIPLY", t.math("MULTIPLY", open_factor, t.input("Leaf Size")), smaller)
    leaves = t.add("GeometryNodeInstanceOnPoints", {
        "Points": t.out(visible), "Instance": t.out(leaf), "Rotation": t.out(phyllotaxis),
        "Scale": t.combine(size, size, size)})
    joined = t.add("GeometryNodeJoinGeometry", {"Geometry": [t.out(stem_switch), t.out(leaves)]})
    t.output("Geometry", t.out(joined))
    t.layout()

    obj = default_vine()
    modifier = gnkit.add_modifier(obj, group, "Growth")
    gnkit.set_input(obj, modifier, "Stem Material", make_material("GR Stem", (0.05, 0.09, 0.02), roughness=0.55))
    gnkit.set_input(obj, modifier, "Leaf Material", make_material("GR Leaf", (0.13, 0.36, 0.05), roughness=0.38))
    return obj, modifier


# ---------------------------------------------------------------- simulation

def build_motes(name: str = "SIM Motes"):
    """Falling motes: a simulation zone holding points and their velocity."""
    group = gnkit.ensure_group(name)
    gnkit.declare_interface(group, [
        _int("Count", 900, 1, 1000000, panel="Emit"),
        _float("Extent", 3.0, 0.0, 100.0, subtype="DISTANCE", panel="Emit"),
        _float("Depth", 1.0, 0.0, 100.0, subtype="DISTANCE", description="Vertical spread of the start",
               panel="Emit"),
        _float("Height", 1.7, 0.0, 100.0, subtype="DISTANCE", panel="Emit"),
        _float("Radius", 0.022, 0.001, 1.0, subtype="DISTANCE", panel="Emit"),
        _int("Seed", 11, 0, 1000000, panel="Emit"),
        _float("Gravity", 3.0, 0.0, 100.0, panel="Forces"),
        _float("Drag", 4.0, 0.001, 100.0, description="1/s; terminal speed is gravity / drag",
               panel="Forces"),
        _float("Wind", 6.0, 0.0, 100.0, description="Noise acceleration, m/s2", panel="Forces"),
        _float("Swirl Size", 1.2, 0.05, 100.0, subtype="DISTANCE", panel="Forces"),
        _material("Material"),
    ], _GEOMETRY_OUT)
    t = gnkit.Tree(group)

    half = t.math("MULTIPLY", t.input("Extent"), 0.5)
    top = t.math("ADD", t.input("Height"), t.input("Depth"))
    start = t.random("FLOAT_VECTOR", t.combine(t.math("MULTIPLY", half, -1.0), t.math("MULTIPLY", half, -1.0),
                                               t.input("Height")),
                     t.combine(half, half, top), seed=t.input("Seed"))
    points = t.add("GeometryNodePoints", {"Count": t.input("Count"), "Position": start,
                                          "Radius": t.input("Radius")})

    sim_in, sim_out = t.simulation_zone()
    t.link(t.out(points), gnkit.socket_of(sim_in, "Geometry"))
    state = t.out(sim_in, "Geometry")
    dt = t.out(sim_in, "Delta Time")

    position = t.out(t.add("GeometryNodeInputPosition"))
    velocity = t.out(t.add("GeometryNodeInputNamedAttribute", {"Name": "velocity"},
                           data_type="FLOAT_VECTOR"), "Attribute")
    noise = t.add("ShaderNodeTexNoise", {"Vector": position, "Detail": 1.0,
                                         "Scale": t.math("DIVIDE", 1.0, t.input("Swirl Size"))})
    swirl = t.vmath("SUBTRACT", t.out(noise, "Color"), (0.5, 0.5, 0.5))
    wind = t.vmath("SCALE", swirl, scale=t.math("MULTIPLY", t.input("Wind"), 2.0))
    gravity = t.combine(0.0, 0.0, t.math("MULTIPLY", t.input("Gravity"), -1.0))
    acceleration = t.vmath("ADD", wind, gravity)
    decay = t.math("EXPONENT", t.math("MULTIPLY", t.math("MULTIPLY", t.input("Drag"), dt), -1.0))
    gain = t.math("DIVIDE", t.math("SUBTRACT", 1.0, decay), t.input("Drag"))
    new_velocity = t.vmath("ADD", t.vmath("SCALE", velocity, scale=decay),
                           t.vmath("SCALE", acceleration, scale=gain))
    new_position = t.vmath("ADD", position, t.vmath("SCALE", new_velocity, scale=dt))
    x, y, z = t.separate(new_position)
    landed = t.out(t.add("FunctionNodeCompare", {"A": z, "B": 0.0}, operation="LESS_EQUAL",
                         data_type="FLOAT"))
    grounded = t.add("GeometryNodeSwitch", {
        "Switch": landed, "False": new_position, "True": t.combine(x, y, 0.0)}, input_type="VECTOR")
    rested = t.add("GeometryNodeSwitch", {
        "Switch": landed, "False": new_velocity, "True": (0.0, 0.0, 0.0)}, input_type="VECTOR")

    # Capture both results before changing the geometry. Writing velocity first
    # and then moving the points would re-evaluate the noise at new positions.
    capture = t.group.nodes.new("GeometryNodeCaptureAttribute")
    capture.domain = "POINT"
    capture.capture_items.new("VECTOR", "p")
    capture.capture_items.new("VECTOR", "v")
    t.feed(capture, "Geometry", state)
    t.feed(capture, "p", t.out(grounded))
    t.feed(capture, "v", t.out(rested))
    stored = t.add("GeometryNodeStoreNamedAttribute", {
        "Geometry": t.out(capture, "Geometry"), "Name": "velocity", "Value": t.out(capture, "v")},
        data_type="FLOAT_VECTOR", domain="POINT")
    moved = t.add("GeometryNodeSetPosition", {"Geometry": t.out(stored), "Position": t.out(capture, "p")})
    t.link(t.out(moved), gnkit.socket_of(sim_out, "Geometry"))

    shaded = t.add("GeometryNodeSetMaterial", {"Geometry": t.out(sim_out, "Geometry"),
                                               "Material": t.input("Material")})
    t.output("Geometry", t.out(shaded))
    t.layout()

    obj = _empty_mesh_object("Motes")
    modifier = gnkit.add_modifier(obj, group, "Motes")
    gnkit.set_input(obj, modifier, "Material",
                    make_material("SIM Glow", (1.0, 0.55, 0.18), roughness=0.4, emission=3.0))
    return obj, modifier


# ---------------------------------------------------------------- repeat zone

def build_tower(name: str = "RP Tower"):
    """A twisting stack of slabs built by a repeat zone that carries height and scale."""
    group = gnkit.ensure_group(name)
    gnkit.declare_interface(group, [
        _int("Iterations", 16, 0, 500),
        _float("Slab Size", 1.6, 0.01, 100.0, subtype="DISTANCE"),
        _float("Slab Height", 0.2, 0.001, 100.0, subtype="DISTANCE"),
        _float("Shrink", 0.93, 0.1, 2.0),
        _float("Twist", 7.0, -360.0, 360.0, description="Degrees added per slab"),
        _float("Gap", 0.82, 0.05, 1.0, subtype="FACTOR", description="Slab height actually filled"),
        _material("Material"),
    ], _GEOMETRY_OUT)
    t = gnkit.Tree(group)

    rep_in, rep_out = t.repeat_zone([("FLOAT", "Z"), ("FLOAT", "Scale")])
    t.feed(rep_in, "Iterations", t.input("Iterations"))
    t.feed(rep_in, "Z", 0.0)
    t.feed(rep_in, "Scale", 1.0)
    z = t.out(rep_in, "Z")
    scale = t.out(rep_in, "Scale")
    step = t.math("MULTIPLY", t.input("Slab Height"), scale)
    side = t.math("MULTIPLY", t.input("Slab Size"), scale)
    cube = t.add("GeometryNodeMeshCube", {"Size": t.combine(side, side, t.math("MULTIPLY", step, t.input("Gap")))})
    turn = t.math("MULTIPLY", t.math("MULTIPLY", t.out(rep_in, "Iteration"), t.input("Twist")),
                  math.radians(1.0))
    placed = t.add("GeometryNodeTransform", {
        "Geometry": t.out(cube, "Mesh"),
        "Translation": t.combine(0.0, 0.0, t.math("MULTIPLY_ADD", step, 0.5, z)),
        "Rotation": t.out(t.add("FunctionNodeEulerToRotation", {"Euler": t.combine(0.0, 0.0, turn)}))})
    joined = t.add("GeometryNodeJoinGeometry", {"Geometry": [t.out(rep_in, "Geometry"), t.out(placed)]})
    t.link(t.out(joined), gnkit.socket_of(rep_out, "Geometry"))
    t.link(t.math("ADD", z, step), gnkit.socket_of(rep_out, "Z"))
    t.link(t.math("MULTIPLY", scale, t.input("Shrink")), gnkit.socket_of(rep_out, "Scale"))

    shaded = t.add("GeometryNodeSetMaterial", {"Geometry": t.out(rep_out, "Geometry"),
                                               "Material": t.input("Material")})
    t.output("Geometry", t.out(shaded))
    t.layout()

    obj = _empty_mesh_object("Tower")
    modifier = gnkit.add_modifier(obj, group, "Tower")
    gnkit.set_input(obj, modifier, "Material",
                    make_material("RP Brass", (0.75, 0.52, 0.22), roughness=0.28, metallic=1.0))
    return obj, modifier


BUILDERS = {
    "grid-wave": build_grid_wave,
    "scatter": build_scatter,
    "growth": build_growth,
    "motes": build_motes,
    "tower": build_tower,
}
