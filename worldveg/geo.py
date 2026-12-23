"""Pixel grid of the canopy map: Web Mercator, zoom 17 (1.19 m at the equator, ~0.77 m at 50 degrees)."""
import math
from dataclasses import dataclass

import numpy as np

R = 20037508.342789244
ZOOM = 17
WORLD_PX = 256 * 2 ** ZOOM
RES = 2 * R / WORLD_PX


def to_px(lon, lat):
    """Degrees -> global pixels (x to the right, y down)."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    x = (lon + 180) / 360 * WORLD_PX
    y = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * WORLD_PX
    return x, y


def to_lonlat(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    lon = x / WORLD_PX * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * y / WORLD_PX))))
    return lon, lat


def metres_per_px(lat):
    return RES * math.cos(math.radians(lat))


def quadkey(tx, ty, z):
    return "".join(str(((tx >> i) & 1) + 2 * ((ty >> i) & 1)) for i in range(z - 1, -1, -1))


@dataclass(frozen=True)
class Cell:
    """A working cell: the core + a margin around it, so that there are no seams."""
    cx: int
    cy: int
    size: int
    margin: int

    @property
    def x0(self):
        return self.cx * self.size - self.margin

    @property
    def y0(self):
        return self.cy * self.size - self.margin

    @property
    def full(self):
        return self.size + 2 * self.margin

    @property
    def bounds(self):
        return self.x0, self.y0, self.x0 + self.full, self.y0 + self.full

    @property
    def core(self):
        return slice(self.margin, self.margin + self.size)

    @property
    def mpp(self):
        return metres_per_px(float(to_lonlat(self.x0, self.y0 + self.full / 2)[1]))


def cells_for(bbox, size, margin):
    west, south, east, north = bbox
    x0, y0 = to_px(west, north)
    x1, y1 = to_px(east, south)
    return [Cell(cx, cy, size, margin)
            for cy in range(int(y0) // size, int(y1) // size + 1)
            for cx in range(int(x0) // size, int(x1) // size + 1)]
