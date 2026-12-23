import numpy as np
import pytest

from worldveg import geo


def test_roundtrip():
    x, y = geo.to_px([24.03, 33.0], [49.84, 46.6])
    lon, lat = geo.to_lonlat(x, y)
    np.testing.assert_allclose(lon, [24.03, 33.0], atol=1e-9)
    np.testing.assert_allclose(lat, [49.84, 46.6], atol=1e-9)


def test_quadkey_matches_published_tile():
    x, y = geo.to_px(22.39, 49.968)
    n = 256 * 2 ** (geo.ZOOM - 10)
    assert geo.quadkey(int(x // n), int(y // n), 10) == "1202133133"


def test_pixel_size_in_ukraine():
    assert geo.metres_per_px(49.8) == pytest.approx(0.771, abs=0.002)


def test_cells_cover_bbox_without_gaps():
    bbox = (24.0, 49.74, 24.14, 49.83)
    cells = geo.cells_for(bbox, 2048, 96)
    x0, y0 = geo.to_px(bbox[0], bbox[3])
    x1, y1 = geo.to_px(bbox[2], bbox[1])
    assert min(c.cx for c in cells) * 2048 <= x0 and (max(c.cx for c in cells) + 1) * 2048 > x1
    assert min(c.cy for c in cells) * 2048 <= y0 and (max(c.cy for c in cells) + 1) * 2048 > y1
    assert len({(c.cx, c.cy) for c in cells}) == len(cells)
