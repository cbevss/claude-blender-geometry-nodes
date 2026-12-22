"""A small procedural stage (camera, lights, floor, render settings) for reviewing setups."""
from __future__ import annotations

import bpy
from mathutils import Vector

import setups

# camera position, target, focal length in mm, whether to add a floor
VIEWS = {
    "grid-wave": {"eye": (9.8, -11.2, 8.5), "target": (0.0, -0.3, 0.0), "lens": 55, "floor": True},
    "scatter": {"eye": (3.9, -5.0, 3.4), "target": (0.0, 0.0, 0.25), "lens": 55, "floor": False},
    "growth": {"eye": (4.9, -6.2, 3.3), "target": (0.0, 0.0, 1.12), "lens": 55, "floor": True},
    "motes": {"eye": (0.0, -8.6, 2.4), "target": (0.0, 0.0, 1.3), "lens": 45, "floor": True},
    "tower": {"eye": (4.3, -5.4, 3.6), "target": (0.0, 0.0, 0.85), "lens": 48, "floor": True},
}


def empty_scene() -> None:
    """Remove the startup objects so results do not depend on the user's default file."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def _look_at(obj, target) -> None:
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _light(name: str, kind: str, location, energy: float, color, size: float | None = None):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if size is not None:
        data.size = size
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    _look_at(obj, (0.0, 0.0, 0.5))
    return obj


def add_product_block(name: str = "Block"):
    """A stand-in product for the scatter clear zone: a bevelled upright block."""
    import bmesh
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for vert in bm.verts:
        vert.co.x *= 0.7
        vert.co.y *= 0.42
        vert.co.z = vert.co.z * 1.25 + 0.625
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(setups.make_material("Product", (0.03, 0.09, 0.22), roughness=0.22))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bevel = obj.modifiers.new("Bevel", "BEVEL")
    bevel.width, bevel.segments = 0.07, 4
    return obj


def build(view: str, *, width: int = 960, height: int = 540, samples: int = 48) -> None:
    if view not in VIEWS:
        raise ValueError(f"unknown view {view!r}; choose from {sorted(VIEWS)}")
    spec = VIEWS[view]
    scene = bpy.context.scene

    camera_data = bpy.data.cameras.new("Cam")
    camera_data.lens = spec["lens"]
    camera = bpy.data.objects.new("Cam", camera_data)
    camera.location = spec["eye"]
    scene.collection.objects.link(camera)
    _look_at(camera, spec["target"])
    scene.camera = camera

    _light("Key", "AREA", (-4.0, -2.5, 5.5), 420.0, (1.0, 0.93, 0.84), size=2.2)
    _light("Rim", "AREA", (3.5, 4.0, 3.0), 320.0, (0.62, 0.75, 1.0), size=1.6)
    _light("Fill", "AREA", (4.5, -3.5, 1.8), 70.0, (0.85, 0.9, 1.0), size=3.0)

    if spec["floor"]:
        mesh = bpy.data.meshes.new("Floor")
        half = 40.0
        mesh.from_pydata([(-half, -half, -0.002), (half, -half, -0.002), (half, half, -0.002),
                          (-half, half, -0.002)], [], [(0, 1, 2, 3)])
        mesh.materials.append(setups.make_material("Floor", (0.025, 0.027, 0.032), roughness=0.55))
        scene.collection.objects.link(bpy.data.objects.new("Floor", mesh))

    world = bpy.data.worlds.new("Stage")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.012, 0.015, 0.022, 1.0)
    background.inputs["Strength"].default_value = 1.0

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
