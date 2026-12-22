"""Integration checks in a real Blender. Skipped when none is available.

Set BLENDER to the executable if `blender` is not on PATH. To go through a
Python launcher that forwards its arguments to Blender (a queue or a priority
wrapper), set BLENDER_LAUNCHER to that script instead.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT

import gnmath

LAUNCHER = os.environ.get("BLENDER_LAUNCHER")
BLENDER = LAUNCHER or os.environ.get("BLENDER") or shutil.which("blender")
pytestmark = pytest.mark.skipif(BLENDER is None, reason="Blender not found (set BLENDER)")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    out = tmp_path_factory.mktemp("blender") / "checks.json"
    command = [sys.executable, LAUNCHER] if LAUNCHER else [BLENDER]
    command += ["-b", "-t", "4", "--factory-startup", "--python-exit-code", "1",
                "--python", str(ROOT / "tests" / "blender_checks.py"), "--", str(out)]
    done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=3600)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    data = json.loads(out.read_text(encoding="utf-8"))
    for name, value in data.items():
        assert not (isinstance(value, dict) and "error" in value), f"{name}: {value['error']}"
    return data


def test_repeat_zone_matches_the_series(results):
    # the top slab is centred in its step and only fills Gap (0.82) of it
    top = gnmath.tower_height(16, 0.2, 0.93) - 0.2 * 0.93 ** 15 * (1 - 0.82) / 2
    assert results["tower"]["max_z"] == pytest.approx(top, abs=1e-4)
    assert results["tower"]["mesh_faces"] == 16 * 6


def test_rebuilding_keeps_modifier_values(results):
    assert results["rebuild"] == {"same_identifiers": True, "iterations": 5, "faces": 30}


def test_extending_a_group_in_use(results):
    # order follows the declaration, the edited value stays on its input, the new one gets its default
    assert results["extended"] == {"order": ["Geometry", "Width", "Height"], "height": 5.0, "width": 2.0}


def test_field_into_single_value_is_reported(results):
    assert any("invalid link" in w and "Size" in w for w in results["invalid_link"]["warnings"])


def test_probe_reports_menu_choices_and_item_collections(results):
    assert results["probe"] == {"mode": ["Evaluated", "Count", "Length"],
                                "bake": {"bake_items": ["socket_type", "name"]}}


def test_bounds(results):
    bounds = results["grid"]["bounds"]
    assert bounds["min"][2] == pytest.approx(0.0, abs=1e-4)
    assert 0.9 < bounds["max"][2] <= 0.98 + 1e-4  # base height plus amplitude
    assert bounds["max"][0] == pytest.approx(4.0 + 0.25 * 0.72 / 2, abs=1e-4)
    empty, _, full = results["growth"]["rows"]
    assert empty["bounds"] is None and full["bounds"]["max"][2] > 2.3


def test_bake_of_instances_is_verified(results):
    bake = results["bake"]
    assert bake["code"] == 0 and bake["matches"] is True
    assert bake["modes"].count("ANIMATION") == 1 and bake["modes"].count("STILL") == 1
    assert bake["after_reopen"]["instances"] == 3
    assert bake["after_reopen"]["mean"][0] == pytest.approx(12 / 24, abs=1e-4)
    assert bake["scene_end"] == 40  # a longer shot keeps its frame range


def test_mistakes_raise_readable_errors(results):
    messages = results["errors"]["messages"]
    assert len(messages) == 5, messages
    assert "0 input sockets named 'Iteration'" in messages[0]
    assert "takes" in messages[1] and "rejected" in messages[2]
    assert "cannot link" in messages[3] and "enabled" in messages[4]


def test_bundled_setups_report_no_warnings(results):
    rows = [results["tower"], results["grid"], results["scatter"], *results["growth"]["rows"]]
    assert [row["warnings"] for row in rows] == [[]] * len(rows)


def test_grid_instance_count(results):
    assert results["grid"]["instances"] == gnmath.grid_vertices(8, 0.25) ** 2
    assert results["grid"]["coarse_instances"] == gnmath.grid_vertices(8, 0.5) ** 2
    assert results["grid"]["mesh_verts"] == 0


def test_scatter_clear_zone_removes_points(results):
    scatter = results["scatter"]
    assert 0 < scatter["cleared"] < scatter["full"] <= 36 * gnmath.max_points_per_m2(0.11)


def test_scatter_rebuilt_after_clearing_the_scene_still_has_stones(results):
    scatter = results["scatter"]
    assert scatter["again"] > 0
    assert scatter["bounds"]["max"][2] > 0.03  # stones stand above the flat ground


def test_growth_opens_leaves(results):
    empty, half, full = results["growth"]["rows"]
    assert empty["mesh_faces"] == 0 and empty["instances"] == 0
    assert 0 < half["instances"] < full["instances"]
    assert 0 < half["mesh_faces"] <= full["mesh_faces"]


def test_simulation_zone_matches_the_reference_step(results):
    z = results["motes"]["z"]
    assert z["1"] == pytest.approx(1.7, abs=1e-5)  # first frame is the initial state
    for frame in ("2", "25"):
        expected, _ = gnmath.fall(1.7, int(frame) - 1, 24, 3.0, 4.0)
        assert z[frame] == pytest.approx(expected, abs=1e-3)


def test_wave_loops_after_one_second(results):
    loop = results["loop"]
    assert loop["count"] == 1089
    assert loop["loop_error"] < 1e-4
    assert loop["half_way_change"] > 0.5


def test_attribute_input_output_driver_and_warning(results):
    data = results["attributes"]
    assert data["z"] == pytest.approx([1.0, 2.0, 3.0])
    assert data["applied"] == pytest.approx([1.0, 2.0, 3.0])
    assert any("check message" in w for w in data["warnings"]), data["warnings"]
    assert data["driven_value"] == pytest.approx(3.0)


def test_inputs_keyframed_in_an_existing_file(results):
    assert results["existing_file"] == {"code": 0, "faces": [12, 48]}
