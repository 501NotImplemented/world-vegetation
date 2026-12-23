import numpy as np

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
