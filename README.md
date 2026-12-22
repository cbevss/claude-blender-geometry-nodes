<p align="center">
  <img src="assets/banner.svg" alt="Blender Geometry Nodes: Build geometry node trees from Python that keep working" width="100%">
</p>

# Blender Geometry Nodes

> With this skill installed, Claude can write Blender geometry node trees in Python, drive them by input name, bake them headless and check the result by measuring it.

[![Validate](https://github.com/cbevss/claude-blender-geometry-nodes/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-blender-geometry-nodes/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-blender-geometry-nodes?sort=semver)](https://github.com/cbevss/claude-blender-geometry-nodes/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

Node scripts tend to break quietly: a socket identifier changes between releases, a tube ignores its radius, a simulation renders its first state because no frame before it was played. This skill carries a small library that addresses everything by name, five working setups, and the failure cases found by running them on Blender 5.3.1.

![A seamless loop of 1,089 bars rising and falling in a radial wave](assets/previews/grid-wave-loop.gif)

`scripts/run_setup.py` with `templates/grid-wave.loop.json`, 24 frames, assembled by `scripts/make_previews.py`. Blender 5.3.1 Cycles CPU.

## What it does

- Creates node groups, interface sockets with ranges and panels, nodes, links and repeat and simulation zones from Python, rejecting mismatched links.
- Rebuilds a group in place so modifier values and keyframes survive.
- Sets, keyframes, drives and attribute-binds modifier inputs by their visible names, using the 5.2+ property API.
- Scatters with a clear zone around a product, animates grid waves, grows stems and leaves along a curve, simulates falling particles, stacks geometry in a repeat zone.
- Bakes simulation zones headless to disk or into the file, and verifies the bake by reopening it.
- Reports what a tree produced (instances, vertices, points, bounds, node warnings, links Blender silently ignores) and what the running Blender calls its nodes and sockets.

## Use cases

- A product hero shot with a procedural ground dressing that follows the product when it moves.
- A looping background wave for an end card, retimed by one input.
- A growth or reveal animation driven by two keyframes.
- Colour or layout variants of an existing .blend, changed by script without opening it.
- Porting a node script from 4.x to 5.x.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-blender-geometry-nodes --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-blender-geometry-nodes --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-blender-geometry-nodes.git ~/.claude/skills/blender-geometry-nodes
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-blender-geometry-nodes.git "$HOME\.claude\skills\blender-geometry-nodes"`. For a single project, clone into `.claude/skills/blender-geometry-nodes` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/blender-geometry-nodes`.

To update: `npx skills update blender-geometry-nodes --global`. To remove: `npx skills remove blender-geometry-nodes --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a task matches its description, or you can call it with `/blender-geometry-nodes`.

```text
/blender-geometry-nodes scatter small stones over this ground plane, keep 30 cm clear around the bottle
Build a node tree from Python that ripples a grid of cubes outward and loops every two seconds
My script does modifier["Socket_2"] = 5 and it fails in 5.3. Fix it
Grow a vine around the product over 48 frames, with leaves opening behind the tip
The simulation looks right in the viewport but renders wrong on the farm
Change the scatter density in shot_04.blend to 40 without rebuilding the node tree
```

## Example output

`examples/advanced/` composes three setups into one shot, bakes the simulation and renders frame 48 directly:

![A blue block on a pebble field, a leafy vine curving around it and warm motes falling](assets/previews/hero-shot.jpg)

`examples/advanced/hero_shot.py`, `scripts/bake.py`, `examples/advanced/render_frames.py`, Blender 5.3.1 Cycles CPU, 48 samples.

| Poisson scatter with a clear zone | Repeat zone | Growth |
|---|---|---|
| ![Pebbles around a block](assets/previews/scatter-clear-zone.jpg) | ![Twisting stack of brass slabs](assets/previews/repeat-tower.jpg) | ![A stem growing and opening leaves](assets/previews/growth-reveal.gif) |

All three come from `scripts/run_setup.py` with the presets in `templates/`, converted by `scripts/make_previews.py`.

One measured finding the skill carries, from a 20 x 20 m grid with Distance Min 0.2 m:

| Density Max | Points per square metre obtained |
|---|---|
| 5 | 3.76 |
| 20 | 8.81 |
| 100 | 13.46 |
| 500 | 15.71 |

## Compatibility

| Item | Status |
|---|---|
| Scripts and setups on Blender 5.3.1, Windows, Cycles CPU | Tested |
| `gnmath.py` and the tests without Blender, Python 3.13 | Tested |
| `gnkit` modifier fallback for 4.x, 5.0 and 5.1 | Documented, not tested |
| Bundled setups on 4.2 or 4.5 LTS | Conceptual; expected to need changes |
| macOS, Linux, GPU rendering | Conceptual |

The full matrix and the differences between releases are in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: Claude Code.

To run the scripts: Blender 5.3 (tested on 5.3.1). `gnmath.py` needs only Python 3.10 or newer (tested on 3.13); `make_previews.py` also needs Pillow. The tests need the packages in `tests/requirements.txt`.

## Repository structure

```text
SKILL.md              instructions Claude reads
references/           fields and numbers, workflows, advanced techniques,
                      compatibility, troubleshooting, quality control, sources
scripts/gnkit.py      tree builder, modifier inputs, measuring
scripts/setups.py     the five node setups
scripts/stage.py      review camera, lights and render settings
scripts/run_setup.py  build, drive, measure and render a setup
scripts/set_inputs.py list, set and keyframe inputs in a .blend
scripts/bake.py       bake and verify
scripts/probe_nodes.py  report node and socket names
scripts/gnmath.py     planning calculator, no Blender needed
scripts/make_previews.py  frames to GIF or JPEG
scripts/validate.py   structure check
templates/            JSON presets, one per setup
examples/             basic, intermediate, advanced
tests/                pytest suite
assets/               banner and rendered previews
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

The tests cover the planning maths (including the Poisson estimate against the measured counts), argument parsing, `--help` for each command, GIF and JPEG conversion, and that every preset names inputs that exist within their ranges. With `blender` on PATH, or `BLENDER` set to it (or `BLENDER_LAUNCHER` set to a Python script that forwards arguments to Blender), they also build every setup and check: the tower's height against its series, the simulation against a reference step, the wave loop, values surviving a rebuild and an added input, invalid link reporting, bounds, a bake of instances, attribute binding, a driver, keyframes written to an existing file and readable error messages. CI runs the validator and the tests on Ubuntu without Blender, so the Blender checks are skipped there.

Local run on Windows 11 with Python 3.13 and Blender 5.3.1: 62 tests passed, none skipped or failed; without Blender, 45 pass and 17 are skipped. The advanced example's commands were run as its README writes them; the basic and intermediate ones were run with the same arguments in one Blender session.

Not tested: any Blender other than 5.3.1, any operating system other than Windows, GPU rendering, and the Blender user interface.

## Troubleshooting

| Problem | What to do |
|---|---|
| `blender` not found | add Blender to PATH or call it by its full path |
| The command exits 0 although Python failed | pass `--python-exit-code 1` before `--python` |
| `enabled inputs: [...]` in an error | the socket name differs in your version; run `probe_nodes.py` |
| A simulation renders its first state | bake with `bake.py`, or render frames in order |
| Far fewer scattered objects than expected | Poisson spacing limits the count; see the table above |

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Can I edit the generated trees by hand?** Yes; nodes are laid out in columns. Re-running a builder replaces the nodes of its group but keeps the interface and the modifier values, so make lasting changes in the script.

**Why not use `bpy.ops` to add nodes?** Node operators need an editor context that does not exist in background mode. The data API does not.

**Does it work with the Essentials node-group assets?** The skill does not wrap them. They can be appended and then driven by name like any other group.

**Are instances exported to glTF or FBX?** Realise them first, or check your exporter's instancing support; this repository does not test export.

## Known limitations

- Five setups demonstrate the techniques; they are starting points, not an asset library.
- The For Each Geometry Element zone and volume grid, bundle, closure and list nodes are mentioned but have no tested setup.
- The Poisson estimate is a fit to eight measurements on a flat grid.
- The scatter clear zone is a circle in the ground plane, not the product's outline.
- Motes do not collide with anything but the floor plane.
- `bake.py` handles one object and modifier per run, and verifies positions on the last frame only, not other attributes.

## Related skills

- [blender-python](https://github.com/cbevss/claude-blender-python): running Blender headless, data API, contexts, batch jobs.
- [blender-procedural-modelling](https://github.com/cbevss/claude-blender-procedural-modelling): bmesh and modifier modelling.
- [blender-physics-simulation](https://github.com/cbevss/claude-blender-physics-simulation): rigid bodies, cloth, force fields.
- [particle-simulation](https://github.com/cbevss/claude-particle-simulation): particle design across tools.
- [procedural-vfx](https://github.com/cbevss/claude-procedural-vfx): noise, masks, trails and layered effects.
- [exploded-view-animation](https://github.com/cbevss/claude-exploded-view-animation): assembly and disassembly motion.
- [shader-development](https://github.com/cbevss/claude-shader-development): shader nodes and materials.

The collection hub is [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Reports of socket or API differences in other Blender versions, with `probe_nodes.py` output, are especially useful.

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). The previews are renders of procedural scenes generated by this repository's code; no third-party assets are included.
