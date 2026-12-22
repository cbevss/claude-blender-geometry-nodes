---
name: blender-geometry-nodes
description: "Writes Blender geometry node trees in Python: interfaces, fields, instancing, scattering, curve growth, simulation and repeat zones, baking, modifier inputs. Use for procedural motion graphics, or when a node script breaks after a Blender upgrade, sockets are not found, inputs will not set, or a simulation renders wrong. Not for bmesh modelling (blender-procedural-modelling), physics (blender-physics-simulation) or bpy basics (blender-python)."
license: MIT
compatibility: "Scripts need Blender 5.3 (tested on 5.3.1); the modifier-input code path for 4.x is untested. gnmath.py and the tests run on Python 3.10+ without Blender."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: blender
---

# Blender Geometry Nodes

Build node trees from Python that still work on the second run, in the next release and on a render farm, then prove it by measuring the evaluated geometry. The core principle: **a node script is not finished when it runs without an exception.** Invalid links, ignored radii, unplayed simulations and empty selections all fail silently, so every build ends with counts, bounds and a rendered frame.

## Settle first

Inspect before writing code:

- The Blender version that will render (`blender --version`). Names and the modifier API differ across releases.
- Existing node groups and modifiers on the target object, and whether anyone has keyed their inputs. Rebuild in place if so.
- The object's type. On a curve or point cloud object the dependency graph lists generated geometry as an extra instance (see rules).
- Frame range and frame rate, if anything moves.

Ask only when the answer changes the design: does the effect depend on history (simulation zone) or only on time (plain fields, always preferred); what an artist must be able to change (those become group inputs); and whether another tool needs real geometry (export, physics, per-copy shading that attributes cannot express).

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Motion that is a function of time | Scene Time into fields; any frame renders directly | a simulation zone |
| State that carries over (velocity, accumulation) | simulation zone, then bake | rendering it unbaked out of order |
| Fixed number of dependent steps (stacking, subdivision) | repeat zone | chains of copied node groups |
| Many copies of one shape | Instance on Points | Realize Instances before it is needed |
| Per-copy colour or value | store an attribute on the points; read it in the shader with Attribute type Instancer | realising to get attributes |
| Even spacing with no overlaps | Distribute Points on Faces, Poisson | assuming the count equals area times Density Max |
| Tube or ribbon | Curve to Mesh with its Scale input | Set Curve Radius alone, which Curve to Mesh no longer reads |
| A value that survives topology change | Capture Attribute before the change | reading Position or Spline Parameter afterwards |

## Workflow

1. **Probe the names.** For every node not already proven on this version, run `scripts/probe_nodes.py --node TYPE --set prop=value`. It prints sockets, enum values, menu choices, and item collections (`capture_items`, `bake_items`) that must be filled before the node has sockets. Exit check: names copied from its output, not from memory.
2. **Declare the interface first**, with ranges, subtypes and panels, using `gnkit.declare_interface`. Exit check: each value an artist needs is an input; nothing else is.
3. **Plan the numbers** with `scripts/gnmath.py`: instance counts, loop length, growth timing, stack height. Exit check: a predicted count or bound written down.
4. **Build with `gnkit.Tree`.** Set node properties before feeding inputs; address sockets by name; let `link` reject mismatched types. Exit check: the script runs twice in a row and the second run keeps modifier values.
5. **Drive the modifier** with `gnkit.set_input` / `keyframe_input`. Exit check: `gnkit.get_input` reads the value back and the measured geometry changed.
6. **Measure** with `gnkit.evaluate` (counts, node warnings, invalid links) and `gnkit.bounds` (world-space extent, instances included). Exit check: both match step 3, `warnings` is empty.
7. **Render stills** at the extremes: first frame, a middle frame, last frame, and input minimum and maximum. Look at them.
8. **Bake** anything stateful with `scripts/bake.py`. Exit check: its report has `"matches": true`.

## Rules and reasons

- **Address sockets by visible name among enabled sockets, never by index or `Socket_2`.** Blender 5.2 renamed identifiers on Compare and Random Value, and hidden typed variants share names.
- **Set `data_type`, `operation`, `mode` before touching inputs.** They change which sockets exist.
- **Create sockets with base types** (`NodeSocketFloat`), then assign `subtype`. `NodeSocketFloatFactor` is rejected by `interface.new_socket`.
- **Rebuild by clearing nodes, not by deleting the group.** Modifier values are stored against socket identifiers. A recreated group hands out identifiers by position, so inserting one input first silently moves every saved value onto its neighbour.
- **Never hold `modifier.properties.inputs.X` across an interface edit.** Blender rebuilds it; writing through the old reference crashed 5.3.1 with an access violation. Fetch it again each time.
- **Since 5.2 use `modifier.properties.inputs.ID.value`.** `modifier["Socket_2"] = 1.0` raises `TypeError`. Older releases only have the ID-property form.
- **Give new inputs their value on existing modifiers.** A socket added to a group in use arrives as 0 there, whatever default is assigned afterwards. `gnkit.declare_interface` writes the declared default to them.
- **Check ranges yourself.** Python accepts 100 on an input declared 0 to 10; `gnkit.set_input` refuses it.
- **Keep the `GeometrySet` in a variable** while reading `evaluated_geometry()`. `obj.evaluated_get(dg).evaluated_geometry().pointcloud.points` raises `ReferenceError` because the set is already freed.
- **Count instances from `instances_pointcloud()`**, not `depsgraph.object_instances`: the graph also lists a curve object's generated mesh as an instance.
- **Read `node_warnings` from the original object's modifier** after evaluating. The evaluated copy's list is always empty, so a check written against it passes whatever happens.
- **A bad link is not an exception, or even a warning.** Geometry into a Float socket, or a field (Position, Random Value) into a single-value socket such as a cube's Size, creates a link with `is_valid == False` and `node_warnings` stays empty. `gnkit.Tree.link` refuses the first kind; `gnkit.evaluate` reports the second.
- **A simulation zone runs on the first frame with Delta Time 0.** Multiply every change by Delta Time, or it is applied once before the shot starts.
- **Compute all new state from the old geometry, capture it, then write.** A Set Position followed by a field that reads Position sees the moved points.
- **Jumping to a frame does not simulate the frames between.** Play sequentially or bake.
- **Make decay frame-rate independent**: `v * exp(-k*dt) + (a/k) * (1 - exp(-k*dt))`.
- **Capture Index before Delete Geometry** when something (phyllotaxis angle, colour) must stay attached to an element.

## Failure, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| `KeyError` or wrong socket after an upgrade | index or identifier lookup | `gnkit.socket_of(node, "Name")`; probe the node |
| Modifier shows the value, render uses another | edited the interface default, which existing modifiers ignore | set the modifier input |
| Built without error but a size or count is wrong | field linked into a single-value socket | read `evaluate()["warnings"]`; reduce with Attribute Statistic or Sample Index |
| Tube has radius 1 everywhere | radius attribute not used by Curve to Mesh | feed radius into Scale |
| Shader attribute reads 0 on instances | Attribute node left on Geometry | `attribute_type = "INSTANCER"` |
| Far fewer scattered points than Density Max | Poisson elimination near the packing limit | see the table in `references/fundamentals.md`; raise Density Max or lower Distance Min |
| Simulation starts already displaced | per-frame change not scaled by Delta Time | multiply by Delta Time |
| Bake operator: "Context missing active object" | it polls the active object even with `session_uid` | set `view_layer.objects.active` |
| Script crashes Blender with no traceback | stale reference after an interface or collection change | refetch by name; run with `flush=True` prints to locate it |

## Acceptance criteria

- The build script runs twice on the same file with identical counts, and hand-set inputs survive.
- `gnkit.evaluate(obj)["warnings"]` is empty and counts are within the planned figure (exact for grids, stacks and line-based instancing).
- Instanced setups report `mesh_verts` only for real geometry; nothing is realised without a stated reason.
- Loops: the frame after the last equals the first (for a wave, `fps / speed` frames).
- Baked shots: reopening the file and jumping to the last frame reproduces the baked value; a frame rendered out of order equals the same frame rendered in sequence.
- Every input named in a preset exists in the interface and lies within its range.

## Scripts

Run inside Blender with `blender -b -t 4 --factory-startup --python-exit-code 1 --python SCRIPT -- ARGS`.

| Script | Purpose and command |
|---|---|
| `scripts/gnkit.py` | Library: groups, interface, nodes, zones, modifier inputs, counts and bounds. In a project script: `sys.path.insert(0, r"${CLAUDE_SKILL_DIR}/scripts"); import gnkit` |
| `scripts/setups.py` | Five working trees: grid wave, scatter, growth along curve, simulation motes, repeat-zone tower |
| `scripts/stage.py` | Camera, lights and Cycles CPU settings for review renders |
| `scripts/run_setup.py` | `blender -b -t 4 --factory-startup --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/run_setup.py" -- --preset "${CLAUDE_SKILL_DIR}/templates/growth.reveal.json" --frames 1,12,24 --render out/growth.png --report out/growth.json` |
| `scripts/set_inputs.py` | `blender -b --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/set_inputs.py" -- --blend scene.blend --object Scatter --set Density=40 --list --out scene_v2.blend` |
| `scripts/bake.py` | `blender -b -t 4 --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/bake.py" -- --blend scene.blend --object Motes --frames 1-48 --out baked/scene.blend` |
| `scripts/probe_nodes.py` | `blender -b --factory-startup --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/probe_nodes.py" -- --node GeometryNodeCurveToMesh` |
| `scripts/make_previews.py` | No Blender, needs Pillow: `python "${CLAUDE_SKILL_DIR}/scripts/make_previews.py" gif "out/basic/wave_00*.png" --out out/wave.gif` |
| `scripts/gnmath.py` | No Blender: `python "${CLAUDE_SKILL_DIR}/scripts/gnmath.py" scatter --area 36 --density 90 --min-distance 0.11` |

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | planning a tree: fields, domains, instances, zones, the numbers and formulas |
| `references/workflows.md` | building a scatter, wave, growth, simulation or repeat setup step by step |
| `references/advanced-techniques.md` | capture attributes, stable randomness, attribute-driven shading, art-directable controls |
| `references/compatibility.md` | targeting another Blender version or porting an old script |
| `references/troubleshooting.md` | something fails or renders empty |
| `references/quality-control.md` | signing off a setup before it goes into a shot |
| `references/sources.md` | checking where a claim comes from |
| `examples/basic/README.md` | first run: a looping grid wave |
| `examples/intermediate/README.md` | product scatter with a clear zone, then editing inputs in the saved file |
| `examples/advanced/README.md` | combined shot with a baked simulation rendered out of order |
| `templates/` | starting presets for each setup (inputs and keyframes as JSON) |

## Related skills

- `blender-procedural-modelling`: bmesh and modifier-based models, including the meshes worth instancing.
- `blender-python`: running headless, data API, context overrides, batch jobs.
- `blender-physics-simulation`: rigid bodies, cloth, force fields.
- `particle-simulation`: particle system design and art direction beyond one zone.
- `exploded-view-animation`, `procedural-vfx`: assembly motion and layered effects.
- `shader-development`: the materials that read the attributes written here.

If a neighbour is not installed, say where the boundary lies and carry on with the basics rather than stopping.
