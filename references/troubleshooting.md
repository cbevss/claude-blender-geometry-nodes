# Troubleshooting

Symptom, cause, fix. Entries marked (seen) were reproduced on 5.3.1 while this skill was built.

## Script errors

| Symptom | Cause | Fix |
|---|---|---|
| `enum "NodeSocketFloatFactor" not found` (seen for subtypes) | `interface.new_socket` takes base types only | create `NodeSocketFloat`, then set `socket.subtype` |
| `TypeError: bpy_struct[key] = val: id properties not supported for this type` (seen) | pre-5.2 modifier assignment | `modifier.properties.inputs.ID.value` or `gnkit.set_input` |
| `TypeError: this type doesn't support IDProperties` on `modifier.keys()` (seen) | same change | iterate the group interface instead |
| `ReferenceError: StructRNA of type PointCloud has been removed` (seen) | the `GeometrySet` was a temporary | assign `geometry = obj.evaluated_get(dg).evaluated_geometry()` first |
| `Operator bpy.ops.object.geometry_node_bake_single.poll() Context missing active object` (seen) | the operator needs an active object | `bpy.context.view_layer.objects.active = obj` |
| `TreeError: ... has no enabled input 'X'` | wrong name, or the socket is disabled by a property | set the property first; run `probe_nodes.py` |
| `node_warnings` is always empty (seen) | read from the evaluated object | read `obj.modifiers[name].node_warnings` on the original after evaluating |
| Process dies, `EXCEPTION_ACCESS_VIOLATION` (seen) | stale reference to a rebuilt struct | refetch by name after every interface edit |
| Python error but the command exits 0 | Blender's default | `--python-exit-code 1` before `--python` |

To find the line of a crash, print with `flush=True` or start Python's `faulthandler`; buffered output is lost when the process dies.

## Geometry is wrong or missing

| Symptom | Cause | Fix |
|---|---|---|
| Nothing appears | no active Group Output link, or an invalid link | `gnkit.evaluate(obj)["warnings"]` lists invalid links; `gnkit.Tree.link` raises on a type mismatch |
| A primitive has size 0 or a wrong count, no warning (seen) | a field linked into a single-value socket | reduce it with Attribute Statistic or Sample Index |
| Tube ignores the radius (seen) | radius attribute unused by Curve to Mesh | drive the Scale input |
| All copies identical although the field varies | the field was evaluated on the instance geometry, not the points | evaluate on the points, or per instance after instancing |
| Copies offset far from their points | Collection Info without Reset Children, or source objects with unapplied transforms | enable Reset Children; apply transforms |
| Instances share one random value | Random Value with a constant ID | unlink ID, or feed Index |
| Values reshuffle when points are removed | no stable `id` | Set ID before deleting |
| Attribute node reads 0 (seen) | instance attribute read as Geometry | Attribute type Instancer |
| One instance more than expected on a curve or point cloud object (seen) | `depsgraph.object_instances` lists the generated mesh or cloud as an instance | count with `evaluated_geometry().instances_pointcloud()` |
| Scatter count far below Density Max (seen) | Poisson elimination | table in `fundamentals.md` |

## Simulation and baking

| Symptom | Cause | Fix |
|---|---|---|
| Frame 1 already moved | a step not scaled by Delta Time (it is 0 on frame 1) | multiply by Delta Time |
| Rendering one frame shows the start state or a wrong one (seen) | frames between were never simulated | bake, or set frames in order |
| Motion differs at another frame rate | per-frame constants | use Delta Time and exponential decay |
| Edits have no effect | a bake is being replayed | delete the bake, then re-bake |
| `bake.py` stops with "outputs no geometry" | the tree is empty on the last frame, so there is nothing to compare | choose an end frame on which something exists |
| Farm renders the unbaked result | disk cache not shipped, or absolute path | relative `//` directory and copy it, or pack |
| Attribute lost after the zone | anonymous attributes do not cross it | make it a state item or a named attribute |

## Modifier inputs

| Symptom | Cause | Fix |
|---|---|---|
| New default ignored | modifiers keep their own value | `set_input` |
| An input added later is 0 on existing objects (seen) | the modifier read the new socket before its default was set | set the modifier input; `declare_interface` does it |
| Values moved to the wrong sliders (seen) | group deleted and recreated with a changed declaration | rebuild in place |
| Out-of-range value accepted (seen) | Python bypasses slider limits | validate, or use `gnkit.set_input` |
| Keyframes stop working after porting | old data path | `gnkit.input_data_path` |
