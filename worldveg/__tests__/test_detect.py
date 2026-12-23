import numpy as np
import pytest
from scipy.spatial import cKDTree
from shapely.geometry import Point

from worldveg import detect
from worldveg.config import Settings

MPP = 0.77
S = Settings()


def run(h, existing=None, forbidden=None, near=None):
    z = np.zeros(h.shape, bool)
    return detect.detect(h, z if existing is None else existing, z if forbidden is None else forbidden,
                         z if near is None else near, MPP, S, seed=1)


def field():
    return np.zeros((400, 400), np.uint8)


def test_lone_tree_is_one_tree():
    h = field()
    yy, xx = np.mgrid[:400, :400]
    h[(yy - 200) ** 2 + (xx - 150) ** 2 < 16] = 9
    f = run(h)
    assert len(f.trees) == 1 and not f.forests
    assert f.trees[0, :2] == pytest.approx([150, 200], abs=4)
    assert 7 <= f.trees[0, 2] <= 11


def test_narrow_belt_becomes_continuous_row_of_trees():
    h = field()
    h[195:208, 20:380] = 12                       # a strip 10 m wide
    f = run(h)
    assert not f.forests
    xs = np.sort(f.trees[:, 0]) * MPP
    assert np.diff(xs).max() < 8


def test_wide_wood_becomes_polygon_and_low_thicket_does_not():
    h = field()
    h[50:150, 50:150] = 15
    h[250:350, 250:350] = 5
    f = run(h)
    assert len(f.forests) == 1
    assert f.forests[0].area * MPP ** 2 == pytest.approx((100 * MPP) ** 2, rel=0.1)
    wood = f.forests[0].buffer(-1)
    assert not any(wood.contains(Point(x, y)) for x, y in f.trees[:, :2])
    assert (f.trees[:, 1] > 240).mean() > 0.9         # the rest: forest corners the polygon does not reach


def test_nothing_on_existing_or_forbidden_ground():
    h = np.full((400, 400), 10, np.uint8)
    existing, forbidden, near = (np.zeros(h.shape, bool) for _ in range(3))
    existing[:, :100] = True
    forbidden[:100] = True
    near[300:, 300:] = True
    h[200:, 150:] = 2
    f = run(h, existing, forbidden, near)
    for pts in (f.trees, f.shrubs):
        x, y = pts[:, 0].astype(int), pts[:, 1].astype(int)
        assert not (existing[y, x] | forbidden[y, x] | near[y, x]).any()
    for p in f.forests:
        assert p.bounds[0] >= 99 and p.bounds[1] >= 99


def test_crown_edge_is_not_a_shrub_but_thicket_is():
    h = field()
    h[100:112, 100:112] = 2
    h[102:110, 102:110] = 9
    assert len(run(h).shrubs) == 0
    h[250:290, 250:290] = 2
    f = run(h)
    assert len(f.shrubs) > 10 and f.shrubs[:, :2].min() >= 250 and f.shrubs[:, 2].max() <= 3


def test_trees_keep_distance():
    rng = np.random.default_rng(0)
    h = (rng.random((400, 400)) * 12).astype(np.uint8)
    t = run(h).trees[:, :2] * MPP
    assert cKDTree(t).query(t, k=2)[0][:, 1].min() >= 1.5


def test_same_input_same_result():
    h = field()
    h[195:208, 20:380] = 12
    np.testing.assert_array_equal(run(h).trees, run(h).trees)


def test_thin_removes_seam_duplicates():
    p = np.array([[0, 0, 5], [1, 0, 5], [10, 0, 5.0]])
    assert len(detect.thin(p, 2)) == 2
