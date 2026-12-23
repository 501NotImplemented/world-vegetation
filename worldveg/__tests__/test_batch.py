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
    assert batch.finished(tmp_path / "batch.jsonl") == {"+44+036"}
