import pytest

import make_previews

Image = pytest.importorskip("PIL.Image")


def frames(tmp_path, count):
    for index in range(count):
        Image.new("RGB", (64, 36), (index * 60, 20, 20)).save(tmp_path / f"f_{index:04d}.png")
    return str(tmp_path / "f_*.png")


def test_gif_keeps_every_frame_and_holds_the_last(tmp_path):
    out = tmp_path / "a.gif"
    assert make_previews.main(["gif", frames(tmp_path, 4), "--width", "32", "--hold", "1", "--out", str(out)]) == 0
    with Image.open(out) as gif:
        assert gif.size == (32, 18) and gif.n_frames == 4
        gif.seek(3)
        assert gif.info["duration"] == 1040


def test_still_is_not_upscaled(tmp_path):
    out = tmp_path / "a.jpg"
    frames(tmp_path, 1)
    assert make_previews.main(["still", str(tmp_path / "f_0000.png"), "--out", str(out)]) == 0
    with Image.open(out) as image:
        assert image.size == (64, 36)


def test_missing_frames_are_reported(tmp_path, capsys):
    assert make_previews.main(["gif", str(tmp_path / "none_*.png"), "--out", str(tmp_path / "a.gif")]) == 2
    assert "no file matches" in capsys.readouterr().err
