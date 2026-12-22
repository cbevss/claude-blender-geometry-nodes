# Workflows

Procedures with their decision points. Each one corresponds to a builder in `scripts/setups.py`, which is the working code to copy from.

## Contents

1. Building any tree from Python
2. Motion-graphics grid wave
3. Product scatter with a clear zone
4. Growth along a curve
5. Simulation and bake
6. Repeat zone
7. Driving and animating modifier inputs

## 1. Building any tree from Python

```python
import gnkit

group = gnkit.ensure_group("Rings")                     # rebuild in place
gnkit.declare_interface(group,
    [{"name": "Geometry", "type": "geometry"},
     {"name": "Count", "type": "int", "default": 12, "min": 1, "max": 500, "panel": "Layout"},
     {"name": "Radius", "type": "float", "default": 2.0, "min": 0.0, "subtype": "DISTANCE"}],
    [{"name": "Geometry", "type": "geometry"}])

t = gnkit.Tree(group)
ring = t.add("GeometryNodeCurvePrimitiveCircle", {"Resolution": t.input("Count"),
                                                  "Radius": t.input("Radius")})
cube = t.add("GeometryNodeMeshCube", {"Size": (0.2, 0.2, 0.2)})
copies = t.add("GeometryNodeInstanceOnPoints", {"Points": t.out(ring, "Curve"),
                                                "Instance": t.out(cube, "Mesh")})
t.output("Geometry", t.out(copies))
t.layout()                                              # keep the file editable by a person

modifier = gnkit.add_modifier(obj, group)
gnkit.set_input(obj, modifier, "Count", 24)
print(gnkit.evaluate(obj), gnkit.bounds(obj))
```

`t.add` takes node properties as keyword arguments and sets them before linking, so `data_type="FLOAT_VECTOR"` is in place before a vector is fed in. A link between a geometry socket and a number raises `TreeError` instead of leaving an invalid link. A field wired into a single-value socket can only be judged once the tree is complete, so it appears in `gnkit.evaluate(obj)["warnings"]` as `ERROR: invalid link ...`.

Capture Attribute and Bake nodes start without data sockets. Create the node, add items, then feed it:

```python
bake = group.nodes.new("GeometryNodeBake")
bake.bake_items.new("GEOMETRY", "Geometry")
t.feed(bake, "Geometry", t.out(copies))
```

Exit check: run the script twice; the second run prints the same counts.

## 2. Motion-graphics grid wave

Builder: `build_grid_wave`. Preset: `templates/grid-wave.loop.json`.

1. Decide the frame and the cell. Size 8 m at 0.25 m spacing is 33 x 33 = 1,089 bars. Vertices per side is `ceil(size / spacing) + 1`, computed in the tree so the input is spacing, not a vertex count.
2. Make the height a function of distance and Scene Time: `base + amplitude * (0.5 + 0.5 sin(2 pi (d / wavelength - speed * t)))`. Offsetting the sine to 0..1 keeps bars positive; a negative scale turns geometry inside out.
3. Put the bar's origin at its base (translate the unit cube up 0.5) so scaling Z grows upward.
4. Store the 0..1 wave value on the grid points, use it for height, and read it in the material with Attribute type **Instancer** for colour.
5. Choose the loop: speed 1 at 24 fps gives a 24-frame cycle.
6. Art direction: Fill 0.7 to 0.8 leaves a readable gap; a low three-quarter camera (about 25 to 35 degrees elevation) shows the profile of the wave, a top-down one flattens it.

Decision: no simulation. Every frame is independent, so it renders in any order and scrubs instantly.

## 3. Product scatter with a clear zone

Builder: `build_scatter`. Preset: `templates/scatter.product-clearing.json`. The builder makes its own ground plane; to scatter over an existing surface, run `gnkit.add_modifier(surface, scatter_group)` on it and set the same inputs.

1. Instance sources go in a collection that is not linked to the scene, so originals never render. Model them at true size with their origin at the base centre, apply object scale. (The bundled pebbles have a centred origin on purpose: they sit half buried.)
2. Collection Info with Separate Children and Reset Children, then Instance on Points with Pick Instance and a random index. Without Reset Children each source's world position is added to every copy.
3. Distribute Points on Faces, Poisson. Set Distance Min from the largest scaled footprint for objects that must not touch, smaller for a loose bed; Density Max from the estimate (`gnmath.py scatter`).
4. Clear zone: Object Info (Relative space) on the product, distance in the ground plane, Delete Geometry where it is less than Clear Radius. Set the radius to the product's half diagonal plus one instance. With no object set, the zone is centred on the modified object's origin.
5. Rotation: Align Rotation to Vector (Z to the face normal, factor = Align), then Rotate Rotation in **local** space by a random yaw. A global yaw on a slope tips instances off the surface.
6. Check: instances near the predicted count, none inside the radius, none visibly intersecting at the hero angle. Change Seed to move an unlucky stone; do not edit by hand.

## 4. Growth along a curve

Builder: `build_growth`. Preset: `templates/growth.reveal.json`.

1. Resample by length, then capture Spline Parameter Factor as `u` before anything trims.
2. Stem: Trim Curve from 0 to `min(front, 1)`; Curve to Mesh with Scale = radius times a taper that runs from 1 to 0.06 over Tip Length behind the front.
3. Leaves: Curve to Points by length on the same captured curve. Scale = `smoothstep((front - u) / window)`; delete points where it is near zero.
4. Orient: align Z to the tangent, then rotate locally by `index * 137.508 degrees`. Capture Index before deleting.
5. Keyframe only the Growth input. Everything else is derived, so retiming the reveal is two keyframes.
6. Check frame 1 (nothing), the middle (tapered tip, part-open leaves) and the last frame (all open).

Ease the keyframes, not the tree: the default Bezier interpolation already eases in and out.

## 5. Simulation and bake

Builder: `build_motes`. Preset: `templates/motes.dust.json`.

1. Confirm a simulation is needed. If position can be written as a function of time (constant drift, looping noise), use fields.
2. Emit initial points outside the zone; the zone's input is evaluated once.
3. State: the geometry, with velocity as a named attribute.
4. Inside, compute new velocity and new position from the incoming state, **capture both**, then store and move. Every change is multiplied by Delta Time.
5. Test against a reference with forces switched off (`gnmath.py fall`).
6. Save, then bake:

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/run_setup.py -- --preset templates/motes.dust.json --frames 1 --save out/motes.blend
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/bake.py -- --blend out/motes.blend --object Motes --frames 1-48 --out out/baked/motes.blend --report out/bake.json
```

Disk or packed:

| Target | Result here (900 points, 48 frames) | Choose when |
|---|---|---|
| Disk | 96 files, 1.06 MB beside the .blend | large caches, shared storage for a farm; ship the folder with the file |
| Packed | .blend of 1.06 MB (0.10 MB unbaked) | small caches, one file to send |

The bake data format is not guaranteed to be readable by another Blender version, so bake with the version that renders. Re-bake after any change upstream of the zone.

For a headless bake the script sets, on each entry of `modifier.bakes`: `bake_mode = 'ANIMATION'` (the default is `STILL`; a Bake node left on Still keeps it and caches one frame), a custom frame range, and for disk a relative `directory`; then calls `bpy.ops.object.geometry_node_bake_single(session_uid=..., modifier_name=..., bake_id=...)` with the object active.

## 6. Repeat zone

Builder: `build_tower`. Preset: `templates/tower.twist.json`.

1. State: accumulated geometry, height `Z`, `Scale`.
2. Each iteration: build one slab at `Z`, turn it `Iteration * Twist`, join it to the accumulation; pass `Z + h*Scale` and `Scale*Shrink` on.
3. Predict the result: total height `h (1 - s^n) / (1 - s)`; the top face is half a gap below that. The test suite checks the evaluated mesh against it.
4. Keep iteration counts modest. Join inside a loop copies the growing geometry every pass; for thousands of copies, generate points and instance on them instead.

## 7. Driving and animating modifier inputs

```python
gnkit.set_input(obj, modifier, "Growth", 0.5)
gnkit.keyframe_input(obj, modifier, "Growth", 0.0, frame=1)
gnkit.keyframe_input(obj, modifier, "Growth", 1.0, frame=36)
path = gnkit.input_data_path(obj, modifier, "Growth")
# 5.2+: modifiers["Growth"].properties.inputs.Socket_1.value
```

The same path works for drivers (`obj.driver_add(path)`). To feed an input from vertex data use `gnkit.bind_attribute(obj, modifier, "Density", "paint_weight")`; to name a field output, `gnkit.name_output_attribute`.

On a file that already exists:

```bash
blender -b --python-exit-code 1 --python scripts/set_inputs.py -- --blend shot.blend --object Scatter --list
blender -b --python-exit-code 1 --python scripts/set_inputs.py -- --blend shot.blend --object Scatter --set Density=40 --out shot_v2.blend
```

The input file is left unchanged unless `--out` names it.
