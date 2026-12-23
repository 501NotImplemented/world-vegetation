import json

import pytest

from worldveg import ui


def test_saving_keeps_settings_the_window_does_not_show(tmp_path):
    path = tmp_path / "s.json"
    path.write_text('{"cpu_mask": 5, "country": "UA"}')
    ui.save_settings(path, {"country": "RO"})
    assert json.loads(path.read_text()) == {"cpu_mask": 5, "country": "RO"}


def test_build_needs_real_paths_and_a_country(tmp_path):
    empty = dict(xplane="", dsftool="", data="", country="")
    assert len(ui.problems(empty)) == 4
    (tmp_path / "Custom Scenery").mkdir()
    (tmp_path / "DSFTool.exe").touch()
    assert ui.problems(dict(xplane=str(tmp_path), dsftool=str(tmp_path / "DSFTool.exe"), data="d", country="RO")) == []


def test_progress_follows_the_output():
    state = dict(done=0, total=1, part=0, text="")
    assert ui.progress("  40% of 900 MB", state) == pytest.approx(40) and "900 MB" in state["text"]
    assert ui.progress("[2/4] +46+023", state) == 25 and state["text"] == "Tile 2 of 4: +46+023"
    assert ui.progress("      200/400  31 s", state) == pytest.approx(37.5)
    assert ui.progress("    trees 5", state) == pytest.approx(37.5)
