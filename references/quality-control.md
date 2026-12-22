# Quality control

Sign these off before a geometry node setup goes into a shot.

## Build

- [ ] Script runs from factory startup with `--python-exit-code 1` and exits 0.
- [ ] A second run on the saved file gives identical counts and keeps hand-set inputs.
- [ ] No socket is addressed by index into `node.inputs` or by identifier.
- [ ] `gnkit.evaluate` returns no warnings; it lists invalid links, which Blender does not.
- [ ] Every artist-facing value is a named input with a range and subtype.

## Geometry

- [ ] Instance, vertex and point counts match the plan: exact for grids and stacks, within about 10% for Poisson estimates (after subtracting any clear zone).
- [ ] `gnkit.bounds` agrees with the planned size.
- [ ] Instanced setups have no realised copies (`mesh_verts` counts only real geometry).
- [ ] No negative scales.
- [ ] No visible intersection with the product or between hero instances at the shot camera.
- [ ] Nothing floats or sinks: instance origins are at their bases.
- [ ] Extremes hold: each animated or preset input rendered at its minimum and maximum.

## Animation

- [ ] First, middle and last frames rendered and inspected.
- [ ] Loops: frame `n + 1` renders identically to frame 1.
- [ ] Reveals end complete: the last element is at full size on the last frame.
- [ ] Hold at least 12 frames on the finished form if text or a logo must be read with it.
- [ ] Motion does not depend on frame rate: all per-frame changes use Delta Time or Scene Time.
- [ ] Sampling: at least 8 instances per wavelength of any travelling wave.
- [ ] Fast instances have a stable `id` so motion blur matches copies between subframes.

## Simulation

- [ ] Matches a reference result with noise disabled (tolerance 0.001 m for the bundled motes).
- [ ] Baked with the Blender build that renders.
- [ ] Reopened file evaluates the last frame directly to the baked value.
- [ ] One frame rendered out of order is identical to the same frame rendered in sequence (mean absolute pixel difference 0 with the same samples and seed).
- [ ] Disk caches use relative paths and are included in the delivery.

## Render

- [ ] Instanced colour or value read with Attribute type Instancer and visibly varying.
- [ ] Viewport-only thinning is not active in the render.
- [ ] No fireflies or denoise smearing on small instances at the delivery samples; raise samples or size rather than blur.
- [ ] Small bright points survive the delivery codec: at 1080p, keep them at least 2 to 3 pixels across.

## Handover

- [ ] The .blend opens with packed or relative assets only.
- [ ] Presets name only inputs that exist and stay within range.
- [ ] Blender version recorded with the file.
