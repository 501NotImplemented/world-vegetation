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
