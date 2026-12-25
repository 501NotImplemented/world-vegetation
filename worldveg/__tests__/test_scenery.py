from types import SimpleNamespace

import pytest

from worldveg import scenery


def test_footprint_follows_heading():
    k = 111320
    north = scenery.footprint(0, 0, 0, (-5, -20, 5, 0))       # 20 m forward, to the north
    assert max(y for _, y in north) * k == pytest.approx(20, abs=0.01)
    east = scenery.footprint(0, 0, 90, (-5, -20, 5, 0))
    assert max(x for x, _ in east) * k == pytest.approx(20, abs=0.01)
    assert max(y for _, y in east) * k == pytest.approx(5, abs=0.01)


def test_obj_bounds(tmp_path):
    f = tmp_path / "a.obj"
    f.write_text("I\n800\nOBJ\nVT 1 2 3 0 1 0 0 0\nVT\t-4 2 7 0 1 0 0 0\nVLINE 99 99 99\n")
    assert scenery.obj_bounds(f) == (-4, 3, 1, 7)


def test_tile_missing_in_simheaven_means_no_simheaven_plants(tmp_path):
    (tmp_path / "Custom Scenery" / scenery.SIMHEAVEN[-1]).mkdir(parents=True)
    s = SimpleNamespace(custom_scenery=tmp_path / "Custom Scenery")
    assert scenery.simheaven(s, 44, 36) == ([], [], [])


def test_finds_simheaven_packages_of_any_continent(tmp_path):
    s = SimpleNamespace(custom_scenery=tmp_path)
    assert scenery.simheaven_packs(s) == []
    for name in ("simHeaven_X-WORLD_Europe-8-forests", "simHeaven_X-WORLD_Europe-1-vfr"):
        (tmp_path / name).mkdir()
    assert [p.name for p in scenery.simheaven_packs(s)] == ["simHeaven_X-WORLD_Europe-8-forests"]


def test_sea_tile_has_no_land(tmp_path):
    s = SimpleNamespace(xplane=str(tmp_path))
    land = tmp_path / scenery.GLOBAL / scenery.dsf.tile_path(44, 35)
    land.parent.mkdir(parents=True)
    land.write_text("")
    assert scenery.no_land(s, 44, 35) is None
    assert "+44+036" in scenery.no_land(s, 44, 36)
