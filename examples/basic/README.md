# Basic: a looping grid wave

One node tree, no simulation: 1,089 instanced bars whose height is a travelling sine of their distance from the centre and the scene time.

## What it demonstrates

Declaring an interface, planning counts from spacing, fields read at instancing time, per-copy colour through an instance attribute, and a loop length derived from the speed.

## Command

Run from the skill's root folder.

```bash
python scripts/gnmath.py grid --size 8 --spacing 0.25 --wavelength 2.4 --speed 1 --fps 24
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/run_setup.py -- \
    --preset templates/grid-wave.loop.json --frames 1-24 --width 480 --height 270 --samples 24 \
    --render out/basic/wave.png --report out/basic/wave.json
```

## Expected result

The first command reports 33 vertices per side, 1089 instances, 9.6 samples per wavelength and a loop of 24 frames. The second writes `wave_0001.png` to `wave_0024.png`; every row of the report has `instances: 1089`, `mesh_verts: 0` and no warnings. Assemble the preview with:

```bash
python scripts/make_previews.py gif "out/basic/wave_00*.png" --out out/basic/wave.gif
```

## Status

Tested with Blender 5.3.1 (Cycles CPU, Windows). The planner and the render were run with these arguments; frames took 2 to 4 seconds each on four threads.
