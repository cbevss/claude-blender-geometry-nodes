# Fundamentals

The model of geometry nodes that matters when the tree is written by a program: what is evaluated when, on which elements, and the numbers to plan with.

## Data flow and fields

Two kinds of node share one tree.

- **Data flow nodes** take geometry and return geometry (Set Position, Instance on Points). They run.
- **Field nodes** (Position, Math, Noise) are instructions. They do not run until a data flow node asks for them, and they run in that node's context: its geometry and its attribute domain.

The consequence that causes most bugs: **one field link, evaluated at two data flow nodes, can give two different answers.** A Position field read after a Set Position sees moved points. To freeze a value, evaluate it once with Capture Attribute (anonymous) or Store Named Attribute (named), then read the stored copy.

A field socket cannot drive a single-value socket such as a primitive's vertex count. Reduce it first (Attribute Statistic, Sample Index, Domain Size). Blender does not complain: in 5.3.1 a Position field linked into a cube's Size produced a zero-size cube with an empty warning list, and only `link.is_valid == False` shows it.

## Domains

| Domain | Element | Typical source |
|---|---|---|
| Point | vertices, curve control points, point cloud points | Set Position, Instance on Points |
| Edge, Face, Corner | mesh topology | materials, UVs, sharp edges |
| Curve | whole spline | per-strand random values |
| Instance | one reference plus a transform | Rotate Instances, per-copy attributes |
| Layer | Grease Pencil layer | Grease Pencil trees |

Reading an attribute on another domain interpolates it. Capture on the domain where the value is meaningful (per curve for a per-strand random number), not the one where it is consumed.

Attributes have defaults when unset: 0 for numbers and False for booleans. A misspelled attribute name therefore produces a silent zero.

## Instances

An instance is a reference to geometry plus a transform. A thousand instanced cubes hold one cube.

- Nodes that process geometry process each unique geometry once, so every copy gets the same edit. For unique edits per copy, realise first.
- The renderer and viewport support eight levels of nested instancing. Deeper trees must be realised before the output.
- Point attributes on the points become instance attributes, and both named and anonymous ones carry into Realize Instances.
- The built-in `id` attribute survives realising with duplicates resolved, and keeps motion blur and Random Value stable.

Measured in 5.3.1 with 100 cubes on a line: instanced, the evaluated geometry has 0 mesh vertices and 100 instances; after Realize Instances, 800 vertices and 600 faces. Realising multiplies memory by the copy count:

    realised vertices = instances x vertices per instance

1,089 bars of 8 vertices are 8,712 vertices and harmless. 10,000 rocks of 2,000 vertices are 20 million; keep those instanced. `python scripts/gnmath.py scatter --area 100 --density 100 --instance-verts 2000` prints the figure.

Realise only for: per-copy deformation, export to a format without instancing, physics that needs real meshes, or boolean operations.

## Zones

| Zone | What carries between iterations | Evaluated | Use for |
|---|---|---|---|
| Repeat | listed repeat items | all iterations within one frame | stacking, recursive subdivision, relaxation passes |
| Simulation | listed state items | one step per frame, from the previous frame's result | anything with velocity or history |
| For Each Geometry Element | outputs joined or gathered per element | once per element | per-element operations no field can express |

Pair zones from Python with `zone_input.pair_with_output(zone_output)`. Items are added on the **output** node: `output.state_items.new('VECTOR', 'Velocity')`, `output.repeat_items.new('FLOAT', 'Z')`. A Geometry item exists from the start. Item types are upper-case names such as `FLOAT`, `INT`, `BOOLEAN`, `VECTOR`, `RGBA`, `ROTATION`, `GEOMETRY`.

Nodes outside a zone can feed into it; links cannot leave it except through the zone's output.

### Simulation facts measured in 5.3.1

- The zone body runs on the first frame with **Delta Time = 0**, then 1/24 = 0.041667 s at 24 fps. A change not multiplied by Delta Time is applied on frame 1 as well.
- Frames reached in order 1, 2, 3, 4 advanced a test counter 1, 2, 3, 4. Jumping from frame 1 to frame 20 afterwards gave 5: one step, not nineteen.
- Returning to the start frame resets the state.
- Anonymous attributes do not pass through the zone unless they are state items. Store what the next step needs as a named attribute, or add a state item.

### Frame-rate independent motion

For drag `k` (1/s) and constant acceleration `a`, the exact velocity update over a step `dt` is

    v' = v * exp(-k*dt) + (a / k) * (1 - exp(-k*dt))
    x' = x + v' * dt

Terminal velocity is `a / k` at any frame rate. With gravity 3 and drag 4 the motes fall at 0.75 m/s. The bundled tree matched `gnmath.fall` to within 0.001 m over 24 and 47 steps (the reference heights from 1.7 m are 1.119153 and 0.403491).

The common shortcut `v = v * 0.95` per frame changes behaviour between 24 and 60 fps and cannot be tuned in seconds.

## Randomness

`Random Value` is a hash of (ID, Seed), not a stream. With the ID socket unlinked it uses the `id` attribute when present, otherwise the index.

- Distribute Points on Faces writes a stable `id`, so changing density or deleting points leaves the others' values alone.
- After Delete Geometry on indices without `id`, values shift. Store an `id` with Set ID first.
- Give each property its own seed (seed, seed+1, seed+2); one seed for scale and rotation correlates them.

## Poisson scatter counts

Density Max is a ceiling on attempts, not a promise. Measured on a 20 x 20 m grid in 5.3.1:

| Distance Min | Density Max | Points per square metre | Share of requested |
|---|---|---|---|
| 0.2 m | 5 | 3.76 | 75% |
| 0.2 m | 20 | 8.81 | 44% |
| 0.2 m | 100 | 13.46 | 13% |
| 0.2 m | 500 | 15.71 | 3% |
| 0.4 m | 5 | 2.17 | 43% |
| 0.4 m | 20 | 3.28 | 16% |
| 0.4 m | 100 | 3.95 | 4% |
| 0.4 m | 500 | 4.21 | 1% |

Two reference densities for minimum spacing `d`:

    hexagonal ceiling      2 / (sqrt(3) d^2)     = 1.155 / d^2
    random saturation      0.547 * 4 / (pi d^2)  = 0.697 / d^2

The measurements stay under the random saturation value `s`, and `n = D*s / (D + s)` (D = Density Max) fits all eight within +3% to +10%. `gnmath.poisson_estimate` implements it. It is a fit to these measurements, not a documented property of the node.

To hit a count: choose `d` for the look (at least the largest scaled footprint if nothing may touch; the bundled pebble preset uses 0.11 m for stones up to about 0.28 m wide, so they overlap like a loose bed), then raise Density Max until the count stops mattering. To approach saturation costs many rejected candidates, so stop near 5 times `s`.

## Curves to meshes

- Curve to Mesh sweeps the profile along each spline. **The `radius` attribute no longer scales it**: since 4.5 the node has a Scale input. In 5.3.1, a curve with Set Curve Radius 0.25 and a unit circle profile produced a tube of radius 1.0.
- Capture Spline Parameter before Trim Curve if the value must refer to the whole curve.
- Trim Curve does not support cyclic splines.
- Resample first (Length mode) so captured values and tapers have enough samples; 2.5 cm suits a metre-scale subject.
- Fill Caps closes the ends with n-gons when the profile is cyclic.

## Growth timing

For a growth input `g` in 0 to 1 and leaves that each take a fraction `w` of the curve to open:

    front      = g * (1 + w)
    stem end   = min(front, 1)
    leaf scale = smoothstep((front - u) / w)      u = leaf position, 0 to 1

The factor `(1 + w)` lets the last leaf finish exactly at `g = 1`. Without it the tip leaf is left half open on the final frame.

Successive leaves turned by the golden angle, 137.508 degrees, do not line up into rows at any small multiple.

## Loops

A field driven by Scene Time loops when every time-dependent term completes a whole number of cycles. For a wave at `speed` cycles per second the period is `fps / speed` frames: speed 1 at 24 fps loops over frames 1 to 24, with frame 25 equal to frame 1. Noise does not loop unless sampled around a circle in 4D.

Spatial sampling: keep at least 8 instances per wavelength, or the wave reads as steps. A 2.4 m wavelength at 0.25 m spacing gives 9.6.
