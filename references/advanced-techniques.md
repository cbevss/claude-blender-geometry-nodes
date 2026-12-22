# Advanced techniques

What separates a tree that demonstrates an effect from one a production can keep using.

## Design the interface as the product

The group inputs are what the artist and the next script see.

- Expose intent, not implementation: `Growth` 0 to 1, not trim factors; `Spacing`, not vertex counts.
- Give every number a range and a subtype (`DISTANCE`, `FACTOR`, `ANGLE`) so units and slider limits are right. Set the subtype before the limits.
- Group with panels once there are more than about six inputs.
- One input per decision. Two inputs that must agree will one day disagree.
- Keep names stable. Scripts, presets and animators all address them.

## Versioning a tree that is already in use

`declare_interface` keeps a socket when name, direction and type match, so identifiers and the values keyed to them survive. Therefore:

- Adding an input anywhere in the list is safe when rebuilding in place. `declare_interface` restores the declared order and gives the new input its default on modifiers that already use the group; with plain `new_socket` they get 0.
- Renaming or retyping an input is a new socket; copy the old values across first with `get_input` and `set_input`.
- Deleting the group and recreating it is safe only if the declaration never changes. Measured: with `Amplitude` set to 5.0, recreating a group that gained `Size` as a new first input moved the 5.0 to `Size`.
- Changing an interface default does not update modifiers that already exist. Set the modifier input.

## Stale references

Blender's Python objects point straight at internal memory. The API documentation's advice applies with force here: after changing a container, fetch the item again by name.

| Edit | Re-fetch afterwards |
|---|---|
| interface sockets or their defaults | `modifier.properties.inputs.ID`, `group.interface.items_tree` entries |
| zone or capture items | the node's sockets |
| adding a bake node or zone, evaluating | `modifier.bakes` entries |
| any re-evaluation | `evaluated_geometry()` and its components |

In 5.3.1, holding `modifier.properties.inputs.Socket_1` while the default of a Menu input changed, then assigning to the held object, ended the process with `EXCEPTION_ACCESS_VIOLATION`. A simpler edit did not crash in a second test, which is the danger: it works until it does not.

## Passing data to the shader

| Want | Tree | Material |
|---|---|---|
| per-vertex value on real mesh | Store Named Attribute, point domain | Attribute node, Geometry |
| per-copy value on instances | store on the points before Instance on Points, or on the Instance domain after | Attribute node, **Instancer** |
| per-face corner UVs from a primitive | store the primitive's `UV Map` output as `FLOAT2` on the Corner domain | UV Map or Attribute node |

Realising just to colour copies is a memory cost with no visual gain.

## Field evaluation habits

- **Capture, then modify.** Anything derived from Position, Normal or Index that must survive a topology or position change is captured first.
- **One captured attribute, many readers** beats re-deriving: the values cannot drift apart, and noise is evaluated once.
- **Sample other geometry** with Sample Nearest Surface or Sample Index; anonymous attributes cannot be read on unrelated geometry.
- **Use selections to limit an edit.** Set Position and Capture Attribute (5.2 and later) take one, which says which elements change without building a Switch around the value.

## Art-directable randomness

- A separate seed per property, derived from one Seed input, so a single number re-rolls the whole arrangement.
- Weight instance choice by ordering the collection and mapping a random float through Float Curve or Map Range into the index.
- Clamp the extremes: scale 0.45 to 1.15 reads as one material; 0.1 to 2 reads as two different objects.
- Fix hero placements by deleting scatter inside a zone and placing hand-posed objects there, rather than searching seeds.

## Field drivers instead of keyframes

Feed Scene Time, proximity to an animated empty, or a named attribute into the field. A proximity falloff (distance to object, Map Range smoothstep, multiply into scale or height) gives an animator a handle they can move by hand while the tree stays procedural.

## Audio-reactive input

Blender 5.2 added Sample Sound Frequencies. Its sockets were not exercised here; probe the node before use. The portable alternative is to keyframe a float input from an analysis done outside Blender with `gnkit.keyframe_input`.

## Nodes added recently that change old recipes

Listed from the release notes; none of these are used by the bundled setups, so probe before relying on them.

| Release | Addition | Replaces |
|---|---|---|
| 5.0 | volume grid nodes (Field to Grid, SDF filters), bundles, closures | OpenVDB round trips, duplicated group variants |
| 5.2 | lists, Cluster by Distance and Merge Points, Mesh Bevel | index bookkeeping, custom weld logic |
| 5.3 | Construct Curves, Miter Scale on Curve to Mesh, grid solver nodes | per-curve point wrangling, radius hacks at corners |

## Performance

In order of effect:

1. Keep instances unrealised.
2. Reduce source mesh density; a scatter stone needs tens of vertices at distance.
3. Gate heavy branches on Is Viewport to thin previews, and check that the render path is the one measured.
4. Put a Bake node after an expensive static branch so animation does not recompute it.
5. Avoid Join inside long repeat zones.

Measure with render time and the counts from `gnkit.evaluate`, not by feel.
