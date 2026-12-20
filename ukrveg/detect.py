"""Перетворення карти крон на ліси, окремі дерева й кущі в межах однієї клітинки."""
from dataclasses import dataclass, field

import cv2
import numpy as np
from rasterio.features import shapes
from scipy.spatial import cKDTree
from shapely.geometry import shape


def disc(radius_px):
    r = max(1, int(round(radius_px)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def blur(a, sigma_px):
    return cv2.GaussianBlur(a.astype(np.float32), (0, 0), sigma_px)


def peaks(a, win):
    """Точки, що дорівнюють максимуму у квадраті win x win."""
    return a == cv2.dilate(a, np.ones((win, win), np.uint8))


def components_at_least(mask, min_px):
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    keep = st[:, cv2.CC_STAT_AREA] >= min_px
    keep[0] = False
    return keep[lab]


@dataclass
class Found:
    forests: list = field(default_factory=list)                        # shapely у пікселях клітинки
    trees: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))   # x, y, висота
    shrubs: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))


def smooth_heights(h, canopy, mpp, sigma_m):
    """Згладжена висота верхівок за сусідами: окремі значення карти ненадійні."""
    top = cv2.dilate(np.where(canopy, h, 0).astype(np.float32), disc(3 / mpp))
    w = canopy.astype(np.float32)
    s = sigma_m / mpp
    return blur(top * w, s) / np.maximum(blur(w, s), 1e-3)


def forest_mask(h, canopy, mpp, s):
    k = disc(s.forest_min_width / 2 / mpp)
    padded = cv2.copyMakeBorder(canopy.astype(np.uint8), *[k.shape[0]] * 4, cv2.BORDER_REPLICATE)
    p = k.shape[0]
    thick = cv2.morphologyEx(padded, cv2.MORPH_OPEN, k)[p:-p, p:-p]
    out = components_at_least(thick, s.forest_min_area / mpp ** 2)
    n, lab = cv2.connectedComponents(out.astype(np.uint8), connectivity=8)
    if n > 1:                                         # низькі зарості лишаємо окремим деревам
        cnt = np.bincount(lab.ravel(), minlength=n)
        mean = np.bincount(lab.ravel(), weights=h.ravel().astype(float), minlength=n) / np.maximum(cnt, 1)
        ok = mean >= s.forest_min_h
        ok[0] = False
        out = ok[lab]
    return out


def polygons(mask, mpp, min_area):
    out = []
    for g, v in shapes(mask.astype(np.uint8), mask=mask):
        p = shape(g).simplify(1.2 / mpp).buffer(0)
        out += [q for q in getattr(p, "geoms", [p]) if not q.is_empty and q.area * mpp ** 2 >= min_area]
    return out


def place_trees(h, hs, canopy, mpp, s, rng):
    """Спершу вершини крон, далі заповнення проміжків у суцільній кроні."""
    if not canopy.any():
        return np.zeros((0, 3))
    noise = rng.random(h.shape, np.float32) * 1e-3               # щоб не було рівних значень
    soft = blur(h, 1.2 / mpp) + noise
    spacing = np.clip(0.4 * hs, s.min_spacing, s.max_spacing)
    win = 2 * int(round(s.min_spacing / mpp / 2)) + 1
    ys, xs = np.nonzero(canopy & peaks(soft, win))
    order = np.argsort(-soft[ys, xs])
    taken = np.zeros(h.shape, np.uint8)
    chosen = []

    def accept(xs, ys):
        for x, y in zip(xs.tolist(), ys.tolist()):
            if not taken[y, x]:
                chosen.append((x, y))
                cv2.circle(taken, (x, y), int(round(spacing[y, x] / mpp)), 1, -1)

    accept(xs[order], ys[order])
    for _ in range(6):
        free = canopy & (taken == 0)
        if not free.any():
            break
        d = cv2.distanceTransform(free.astype(np.uint8), cv2.DIST_L2, 5) + noise
        ys, xs = np.nonzero(free & peaks(d, win))
        order = np.argsort(-d[ys, xs])
        accept(xs[order], ys[order])
    p = np.array(chosen)
    top = cv2.dilate(h, disc(2 / mpp))[p[:, 1], p[:, 0]].astype(float)
    height = (0.35 * top + 0.65 * hs[p[:, 1], p[:, 0]]) * rng.uniform(0.9, 1.1, len(p))
    return np.column_stack([p + rng.uniform(0, 1, p.shape), np.clip(height, s.tree_min_h, s.tree_max_h)])


def place_shrubs(h, canopy, free, mpp, s, rng):
    near_tree = cv2.dilate(canopy.astype(np.uint8), disc(s.shrub_tree_gap / mpp)) > 0
    low = (h >= s.shrub_min_h) & (h < s.tree_min_h) & ~near_tree
    low = components_at_least(low, s.shrub_min_area / mpp ** 2) & free
    ys, xs = np.nonzero(low)
    if not len(xs):
        return np.zeros((0, 3))
    step = s.shrub_spacing / mpp
    order = rng.permutation(len(xs))
    key = (ys[order] // step).astype(np.int64) * 100000 + (xs[order] // step).astype(np.int64)
    _, first = np.unique(key, return_index=True)
    i = order[first]
    return np.column_stack([xs[i], ys[i], np.clip(h[ys[i], xs[i]] * rng.uniform(0.85, 1.25, len(i)), 1.5, 3)])


def detect(h, existing, forbidden, near_points, mpp, s, seed) -> Found:
    """existing: наявна рослинність; forbidden: будівлі, дороги, вода, аеродроми; near_points: біля точкових дерев."""
    rng = np.random.default_rng(seed)
    canopy = h >= s.tree_min_h
    free = ~(existing | forbidden)
    hs = smooth_heights(h, canopy, mpp, s.height_smoothing)
    forest = forest_mask(h, canopy & ~existing, mpp, s) & free
    forest = components_at_least(forest, 400 / mpp ** 2)
    single = canopy & free & ~forest & ~near_points
    single = components_at_least(single, 3 / mpp ** 2)
    return Found(polygons(forest, mpp, 400),
                 place_trees(h, hs, single, mpp, s, rng),
                 place_shrubs(h, canopy, free & ~near_points & ~forest, mpp, s, rng))


def thin(points, min_dist):
    """Прибирає пари, ближчі за min_dist (можливі на межах клітинок)."""
    if len(points) < 2:
        return points
    pairs = cKDTree(points[:, :2]).query_pairs(min_dist, output_type="ndarray")
    drop = np.zeros(len(points), bool)
    for a, b in pairs[np.lexsort((pairs[:, 1], pairs[:, 0]))] if len(pairs) else []:
        if not drop[a]:
            drop[b] = True
    return points[~drop]
