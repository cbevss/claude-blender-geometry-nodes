# Intermediate: product scatter, then edit the saved file

A pebble field scattered over a ground plane with a clear ring around a product block, followed by an input change made to the saved .blend without rebuilding anything.

## What it demonstrates

Poisson distribution, instancing from a collection, a clear zone driven by another object, stable per-point randomness, and addressing modifier inputs by name in an existing file.

## Commands

Run from the skill's root folder.

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/run_setup.py -- \
    --preset templates/scatter.product-clearing.json --frames 1 \
    --render out/intermediate/scatter.png --save out/intermediate/scatter.blend

blender -b --factory-startup --python-exit-code 1 --python scripts/set_inputs.py -- \
    --blend out/intermediate/scatter.blend --object Scatter \
    --set "Density=40" --set "Scale Max=2.0" --list --out out/intermediate/scatter_v2.blend
```

## Expected result

A render like `assets/previews/scatter-clear-zone.jpg` with about 1,100 stones around the block. The second command prints an `INPUTS` line of JSON showing Density 40 and Scale Max 2.0 and writes a new file; the original is unchanged.

`set_inputs.py` takes object, collection and material inputs by datablock name, for example `--set "Clear Object=Block"`.

## Status

Tested with Blender 5.3.1 (Cycles CPU, Windows). Both scripts were run with these arguments: the render reported 1,101 instances, and the edited file listed Density 40, Scale Max 2.0 and Clear Object Block.
