# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/), and this project uses semantic versioning.

## [1.0.0] - 2026-12-22

### Added

- `SKILL.md` with a decision table, an eight-step workflow, rules with reasons and acceptance criteria.
- `scripts/gnkit.py`: build groups, interfaces, nodes, links and zones by name; set, keyframe and bind modifier inputs; measure evaluated geometry (counts, bounds, node warnings, invalid links).
- `scripts/setups.py`: grid wave, Poisson scatter with a clear zone, growth along a curve, falling motes in a simulation zone, repeat-zone tower.
- `scripts/run_setup.py`, `set_inputs.py`, `bake.py`, `probe_nodes.py` command-line tools, the `gnmath.py` planning calculator and `make_previews.py`.
- References on fields, instances, zones, workflows, compatibility across releases, troubleshooting and quality control, with measured Poisson scatter counts.
- Three examples, five JSON presets and rendered previews.
- Tests for the maths, argument handling and presets, plus integration checks that run when Blender is available.
