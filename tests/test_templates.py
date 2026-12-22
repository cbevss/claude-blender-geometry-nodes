"""The presets must load, and every input they name must exist in the setup they drive."""
import ast
import json

import pytest

from conftest import ROOT

import gnmath
import run_setup

PRESETS = sorted((ROOT / "templates").glob("*.json"))


def declared_inputs() -> dict:
    """setup name -> {input name: (min, max)}, read from setups.py without importing bpy."""
    tree = ast.parse((ROOT / "scripts" / "setups.py").read_text(encoding="utf-8"))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    table = next(n for n in tree.body if isinstance(n, ast.Assign)
                 and getattr(n.targets[0], "id", "") == "BUILDERS")
    result = {}
    for key, value in zip(table.value.keys, table.value.values):
        inputs = {}
        for node in ast.walk(functions[value.id]):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("_float", "_int", "_material"):
                limits = [ast.literal_eval(a) for a in node.args[2:4]]
                inputs[ast.literal_eval(node.args[0])] = tuple(limits) if len(limits) == 2 else None
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "name" and isinstance(v, ast.Constant):
                        inputs.setdefault(v.value, None)
        result[key.value] = inputs
    return result


def test_every_setup_is_known_to_the_runner():
    assert set(declared_inputs()) == set(run_setup.SETUPS)


def test_there_is_a_preset_for_every_setup():
    assert {run_setup.load_preset(p)["setup"] for p in PRESETS} == set(run_setup.SETUPS)


@pytest.mark.parametrize("path", PRESETS, ids=lambda p: p.stem)
def test_preset_matches_the_interface(path):
    preset = run_setup.load_preset(path)
    inputs = declared_inputs()[preset["setup"]]
    named = {**preset.get("inputs", {}), **preset.get("keyframes", {})}
    assert set(named) <= set(inputs), sorted(set(named) - set(inputs))
    for name, value in preset.get("inputs", {}).items():
        if inputs[name]:
            low, high = inputs[name]
            assert low <= value <= high, f"{name}={value}"


def test_presets_agree_with_their_descriptions():
    grid = json.loads((ROOT / "templates" / "grid-wave.loop.json").read_text(encoding="utf-8"))
    assert gnmath.loop_frames(grid["inputs"]["Speed"], 24) == 24
    motes = json.loads((ROOT / "templates" / "motes.dust.json").read_text(encoding="utf-8"))
    assert motes["inputs"]["Gravity"] / motes["inputs"]["Drag"] == pytest.approx(0.75)


@pytest.mark.parametrize("bad", [
    {"setup": "nothing"},
    {"setup": "tower", "extra": 1},
    {"setup": "growth", "keyframes": {"Growth": [[1]]}},
    {"setup": "scatter", "clear_object": "lamp"},
])
def test_bad_presets_are_rejected(tmp_path, bad):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        run_setup.load_preset(path)
