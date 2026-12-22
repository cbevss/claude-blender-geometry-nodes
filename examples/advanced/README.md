# Advanced: product shot with growth and a baked simulation

Three setups in one scene: the pebble field clears around the product, a vine grows around it over 36 frames and holds for 12, and a simulation zone drops warm motes through the frame. The simulation is baked, then frames are rendered out of order.

## What it demonstrates

Composing setups from a script, keyframing a modifier input, baking headless, and proving that a baked frame can be rendered without playing the frames before it.

## Commands

Run from this folder.

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python hero_shot.py -- --save out/hero.blend

blender -b -t 4 --factory-startup --python-exit-code 1 --python ../../scripts/bake.py -- \
    --blend out/hero.blend --object Motes --frames 1-48 --out out/baked/hero.blend --report out/bake.json

blender -b -t 4 --factory-startup --python-exit-code 1 --python render_frames.py -- \
    --blend out/baked/hero.blend --frames 48,14 --out out/hero
```

Keep the `out/baked/bake` folder beside the baked file: that is the cache.

## Expected result

`bake.py` prints a `BAKE` line with `"matches": true`, 260 points, and 96 cache files (about 0.3 MB). `hero_0048.png` looks like `assets/previews/hero-shot.jpg`: vine complete, motes still falling.

## Status

Tested with Blender 5.3.1 (Cycles CPU, Windows), all three commands as written: the bake reported 260 points, mean height 1.742697 m (third value of `mean`) both during the bake and after reopening. Frame 14 rendered from the baked file after frame 48 was pixel-identical to frame 14 of the unbaked file played from frame 1.
