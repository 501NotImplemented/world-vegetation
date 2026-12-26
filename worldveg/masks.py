"""Raster masks of a cell from vector data."""
from dataclasses import dataclass, field

import cv2
import numpy as np
import shapely

from .detect import disc
from .geo import Cell, to_px


def solid(rings):
    """An outline that crosses itself would be drawn with holes: adds what is missing. -> [rings]"""
    if len(rings[0]) < 3:
        return [rings]
    p = shapely.Polygon(rings[0], [r for r in rings[1:] if len(r) > 2])
    if p.is_valid:
        return [rings]
    parts = [g for q in (shapely.make_valid(p), p.buffer(0)) for g in getattr(q, "geoms", [q])]
    return [rings] + [[shapely.get_coordinates(r) for r in (g.exterior, *g.interiors)]
                      for g in parts if g.geom_type == "Polygon" and not g.is_empty]


@dataclass
class Layer:
    """Polygons or lines in global pixels, with bounds for quick selection."""
    items: list = field(default_factory=list)     # (np.array rings, width in m or None)
    boxes: np.ndarray = None

    @classmethod
    def build(cls, shapes_ll):
        kept = [([r for r in rings if len(r) > 1], width) for rings, width in shapes_ll]
        kept = [k for k in kept if k[0]]
        flat = np.array([q[:2] for rings, _ in kept for r in rings for q in r], float).reshape(-1, 2)
        px = np.column_stack(to_px(flat[:, 0], flat[:, 1]))          # all vertices at once, which is much faster
        items, sizes, i = [], [], 0
        for rings, width in kept:
            start, parts = i, []
            for r in rings:
                parts.append(px[i:i + len(r)])
                i += len(r)
            items.append((parts, width))
            sizes.append(start)
        if not items:
            return cls([], np.zeros((0, 4)))
        return cls(items, np.hstack([np.minimum.reduceat(px, sizes), np.maximum.reduceat(px, sizes)]))

    def draw(self, cell: Cell, polygon, pad_px=40):
        m = np.zeros((cell.full, cell.full), np.uint8)
        if not self.items:
            return m
        x0, y0, x1, y1 = cell.bounds
        b = self.boxes
        hit = (b[:, 0] < x1 + pad_px) & (b[:, 2] > x0 - pad_px) & (b[:, 1] < y1 + pad_px) & (b[:, 3] > y0 - pad_px)
        for i in np.nonzero(hit)[0]:
            rings, width = self.items[i]
            pts = [np.round((r - (x0, y0)) * 16).astype(np.int32) for r in rings]
            if polygon:
                cv2.fillPoly(m, pts, 1, shift=4)
            else:
                cv2.polylines(m, pts, False, 1, max(1, int(np.ceil(2 * width / cell.mpp))), shift=4)
        return m


@dataclass
class World:
    existing_areas: Layer
    existing_lines: Layer
    buildings: Layer
    roads: Layer
    solid: Layer              # water and airports
    points: np.ndarray        # single trees, global pixels

    def masks(self, cell: Cell, s):
        grow = lambda m, metres: cv2.dilate(m, disc(metres / cell.mpp)) > 0
        existing = (grow(self.existing_areas.draw(cell, True), s.existing_buffer)
                    | (self.existing_lines.draw(cell, False) > 0))
        # whole pixels, rounded up: a tree stands up to a pixel away from its own, so a margin of one is not enough
        margin = np.ceil(s.building_buffer / cell.mpp) * cell.mpp
        forbidden = (grow(self.buildings.draw(cell, True), margin)
                     | (self.roads.draw(cell, False) > 0) | grow(self.solid.draw(cell, True), s.water_buffer))
        near = np.zeros((cell.full, cell.full), np.uint8)
        x0, y0, x1, y1 = cell.bounds
        p = self.points
        r = int(np.ceil(s.existing_tree_gap / cell.mpp)) + 1
        for x, y in p[(p[:, 0] > x0 - r) & (p[:, 0] < x1 + r) & (p[:, 1] > y0 - r) & (p[:, 1] < y1 + r)]:
            cv2.circle(near, (int(x - x0), int(y - y0)), r, 1, -1)
        return existing, forbidden, near > 0
