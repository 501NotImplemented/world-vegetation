"""Стандартні дерева Laminar: вибір моделі за висотою. Межі висот узято з файлів .for X-Plane 12."""
import numpy as np

LIB = "lib/vegetation/trees/deciduous/"
FOREST = "lib/vegetation/forests/mixed/temperate.for"
SHRUB = LIB + "shrubs_small.for"
YOUNG = LIB + "shrubs_medium.for"

# модель: (мін. висота, макс. висота, вага породи)
TREES = {
    "maple_small": (4.5, 8, 3), "black_locust_small": (4.5, 7, 3),
    "oak_medium": (8, 12, 3), "maple_medium": (8, 12, 3), "birch_medium": (7, 11, 1.5),
    "elm_medium": (9, 12, 2), "aspen_medium": (8, 11, 1), "black_locust_medium": (8.5, 14, 3),
    "oak_big": (12, 18, 3), "maple_big": (11, 18, 3), "birch_big": (9.5, 15, 1.5),
    "elm_big": (12, 18, 2), "aspen_big": (14.5, 21, 1.5), "black_locust_big": (15, 21, 2),
    "oak_tall": (17, 26, 3), "birch_tall": (15, 22, 1.5), "elm_tall": (17.5, 25, 2), "aspen_tall": (19, 32, 1.5),
}
NAMES = [LIB + n + ".for" for n in TREES]
_LIMITS = np.array(list(TREES.values()), float)


def choose(heights, rnd):
    """Індекс у NAMES для кожного дерева; -1 означає молоде дерево (YOUNG). rnd: 0..1."""
    h = np.asarray(heights, float)[:, None]
    fits = (h >= _LIMITS[:, 0]) & (h <= _LIMITS[:, 1])
    cum = np.cumsum(fits * _LIMITS[:, 2], axis=1)
    total = cum[:, -1]
    pick = (cum <= (np.asarray(rnd) * total)[:, None]).sum(axis=1)
    return np.where(total > 0, np.minimum(pick, len(NAMES) - 1), -1)
