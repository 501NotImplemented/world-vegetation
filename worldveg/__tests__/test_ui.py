import json

import pytest

from worldveg import countries, ui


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
    assert ui.problems(dict(xplane=str(tmp_path), dsftool=str(tmp_path / "DSFTool.exe"), data="d", country="RO")) == {}


def test_progress_follows_the_output():
    state = dict(done=0, total=1, part=0, text="")
    assert ui.progress("  40% of 900 MB", state) == pytest.approx(40) and "900 MB" in state["text"]
    assert ui.progress("[2/4] +46+023", state) == 25 and state["text"] == "Tile 2 of 4: +46+023"
    assert ui.progress("      200/400  31 s", state) == pytest.approx(37.5)
    assert ui.progress("    trees 5", state) == pytest.approx(37.5)


def test_status_names_the_stage_before_the_first_cell():
    state = dict(done=0, total=1, part=0, text="")
    ui.progress("[1/2] +46+023", state)
    ui.progress("    Preparing: airports", state)
    assert state["text"] == "Tile 1 of 2: +46+023\nPreparing: airports"
    assert ui.progress("      1/300  9 s", state) > 0 and state["text"] == "Tile 1 of 2: +46+023, cell 1 of 300"


def test_tiles_change_as_the_queue_goes():
    state = dict(done=0, total=1, part=0, text="")
    for line in ("Tiles: +46+023 +46+024 +46+025", "[1/3] +46+023", "[2/3] +46+024", "    failed", "[3/3] +46+025"):
        ui.progress(line, state)
    assert state["tiles"] == {"+46+023": "done", "+46+024": "failed", "+46+025": "now"}
    ui.progress("Finished: 3 tiles, failed: +46+024", state)
    assert state["tiles"]["+46+025"] == "done"


def test_finds_a_steam_copy_in_a_library_on_another_drive(tmp_path, monkeypatch):
    steam, library = tmp_path / "Steam", tmp_path / "Games"
    (steam / "steamapps").mkdir(parents=True)
    escaped = str(library).replace("\\", "\\\\")
    (steam / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders" {{ "1" {{ "path"\t\t"{escaped}" }} }}')
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(ui, "steam_folders", lambda: [steam])
    assert ui.find_xplane() == ""
    xplane = library / "steamapps/common/X-Plane 12"
    (xplane / "Custom Scenery").mkdir(parents=True)
    assert ui.find_xplane() == xplane.as_posix()


def test_country_bounds_come_from_the_largest_part():
    square = lambda w, s, e, n: [[[w, s], [e, s], [e, n], [w, n], [w, s]]]
    index = {"features": [{"properties": {"id": "fiji", "iso3166-1:alpha2": ["FJ"]}, "geometry": {
        "type": "MultiPolygon", "coordinates": [square(-180, -20, -179, -19), square(170, -22, 180, -12)]}}]}
    assert countries.parse_bounds(index) == {"FJ": (170, -22, 180, -12)}


def test_web_map_projection():
    assert ui.mercator(0, 0) == pytest.approx((0.5, 0.5))
    assert ui.mercator(-180, 85.0511) == pytest.approx((0, 0), abs=1e-4)


def test_bar_starts_again_after_the_download():
    state = dict(done=0, total=1, part=0, text="")
    assert ui.progress("  100% of 5 MB", state) == 100
    assert ui.progress("Preparing: borders", state) == 0


def test_window_shows_that_the_preparation_goes_on(tmp_path, monkeypatch):
    """The preparation of a country can take long with nothing to count, and 0% looked like a hang."""
    monkeypatch.setattr(ui.App, "load_countries", lambda self: None)
    app = ui.QApplication.instance() or ui.QApplication([])
    window = ui.App(tmp_path / "settings.json")
    now = [100.0]
    monkeypatch.setattr(ui.time, "monotonic", lambda: now[0])
    window.state = dict(done=0, total=1, part=0, text="", tiles={})
    window.receive("line", "[1/1] +46+023")
    window.receive("line", "    Preparing: OpenStreetMap lines of the whole country")
    assert window.bar.maximum() == 0                      # the bar moves without a value
    now[0] += 754
    window.tick()
    assert window.status.text().endswith("12:34")
    window.receive("line", "      1/4  800 s")
    window.tick()
    assert window.bar.maximum() == 1000 and window.bar.value() == 250
    assert window.status.text().endswith("cell 1 of 4")
    window.receive("line", "    Saving the tile")
    window.finish(0)
    assert window.bar.maximum() == 1000 and window.status.text() == "Done"
    app.processEvents()
