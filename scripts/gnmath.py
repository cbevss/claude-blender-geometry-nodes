#!/usr/bin/env python3
"""Planning maths for the geometry node setups. Pure Python: no Blender needed.

Every function here has a counterpart in a node tree built by setups.py, so a
number can be planned on the command line and checked against the evaluated
geometry.

    python gnmath.py grid --size 8 --spacing 0.25 --wavelength 2 --speed 0.5 --fps 24
    python gnmath.py scatter --area 36 --density 40 --min-distance 0.2 --instance-verts 500
    python gnmath.py growth --window 0.2 --leaf-at 0.5 --growth 0.6
    python gnmath.py tower --iterations 12 --height 0.3 --shrink 0.9
    python gnmath.py fall --gravity 9.81 --drag 4 --fps 24 --frames 48 --start 3
"""
from __future__ import annotations

import argparse
import json
import math
import sys

# Fraction of the plane covered by disks placed one at a time at random until no
# more fit (random sequential adsorption). Dart-throwing Poisson disk sampling
# tends towards this; a hexagonal lattice (0.9069) is the geometric ceiling.
RSA_COVERAGE = 0.547


def grid_vertices(size: float, spacing: float) -> int:
    """Vertex count along one side of a Mesh Grid that gives `spacing` or slightly less."""
    if size <= 0 or spacing <= 0:
        raise ValueError("size and spacing must be positive")
    return max(2, int(math.ceil(size / spacing - 1e-9)) + 1)


def samples_per_wavelength(wavelength: float, spacing: float) -> float:
    if spacing <= 0:
        raise ValueError("spacing must be positive")
    return wavelength / spacing


def wave_height(distance: float, seconds: float, *, base: float, amplitude: float,
                wavelength: float, speed: float) -> float:
    """Height of one bar: base + amplitude * (0.5 + 0.5 sin(2 pi (d / wavelength - speed * t)))."""
    phase = 2.0 * math.pi * (distance / wavelength - speed * seconds)
    return base + amplitude * (0.5 + 0.5 * math.sin(phase))


def loop_frames(speed: float, fps: float, cycles: int = 1) -> float:
    """Frames after which a wave of `speed` cycles per second repeats exactly."""
    if speed <= 0:
        raise ValueError("speed must be positive for a loop")
    return cycles * fps / speed


def max_points_per_m2(min_distance: float, coverage: float = RSA_COVERAGE) -> float:
    """Approximate saturation density for points no closer than `min_distance` (metres)."""
    if min_distance <= 0:
        raise ValueError("min_distance must be positive")
    return coverage * 4.0 / (math.pi * min_distance ** 2)


def hex_points_per_m2(min_distance: float) -> float:
    """Geometric ceiling for the same constraint (hexagonal lattice)."""
    return 2.0 / (math.sqrt(3.0) * min_distance ** 2)


def poisson_estimate(density: float, min_distance: float) -> float:
    """Points per square metre Distribute Points on Faces (Poisson) is likely to give.

    density * s / (density + s), where s is the saturation density above. It
    came out 3 to 10 per cent high in eight measurements in Blender 5.3.1.
    """
    if min_distance <= 0:
        return density
    ceiling = max_points_per_m2(min_distance)
    return density * ceiling / (density + ceiling)


def scatter_plan(area: float, density: float, min_distance: float = 0.0,
                 instance_verts: int = 0) -> dict:
    """Estimated point count and what realising the instances would cost.

    With a minimum distance the count falls below Density Max well before the
    packing limit, so measure the result before relying on an exact number.
    """
    points = area * poisson_estimate(density, min_distance)
    limited_by = "density"
    if min_distance > 0 and density > max_points_per_m2(min_distance):
        limited_by = "min_distance"
    count = int(round(points))
    return {
        "points": count,
        "limited_by": limited_by,
        "unique_instance_verts": instance_verts,
        "realised_verts": count * instance_verts,
    }


def smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def growth_front(growth: float, window: float) -> float:
    """Arc-length factor the growth has reached. Overshoots 1 so the last leaf can finish."""
    return growth * (1.0 + window)


def leaf_scale(leaf_at: float, growth: float, window: float) -> float:
    """Scale (0..1) of a leaf at arc-length factor `leaf_at`."""
    if window <= 0:
        raise ValueError("window must be positive")
    return smoothstep((growth_front(growth, window) - leaf_at) / window)


def tower_height(iterations: int, height: float, shrink: float) -> float:
    """Top of a stack whose slab i is height * shrink**i tall (geometric series)."""
    if iterations < 0:
        raise ValueError("iterations must not be negative")
    if abs(1.0 - shrink) < 1e-9:
        return height * iterations
    return height * (1.0 - shrink ** iterations) / (1.0 - shrink)


def fall_step(z: float, velocity: float, dt: float, gravity: float, drag: float) -> tuple[float, float]:
    """One step of the simulation zone in setups.py, vertical axis, without wind.

    Velocity uses the exact solution of dv/dt = -g - k v over dt, so the terminal
    velocity (-g / k) does not depend on the frame rate. Position uses the new
    velocity. A point reaching the floor stops there.
    """
    if drag > 0:
        decay = math.exp(-drag * dt)
        velocity = velocity * decay - (gravity / drag) * (1.0 - decay)
    else:
        velocity -= gravity * dt
    z += velocity * dt
    if z <= 0.0:
        return 0.0, 0.0
    return z, velocity


def fall(start: float, frames: int, fps: float, gravity: float, drag: float) -> tuple[float, float]:
    """Height and velocity after `frames` steps starting at rest."""
    z, v = start, 0.0
    for _ in range(frames):
        z, v = fall_step(z, v, 1.0 / fps, gravity, drag)
    return z, v


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Plan the numbers behind the geometry node setups.")
    sub = parser.add_subparsers(dest="command", required=True)
    grid = sub.add_parser("grid", help="vertex counts, sampling and loop length for a wave grid")
    grid.add_argument("--size", type=float, default=8.0)
    grid.add_argument("--spacing", type=float, default=0.25)
    grid.add_argument("--wavelength", type=float, default=2.0)
    grid.add_argument("--speed", type=float, default=0.5, help="cycles per second")
    grid.add_argument("--fps", type=float, default=24.0)
    scatter = sub.add_parser("scatter", help="expected point count and realised cost")
    scatter.add_argument("--area", type=float, required=True, help="square metres")
    scatter.add_argument("--density", type=float, required=True, help="points per square metre")
    scatter.add_argument("--min-distance", type=float, default=0.0)
    scatter.add_argument("--instance-verts", type=int, default=0)
    growth = sub.add_parser("growth", help="scale of a leaf at a point in the growth")
    growth.add_argument("--window", type=float, default=0.2)
    growth.add_argument("--leaf-at", type=float, required=True)
    growth.add_argument("--growth", type=float, required=True)
    tower = sub.add_parser("tower", help="height of the repeat zone stack")
    tower.add_argument("--iterations", type=int, default=12)
    tower.add_argument("--height", type=float, default=0.3)
    tower.add_argument("--shrink", type=float, default=0.9)
    drop = sub.add_parser("fall", help="reference result for the simulation zone")
    drop.add_argument("--start", type=float, default=3.0)
    drop.add_argument("--frames", type=int, default=48)
    drop.add_argument("--fps", type=float, default=24.0)
    drop.add_argument("--gravity", type=float, default=9.81)
    drop.add_argument("--drag", type=float, default=4.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "grid":
            n = grid_vertices(args.size, args.spacing)
            actual = args.size / (n - 1)
            result = {
                "vertices_per_side": n,
                "instances": n * n,
                "actual_spacing": actual,
                "samples_per_wavelength": samples_per_wavelength(args.wavelength, actual),
                "loop_frames": loop_frames(args.speed, args.fps),
            }
        elif args.command == "scatter":
            result = scatter_plan(args.area, args.density, args.min_distance, args.instance_verts)
        elif args.command == "growth":
            result = {"front": growth_front(args.growth, args.window),
                      "leaf_scale": leaf_scale(args.leaf_at, args.growth, args.window)}
        elif args.command == "tower":
            result = {"height": tower_height(args.iterations, args.height, args.shrink)}
        else:
            z, v = fall(args.start, args.frames, args.fps, args.gravity, args.drag)
            result = {"z": z, "velocity": v,
                      "terminal_velocity": -args.gravity / args.drag if args.drag > 0 else None}
    except ValueError as problem:
        print(f"gnmath: {problem}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
