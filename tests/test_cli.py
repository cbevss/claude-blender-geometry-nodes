"""Argument handling that must work without Blender."""
import subprocess
import sys

import pytest

from conftest import ROOT

import bake
import probe_nodes
import run_setup
import set_inputs


@pytest.mark.parametrize("script", ["gnmath", "run_setup", "probe_nodes", "set_inputs", "bake", "make_previews"])
def test_help_exits_zero(script):
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / f"{script}.py"), "--help"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout.lower()


def test_frame_specifications():
    assert run_setup.parse_frames("1,5,9") == [1, 5, 9]
    assert run_setup.parse_frames("1-4") == [1, 2, 3, 4]
    assert run_setup.parse_frames("1-9:4,2") == [1, 2, 5, 9]
    for bad in ("", "4-1", "a", "1-3:0", "-1"):
        with pytest.raises(ValueError):
            run_setup.parse_frames(bad)


def test_assignments():
    assert run_setup.parse_assignment("Clear Radius=0.9") == ("Clear Radius", 0.9)
    assert run_setup.parse_assignment("Mode=Line") == ("Mode", "Line")
    assert set_inputs.parse_set("Offset=[0,0,1]") == ("Offset", [0, 0, 1])
    assert set_inputs.parse_keyframe("Speed=48:2.0") == ("Speed", 48.0, 2.0)
    for bad in ("Speed", "=1"):
        with pytest.raises(ValueError):
            set_inputs.parse_set(bad)
    with pytest.raises(ValueError):
        set_inputs.parse_keyframe("Speed=2.0")


def test_bake_range_and_disk_stats(tmp_path):
    assert bake.parse_range("1-48") == (1, 48)
    for bad in ("48", "48-1", "a-b"):
        with pytest.raises(ValueError):
            bake.parse_range(bad)
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.blob").write_bytes(b"1234")
    assert bake.directory_stats(tmp_path) == {"files": 1, "bytes": 4}
    assert bake.directory_stats(tmp_path / "missing") == {"files": 0, "bytes": 0}


def test_wrong_input_is_reported_before_blender_is_needed(tmp_path, capsys):
    assert run_setup.main([]) == 2
    assert bake.main(["--blend", str(tmp_path / "none.blend"), "--object", "a", "--frames", "1-2",
                      "--out", str(tmp_path / "o.blend")]) == 2
    assert set_inputs.main(["--blend", str(tmp_path / "none.blend"), "--object", "a"]) == 2
    assert "no such file" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        probe_nodes.build_parser().parse_args([])
