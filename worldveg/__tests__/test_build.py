import numpy as np
import shapely
from shapely.geometry import box

from worldveg import build, config, plants
from worldveg.geo import Cell


def test_world_loads_without_simheaven_and_says_so(tmp_path, monkeypatch, capsys):
    (tmp_path / "Custom Scenery").mkdir()
    s = config.Settings(xplane=str(tmp_path), data=str(tmp_path / "data"), country="RO")
    monkeypatch.setattr(config.Settings, "extract", "romania")
    monkeypatch.setattr(build.osm, "load", lambda *a: ([], []))
    monkeypatch.setattr(build.aptdat, "airport_rings", lambda *a: [])
    world = build.load_world(s, 46, 23, (23, 46, 24, 47))
    assert not any(m.any() for m in world.masks(Cell(37000, 23000, 512, 32), s))
    assert "simHeaven X-WORLD is not installed" in capsys.readouterr().out


def test_keep_inside_cuts_at_region_border():
    cell = Cell(10, 10, 100, 5)
    pts = np.array([[1010.0, 1050, 5], [1090, 1050, 5]])
    region_px = box(0, 0, 1050, 5000)
    shapely.prepare(region_px)
    _, forests, trees, shrubs, _ = build.keep_inside((cell, [box(1040, 1040, 1060, 1060)], pts, pts[1:], {}), region_px)
    assert [f.area for f in forests] == [200] and trees[:, 0].tolist() == [1010] and len(shrubs) == 0


def test_polygons_keep_every_point_and_split_by_cell():
    rng = np.random.default_rng(0)
    base = np.array([77_000_000.0, 45_000_000.0, 0])
    trees = base + rng.random((5000, 3)) * (4000, 4000, 20) + (0, 0, 3)
    polys = build.to_polygons([], trees, trees[:10], 2048)
    assert sum(len(p.rings[0]) for p in polys) == 5010
    assert {p.name for p in polys} <= {*plants.NAMES, plants.YOUNG, plants.SHRUB}
    for p in polys:
        assert np.ptp(p.rings[0][:, 0]) < 2048 / 2 ** 25 * 360 + 1e-9
