import pytest
from shapely.geometry import box

from worldveg import region


def test_tiles_touching_region():
    assert region.tiles(box(23.5, 48.9, 24.2, 49.5)) == [(48, 23), (48, 24), (49, 23), (49, 24)]
    assert region.tiles(box(24.0, 49.0, 25.0, 50.0)) == [(49, 24)]


def test_cells_only_inside_region():
    tile = (24, 49, 25, 50)
    some = region.cells(tile, box(24.0, 49.8, 24.1, 49.85), 2048, 96)
    every = region.cells(tile, box(*tile), 2048, 96)
    assert 0 < len(some) < 40 < len(every)
    assert set(some) <= set(every)


def border(*points):
    line = [dict(lon=x, lat=y) for x, y in points]
    return [dict(type="relation", members=[dict(type="way", role="outer", geometry=line)])]


OHIO = border((-84, 39), (-81, 39), (-81, 41), (-84, 41), (-84, 39))


def test_region_border_does_not_read_the_extract(tmp_path, monkeypatch):
    """Reading all of the US for the border of Ohio looked like a hang."""
    queries = []
    monkeypatch.setattr(region.osm, "fetch", lambda query, **kw: queries.append(query) or OHIO)
    monkeypatch.setattr(region, "extract_borders", lambda *a: pytest.fail("the whole extract is read"))
    assert region.load("US-OH", tmp_path, "us").bounds == (-84, 39, -81, 41)
    assert region.load("US-OH", tmp_path, "us").bounds == (-84, 39, -81, 41)
    assert len(queries) == 1 and '"ISO3166-2"="US-OH"' in queries[0]


def test_region_border_from_the_extract_without_overpass(tmp_path, monkeypatch, capsys):
    def fetch(query, **kw):
        raise RuntimeError("OSM is unavailable")
    monkeypatch.setattr(region.osm, "fetch", fetch)
    monkeypatch.setattr(region, "extract_borders",
                        lambda data_dir, extract: region.osm.write_part(region._path("US-OH", data_dir), OHIO))
    assert region.load("US-OH", tmp_path, "us").bounds == (-84, 39, -81, 41)
    assert "Preparing: " in capsys.readouterr().out
    with pytest.raises(RuntimeError):
        region.load("US", tmp_path)


def test_unknown_region_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(region.osm, "fetch", lambda query, **kw: [])
    monkeypatch.setattr(region, "extract_borders", lambda *a: pytest.fail("the whole extract is read"))
    with pytest.raises(ValueError, match="US-XX"):
        region.load("US-XX", tmp_path, "us")
    assert not region._path("US-XX", tmp_path).exists()


def test_tiles_leave_out_a_hole():
    ring = box(0, 0, 5, 5).difference(box(1, 1, 4, 4))
    assert len(region.tiles(ring)) == 16
