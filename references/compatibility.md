# Compatibility

Tested on Blender 5.3.1 (hash 6dba84d904e6) on Windows 11, background mode, factory startup, Cycles on CPU. No other Blender version or operating system was run.

## Matrix

| Item | Status | Notes |
|---|---|---|
| `gnkit`, `setups`, `run_setup`, `set_inputs`, `bake`, `probe_nodes` on 5.3.1 | Tested | 5.3.1, Windows |
| `gnmath.py` and non-Blender tests | Tested | Python 3.13, Windows |
| Test suite on Ubuntu with Python 3.13 | Documented, not tested | the bundled CI workflow; not run before publication |
| Modifier inputs through `modifier.properties` (5.2 and later) | Tested | 5.3.1 only; 5.2 not run |
| `gnkit` fallback to `modifier["Socket_N"]` for 4.x, 5.0, 5.1 | Documented, not tested | from the 5.2 Python API release notes |
| Bundled setups on 4.2 LTS or 4.5 LTS | Conceptual | expected to fail in places, see below |
| macOS and Linux | Conceptual | scripts use `pathlib` and no shell features |
| GPU rendering of the setups | Conceptual | only CPU was run |
| Opening the saved files in the Blender interface | Conceptual | no window was opened; node layout is unreviewed |

## What differs between releases

| Change | Version | Effect on scripts | Source |
|---|---|---|---|
| Group sockets moved to `tree.interface` (`new_socket`, `new_panel`) | 4.0 | `tree.inputs.new` no longer exists | 4.0 Python API notes |
| Curve to Mesh gained Scale; `radius` no longer read | 4.5 | tubes built with Set Curve Radius render at full profile size | 4.5 notes; confirmed on 5.3.1 |
| Several built-in node options became menu **inputs** | 5.0 | `node.mode = ...` becomes `node.inputs["Mode"].default_value = "Length"` | 5.0 notes; Resample Curve confirmed |
| String to Curves options became sockets, new Font socket type | 5.1 | property assignments fail | 5.1 notes |
| Modifier inputs are RNA properties | 5.2 | `modifier["Socket_2"] = x` raises `TypeError: id properties not supported for this type` | 5.2 Python API notes; confirmed on 5.3.1 |
| Compare and Random Value socket identifiers changed | 5.2 | identifier lookups break; name lookups do not | 5.2 Python API notes |
| Curve to Mesh gained Miter Scale; Realize Instances gained Preserve Normals | 5.3 | extra inputs; index-based input lists shift | 5.3 notes; sockets confirmed |

## Modifier input API

```python
# 5.2 and later
inputs = modifier.properties.inputs
inputs.Socket_1.value = 5.0
inputs.Socket_1.type = "ATTRIBUTE"
inputs.Socket_1.attribute_name = "weight"
modifier.properties.outputs.Socket_3.attribute_name = "height"

# before 5.2
modifier["Socket_1"] = 5.0
modifier["Socket_1_use_attribute"] = True
modifier["Socket_1_attribute_name"] = "weight"
obj.update_tag()
```

Node warnings are recorded on the original object's modifier (`obj.modifiers[name].node_warnings`), also in background mode; the evaluated copy reports none.

Observed on 5.3.1: assigning `value` re-evaluates the object without `update_tag()`; values outside the socket's minimum and maximum are accepted from Python; a Menu input takes the item name and rejects unknown names with `TypeError`.

## Porting a script

1. Run `scripts/probe_nodes.py --node TYPE` on the target version for every node type the script creates.
2. Replace index and identifier socket access with name lookup.
3. Check each former node property that may now be a menu socket.
4. Move modifier input assignment to `gnkit.set_input`.
5. Run once and compare `gnkit.evaluate` counts with the old version's.

## File compatibility

A file saved in a newer release may use nodes or socket types an older one does not have. Baked simulation data is not guaranteed to load in another version. Bake and render with the same build.
