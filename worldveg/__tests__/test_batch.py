import json
from types import SimpleNamespace

import pytest
from shapely.geometry import box

from worldveg import batch, dsf


def test_installs_only_verified_tiles_and_resumes(tmp_path, monkeypatch):
    s = SimpleNamespace(data_dir=tmp_path, custom_scenery=tmp_path / "cs", package_name="P",
                        batch_log=tmp_path / "batch.jsonl", extract="x")
    calls = []
    for lon in (24, 25):
        p = tmp_path / "packages/P" / dsf.tile_path(49, lon)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(lon))
    (tmp_path / "packages/P/SOURCES.txt").write_text("x")

    def step(command, tile, settings_file=None):
        calls.append((command, tile))
        return (command, tile) != ("verify", "+49+025"), '{"trees": 5}'
    monkeypatch.setattr(batch, "step", step)
    monkeypatch.setattr(batch.region, "load", lambda code, d, extract: box(24.1, 49.1, 25.9, 49.9))
    monkeypatch.setattr(batch.scenery, "no_land", lambda s, lat, lon: None)
    assert batch.run(s, ["A", "B"]) == ["+49+025"]
    assert (s.custom_scenery / "P" / dsf.tile_path(49, 24)).exists()
    assert not (s.custom_scenery / "P" / dsf.tile_path(49, 25)).exists()
    assert len(calls) == 4
    batch.run(s, ["A"])
    assert [t for _, t in calls[4:]] == ["+49+025"] * 2


def test_sea_tile_is_skipped_with_reason(tmp_path, monkeypatch):
    s = SimpleNamespace(data_dir=tmp_path, batch_log=tmp_path / "batch.jsonl", extract="x")
    monkeypatch.setattr(batch, "step", lambda *a: pytest.fail("a tile without land is not built"))
    monkeypatch.setattr(batch.region, "load", lambda code, d, extract: box(36.1, 44.1, 36.9, 44.9))
    monkeypatch.setattr(batch.scenery, "no_land", lambda s, lat, lon: "no land")
    assert batch.run(s, ["A"]) == []
    row = json.loads((tmp_path / "batch.jsonl").read_text(encoding="utf-8"))
    assert row == dict(tile="+44+036", region="A", ok=True, skipped="no land")
    assert batch.finished(tmp_path / "batch.jsonl") == set()


def test_southern_tile_reaches_the_command(tmp_path):
    """argparse took -33+151 after --tile for an option, so nothing south of the equator was built."""
    settings = tmp_path / "s.json"
    settings.write_text("{}")
    ok, text = batch.step("build", "-33+151", settings)
    assert not ok and 'set "country"' in text             # past the arguments, stopped by the empty settings


def test_tile_without_global_scenery_is_checked_again(tmp_path, monkeypatch, capsys):
    """The person may install Global Scenery for the area later."""
    s = SimpleNamespace(data_dir=tmp_path, batch_log=tmp_path / "batch.jsonl", extract="x")
    built = []
    monkeypatch.setattr(batch, "step", lambda command, tile, f=None: built.append(command) or (False, ""))
    monkeypatch.setattr(batch.scenery, "no_land", lambda s, lat, lon: "no land")
    batch.run(s, ["+44+036"])
    assert "no land" in capsys.readouterr().out
    monkeypatch.setattr(batch.scenery, "no_land", lambda s, lat, lon: None)
    batch.run(s, ["+44+036"])
    assert built == ["build"]


def queue(tmp_path, monkeypatch, *built):
    """A queue whose builds succeed; the tiles in built are already made, but not installed."""
    s = SimpleNamespace(data_dir=tmp_path, custom_scenery=tmp_path / "cs", package_name="P",
                        batch_log=tmp_path / "batch.jsonl", extract="x")
    s.batch_log.write_text("".join(json.dumps(dict(tile=t, ok=True, installed=False)) + "\n" for t in built))
    steps = []

    def step(command, tile, settings_file=None):
        steps.append((command, tile))
        path = tmp_path / "packages/P" / dsf.tile_path(int(tile[:3]), int(tile[3:]))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tile)
        (tmp_path / "packages/P/SOURCES.txt").write_text("x")
        return True, "{}"
    monkeypatch.setattr(batch, "step", step)
    monkeypatch.setattr(batch.scenery, "no_land", lambda s, lat, lon: None)
    return s, steps


def test_tile_whose_package_was_deleted_is_built_again(tmp_path, monkeypatch):
    s, steps = queue(tmp_path, monkeypatch, "+49+024")
    assert batch.run(s, ["+49+024"]) == []
    assert steps == [("build", "+49+024"), ("verify", "+49+024")]


def test_tile_in_use_does_not_stop_the_queue_and_is_not_built_again(tmp_path, monkeypatch, capsys):
    s, steps = queue(tmp_path, monkeypatch)
    install = batch.install

    def busy(s, lat, lon):
        if lon == 24:
            raise PermissionError("the file is in use")
        install(s, lat, lon)
    monkeypatch.setattr(batch, "install", busy)
    assert batch.run(s, ["+49+024", "+49+025"]) == ["+49+024"]
    assert "the file is in use" in capsys.readouterr().out
    assert (s.custom_scenery / "P" / dsf.tile_path(49, 25)).exists()
    monkeypatch.setattr(batch, "install", install)
    assert batch.run(s, ["+49+024", "+49+025"]) == []
    assert (s.custom_scenery / "P" / dsf.tile_path(49, 24)).exists()
    assert steps.count(("build", "+49+024")) == 1


def test_the_last_build_of_a_tile_counts(tmp_path):
    log = tmp_path / "batch.jsonl"
    log.write_text("".join(json.dumps(dict(tile="+49+024", ok=ok)) + "\n" for ok in (True, False)))
    assert batch.finished(log) == set()
