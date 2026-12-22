import json
import math

import pytest

import gnmath


def test_grid_vertices_gives_requested_spacing():
    assert gnmath.grid_vertices(8.0, 0.25) == 33
    assert 8.0 / (gnmath.grid_vertices(8.0, 0.3) - 1) <= 0.3
    assert gnmath.grid_vertices(0.1, 5.0) == 2
    with pytest.raises(ValueError):
        gnmath.grid_vertices(8.0, 0.0)


def test_wave_is_bounded_and_periodic():
    args = dict(base=0.1, amplitude=0.9, wavelength=2.4, speed=1.0)
    heights = [gnmath.wave_height(d / 7.0, d / 11.0, **args) for d in range(200)]
    assert min(heights) >= 0.1 - 1e-12 and max(heights) <= 1.0 + 1e-12
    period = gnmath.loop_frames(1.0, 24.0) / 24.0
    assert gnmath.wave_height(1.3, 0.2, **args) == pytest.approx(gnmath.wave_height(1.3, 0.2 + period, **args))
    # one wavelength further out has the same height
    assert gnmath.wave_height(1.3, 0.2, **args) == pytest.approx(gnmath.wave_height(3.7, 0.2, **args))


def test_packing_bounds():
    assert gnmath.hex_points_per_m2(1.0) == pytest.approx(1.1547, abs=1e-4)
    assert gnmath.max_points_per_m2(1.0) == pytest.approx(0.6965, abs=1e-4)


def test_scatter_plan_reports_the_binding_limit():
    free = gnmath.scatter_plan(36.0, 10.0, 0.0, 500)
    assert free == {"points": 360, "limited_by": "density", "unique_instance_verts": 500,
                    "realised_verts": 180000}
    assert gnmath.scatter_plan(36.0, 10.0, 0.1)["points"] < 360
    tight = gnmath.scatter_plan(36.0, 1000.0, 0.2)
    assert tight["limited_by"] == "min_distance"
    assert tight["points"] < 36 * gnmath.max_points_per_m2(0.2)


# (min distance, density max, points per square metre) counted on a 20 x 20 m grid in Blender 5.3.1
MEASURED = [(0.2, 5, 3.76), (0.2, 20, 8.81), (0.2, 100, 13.46), (0.2, 500, 15.71),
            (0.4, 5, 2.17), (0.4, 20, 3.28), (0.4, 100, 3.95), (0.4, 500, 4.21)]


@pytest.mark.parametrize("distance, density, measured", MEASURED)
def test_poisson_estimate_against_measurements(distance, density, measured):
    estimate = gnmath.poisson_estimate(density, distance)
    assert measured <= estimate <= measured * 1.11


def test_last_leaf_finishes_exactly_at_growth_one():
    assert gnmath.leaf_scale(1.0, 1.0, 0.2) == pytest.approx(1.0)
    assert gnmath.leaf_scale(1.0, 0.99, 0.2) < 1.0
    assert gnmath.leaf_scale(0.5, 0.0, 0.2) == 0.0
    # halfway through its window a leaf is at half size (smoothstep midpoint)
    assert gnmath.leaf_scale(0.5, 0.6 / 1.2, 0.2) == pytest.approx(0.5)


def test_tower_is_a_geometric_series():
    assert gnmath.tower_height(16, 0.2, 0.93) == pytest.approx(sum(0.2 * 0.93 ** i for i in range(16)))
    assert gnmath.tower_height(5, 0.2, 1.0) == pytest.approx(1.0)
    assert gnmath.tower_height(0, 0.2, 0.93) == 0.0


@pytest.mark.parametrize("fps", [24, 30, 60, 120])
def test_terminal_velocity_does_not_depend_on_frame_rate(fps):
    _, velocity = gnmath.fall(10000.0, fps * 5, fps, 3.0, 4.0)
    assert velocity == pytest.approx(-0.75, rel=1e-6)


def test_fall_stops_on_the_floor():
    assert gnmath.fall(1.0, 500, 24, 3.0, 4.0) == (0.0, 0.0)


def test_command_line(capsys):
    assert gnmath.main(["grid", "--size", "8", "--spacing", "0.25", "--speed", "1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["instances"] == 1089 and out["loop_frames"] == 24.0
    assert gnmath.main(["scatter", "--area", "1", "--density", "1"]) == 0
    assert gnmath.main(["grid", "--speed", "0"]) == 2
    assert math.isfinite(out["samples_per_wavelength"])
