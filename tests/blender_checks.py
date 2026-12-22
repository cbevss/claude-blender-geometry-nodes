"""Run inside Blender by test_blender.py: build every setup and record what came out."""
import json
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gnkit  # noqa: E402
import setups  # noqa: E402
import stage  # noqa: E402

out = Path(sys.argv[sys.argv.index("--") + 1])
results = {"blender": bpy.app.version_string}


def fresh():
    stage.empty_scene()
    bpy.context.scene.render.fps = 24
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_set(1)


def check(name):
    def wrap(function):
        try:
            fresh()
            results[name] = function()
        except Exception:
            results[name] = {"error": traceback.format_exc()}
        return function
    return wrap


@check("tower")
def _():
    obj, modifier = setups.build_tower()
    measured = gnkit.evaluate(obj)
    geometry = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    measured["max_z"] = max(v.co.z for v in geometry.mesh.vertices)
    return measured


@check("rebuild")
def _():
    obj, modifier = setups.build_tower()
    gnkit.set_input(obj, modifier, "Iterations", 5)
    before = [s.identifier for s in gnkit.interface_sockets(modifier.node_group)]
    obj, modifier = setups.build_tower()
    after = [s.identifier for s in gnkit.interface_sockets(modifier.node_group)]
    return {"same_identifiers": before == after, "iterations": gnkit.get_input(modifier, "Iterations"),
            "faces": gnkit.evaluate(obj)["mesh_faces"]}


@check("extended")
def _():
    """A group in use gains a first input and a geometry input; an artist's value must stay put."""
    obj = setups._empty_mesh_object("extended")
    geometry = {"name": "Geometry", "type": "geometry"}
    height = {"name": "Height", "type": "float", "default": 1.0, "panel": "Form"}
    group = gnkit.ensure_group("extended")
    gnkit.declare_interface(group, [height], [geometry])
    modifier = gnkit.add_modifier(obj, group)
    gnkit.set_input(obj, modifier, "Height", 5.0)
    group = gnkit.ensure_group("extended")
    gnkit.declare_interface(group, [geometry, {"name": "Width", "type": "float", "default": 2.0, "panel": "Size"},
                                    height], [geometry])
    return {"order": [s.name for s in gnkit.interface_sockets(group)],
            "height": gnkit.get_input(modifier, "Height"), "width": gnkit.get_input(modifier, "Width")}


@check("invalid_link")
def _():
    group = gnkit.ensure_group("invalid")
    gnkit.declare_interface(group, [], [{"name": "Geometry", "type": "geometry"}])
    tree = gnkit.Tree(group)
    cube = tree.add("GeometryNodeMeshCube", {"Size": tree.out(tree.add("GeometryNodeInputPosition"))})
    tree.output("Geometry", tree.out(cube))
    obj = setups._empty_mesh_object("invalid")
    gnkit.add_modifier(obj, group)
    return gnkit.evaluate(obj)


@check("probe")
def _():
    import probe_nodes
    nodes = {}
    for name in ("GeometryNodeResampleCurve", "GeometryNodeBake"):
        path = out.parent / f"{name}.json"
        probe_nodes.main(["--node", name, "--json", str(path)])
        nodes[name] = json.loads(path.read_text(encoding="utf-8"))
    mode = next(s for s in nodes["GeometryNodeResampleCurve"]["inputs"] if s["name"] == "Mode")
    return {"mode": mode["choices"], "bake": nodes["GeometryNodeBake"]["item_collections"]}


@check("errors")
def _():
    obj, modifier = setups.build_tower()
    messages = []
    for name, value in (("Iteration", 3), ("Shrink", 99.0), ("Iterations", "many")):
        try:
            gnkit.set_input(obj, modifier, name, value)
        except gnkit.TreeError as problem:
            messages.append(str(problem))
    tree = gnkit.Tree(gnkit.ensure_group("scratch"))
    node = tree.add("ShaderNodeMath")
    cube = tree.add("GeometryNodeMeshCube")
    for action in (lambda: tree.link(tree.out(cube, "Mesh"), gnkit.socket_of(node, 0)),
                   lambda: gnkit.socket_of(cube, "Nope")):
        try:
            action()
        except gnkit.TreeError as problem:
            messages.append(str(problem))
    return {"messages": messages}


@check("grid")
def _():
    obj, modifier = setups.build_grid_wave()
    measured = gnkit.evaluate(obj)
    measured["bounds"] = gnkit.bounds(obj)
    gnkit.set_input(obj, modifier, "Spacing", 0.5)
    measured["coarse_instances"] = gnkit.evaluate(obj)["instances"]
    return measured


@check("scatter")
def _():
    obj, modifier = setups.build_scatter()
    full = gnkit.evaluate(obj)
    gnkit.set_input(obj, modifier, "Clear Radius", 1.5)
    cleared = gnkit.evaluate(obj)
    fresh()  # deletes the stones but not their collection
    obj, modifier = setups.build_scatter()
    return {"full": full["instances"], "cleared": cleared["instances"], "warnings": full["warnings"],
            "again": gnkit.evaluate(obj)["instances"], "bounds": gnkit.bounds(obj)}


@check("growth")
def _():
    obj, modifier = setups.build_growth()
    rows = []
    for growth in (0.0, 0.5, 1.0):
        gnkit.set_input(obj, modifier, "Growth", growth)
        rows.append({**gnkit.evaluate(obj), "bounds": gnkit.bounds(obj)})
    return {"rows": rows}


@check("motes")
def _():
    obj, modifier = setups.build_motes()
    gnkit.set_input(obj, modifier, "Wind", 0.0)
    gnkit.set_input(obj, modifier, "Depth", 0.0)
    heights = {}
    for frame in range(1, 26):
        bpy.context.scene.frame_set(frame)
        geometry = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
        heights[frame] = geometry.pointcloud.points[0].co.z
    return {"z": {str(k): v for k, v in heights.items() if k in (1, 2, 25)}}


@check("loop")
def _():
    obj, modifier = setups.build_grid_wave()

    def waves(frame):
        bpy.context.scene.frame_set(frame)
        geometry = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
        instances = geometry.instances_pointcloud()
        return [d.value for d in instances.attributes["wave"].data]

    first, middle, again = waves(1), waves(13), waves(25)
    return {"count": len(first), "loop_error": max(abs(a - b) for a, b in zip(first, again)),
            "half_way_change": max(abs(a - b) for a, b in zip(first, middle))}


@check("attributes")
def _():
    mesh = bpy.data.meshes.new("tri")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.attributes.new("lift", "FLOAT", "POINT").data.foreach_set("value", [1.0, 2.0, 3.0])
    obj = bpy.data.objects.new("tri", mesh)
    bpy.context.scene.collection.objects.link(obj)
    group = gnkit.ensure_group("lifter")
    gnkit.declare_interface(group, [
        {"name": "Geometry", "type": "geometry"},
        {"name": "Lift", "type": "float", "default": 0.0, "panel": "Field"},
    ], [{"name": "Geometry", "type": "geometry"}, {"name": "Applied", "type": "float"}])
    tree = gnkit.Tree(group)
    moved = tree.add("GeometryNodeSetPosition", {"Geometry": tree.input("Geometry"),
                                                 "Offset": tree.combine(0.0, 0.0, tree.input("Lift"))})
    warning = tree.add("GeometryNodeWarning", {"Show": True, "Message": "check message"})
    passed = tree.add("GeometryNodeSwitch", {"Switch": tree.out(warning), "True": tree.out(moved)},
                      input_type="GEOMETRY")
    tree.output("Geometry", tree.out(passed))
    tree.output("Applied", tree.input("Lift"))
    modifier = gnkit.add_modifier(obj, group)
    gnkit.bind_attribute(obj, modifier, "Lift", "lift")
    gnkit.name_output_attribute(obj, modifier, "Applied", "applied")
    measured = gnkit.evaluate(obj)
    geometry = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    result = {"z": [v.co.z for v in geometry.mesh.vertices],
              "applied": [d.value for d in geometry.mesh.attributes["applied"].data],
              "warnings": measured["warnings"]}
    gnkit.set_input(obj, modifier, "Lift", 0.5)  # also switches the input back to a constant
    driver = obj.driver_add(gnkit.input_data_path(obj, modifier, "Lift")).driver
    driver.expression = "frame * 0.5"
    bpy.context.scene.frame_set(6)
    result["driven_value"] = gnkit.get_input(modifier, "Lift")
    return result


@check("existing_file")
def _():
    import set_inputs
    setups.build_tower()
    blend = out.parent / "tower.blend"
    edited = out.parent / "tower_v2.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    code = set_inputs.main(["--blend", str(blend), "--object", "Tower", "--keyframe", "Iterations=1:2",
                            "--keyframe", "Iterations=10:8", "--out", str(edited)])
    bpy.ops.wm.open_mainfile(filepath=str(edited))
    faces = []
    for frame in (1, 10):
        bpy.context.scene.frame_set(frame)
        faces.append(gnkit.evaluate(bpy.data.objects["Tower"])["mesh_faces"])
    return {"code": code, "faces": faces}


@check("bake")
def _():
    """A simulation that outputs instances, fed by a Bake node left on Still, baked and reopened."""
    import bake
    group = gnkit.ensure_group("drift")
    gnkit.declare_interface(group, [], [{"name": "Geometry", "type": "geometry"}])
    tree = gnkit.Tree(group)
    points = tree.add("GeometryNodePoints", {"Count": 3})
    still = tree.add("GeometryNodeBake")
    still.bake_items.new("GEOMETRY", "Geometry")
    tree.feed(still, "Geometry", tree.out(points))
    sim_in, sim_out = tree.simulation_zone([("FLOAT", "Age")])
    tree.feed(sim_in, "Geometry", tree.out(still, "Geometry"))
    tree.feed(sim_out, "Geometry", tree.out(sim_in, "Geometry"))
    tree.feed(sim_out, "Age", tree.math("ADD", tree.out(sim_in, "Age"), tree.out(sim_in, "Delta Time")))
    moved = tree.add("GeometryNodeSetPosition", {
        "Geometry": tree.out(sim_out, "Geometry"), "Position": tree.combine(tree.out(sim_out, "Age"), 0.0, 0.0)})
    cube = tree.add("GeometryNodeMeshCube")
    tree.output("Geometry", tree.out(tree.add("GeometryNodeInstanceOnPoints", {
        "Points": tree.out(moved), "Instance": tree.out(cube, "Mesh")})))
    gnkit.add_modifier(setups._empty_mesh_object("Drift"), group)
    bpy.context.scene.frame_end = 40
    source, baked, report = (out.parent / n for n in ("drift.blend", "baked/drift.blend", "drift.json"))
    bpy.ops.wm.save_as_mainfile(filepath=str(source))
    code = bake.main(["--blend", str(source), "--object", "Drift", "--frames", "1-13",
                      "--out", str(baked), "--report", str(report)])
    return {"code": code, "scene_end": bpy.context.scene.frame_end,
            **json.loads(report.read_text(encoding="utf-8"))}


out.write_text(json.dumps(results, indent=2), encoding="utf-8")
