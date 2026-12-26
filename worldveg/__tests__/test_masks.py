import numpy as np
import pytest
import shapely

from worldveg.config import Settings
from worldveg.geo import Cell, to_lonlat, to_px
from worldveg.masks import Layer, World


def test_masks_put_features_where_they_belong():
    x, y = to_px(24.03, 49.8)
    cell = Cell(int(x) // 512, int(y) // 512, 512, 32)
    ll = lambda *pts: [tuple(map(float, to_lonlat(cell.x0 + a, cell.y0 + b))) for a, b in pts]
    sq = lambda a, b, n: ll((a, b), (a + n, b), (a + n, b + n), (a, b + n))
    empty = Layer.build([])
    tree = np.array([[cell.x0 + 400, cell.y0 + 400]], float)
    w = World(Layer.build([([sq(100, 100, 100), sq(140, 140, 30)], None)]), empty, Layer.build([([sq(300, 100, 40)], None)]),
              Layer.build([([ll((0, 450), (575, 450))], 3.5)]), empty, tree)
    existing, forbidden, near = w.masks(cell, Settings())
    assert existing[120, 120] and not existing[155, 155] and not existing[90, 90]
    assert forbidden[120, 320] and forbidden[450, 300] and not forbidden[460, 300]
    assert near[400, 405] and not near[400, 410]


@pytest.mark.parametrize("lat", [0.5, 25, 33.02, 50, -33])
def test_trees_keep_off_buildings_at_any_latitude(lat):
    """Below 33 degrees a pixel is over a metre: the margin was rounded down to one pixel, and trees stood on walls."""
    x, y = to_px(20.5, lat)
    cell = Cell(int(x) // 512, int(y) // 512, 512, 32)
    rng = np.random.default_rng(1)
    corners = np.array([(-9, -5), (9, -5), (9, 5), (-9, 5)])
    houses = []
    for at in np.stack(np.meshgrid(np.arange(60, 500, 40), np.arange(60, 500, 40)), -1).reshape(-1, 2):
        a = rng.uniform(0, np.pi)
        turned = corners @ [[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]] + at + rng.random(2) + (cell.x0, cell.y0)
        houses.append(np.column_stack(to_lonlat(*turned.T)))
    none = Layer.build([])
    world = World(none, none, Layer.build(([h], None) for h in houses), none, none, np.zeros((0, 2)))
    _, forbidden, _ = world.masks(cell, Settings())
    ys, xs = np.nonzero(~forbidden)
    walls = shapely.union_all([shapely.Polygon(h) for h in houses])
    shapely.prepare(walls)
    for _ in range(5):                                   # a tree stands anywhere within its pixel
        lon, lt = to_lonlat(cell.x0 + xs + rng.random(len(xs)), cell.y0 + ys + rng.random(len(xs)))
        assert not shapely.contains_xy(walls, lon, lt).any()
