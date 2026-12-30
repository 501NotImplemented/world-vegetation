"""Climate and leaf type of a place, which decide the plant models.

Climate: Koppen-Geiger 1991-2020, about 1 km (Beck et al. 2023). Leaf type: Copernicus Global Land Cover 2019, about
100 m. Only the parts needed are downloaded, and kept in <data>/biome."""
import http.client
import os
import struct
import time
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass
from io import BufferedReader, RawIOBase
from pathlib import Path

import numpy as np
import rasterio
import shapely
from affine import Affine
from rasterio.windows import Window
from scipy.ndimage import distance_transform_edt

from . import chm, plants
from .geo import metres_per_px, to_lonlat

CLIMATE_ZIP = "https://ndownloader.figshare.com/files/61012822"
CLIMATE_FILE = "1991_2020/koppen_geiger_0p00833333.tif"
LEAF = ("/vsicurl/https://zenodo.org/api/records/3939050/files/"
        "PROBAV_LC100_global_v3.0.1_2019-nrt_Forest-Type-layer_EPSG-4326.tif/content")
GDAL = {k: v for k, v in chm.GDAL.items() if k != "CPL_VSIL_CURL_ALLOWED_EXTENSIONS"}      # the address does not end in .tif

# Koppen-Geiger classes in the order of their codes, from 1
_CLIMATES = [("Af Am", "very_hot"), ("Aw", "very_hot_dry"), ("BWh", "hot_dry"), ("BWk", "warm_dry"), ("BSh", "hot_dry"),
             ("BSk Csa", "warm_dry"), ("Csb", "temperate"), ("Csc", "cold"), ("Cwa", "hot"), ("Cwb", "warm"), ("Cwc", "cold"),
             ("Cfa", "warm"), ("Cfb", "temperate"), ("Cfc", "cold"), ("Dsa", "warm_dry"), ("Dsb", "temperate"),
             ("Dsc Dsd", "cold"), ("Dwa Dwb", "temperate"), ("Dwc", "cold"), ("Dwd", "cold_low"),
             ("Dfa Dfb", "temperate"), ("Dfc", "cold"), ("Dfd ET EF", "cold_low")]
ZONE = np.full(256, plants.ZONES.index("temperate"))
ZONE[1:31] = [plants.ZONES.index(z) for names, z in _CLIMATES for _ in names.split()]
# evergreen needle, evergreen broad, deciduous needle (larch), deciduous broad, mixed
LEAVES = np.zeros(256, int)
LEAVES[1:6] = plants.CONIFER, plants.BROAD, plants.CONIFER, plants.BROAD, plants.MIXED

CLIMATE_GAP, LEAF_GAP = 10, 2   # km; within this distance an unknown place takes the nearest known value
MAJORITY = 0.6                  # a forest with a smaller share of one leaf type is mixed
SAMPLE = 100                    # m between the points looked up in a forest


@dataclass
class Grid:
    """A piece of a map in degrees; 0 = unknown."""
    values: np.ndarray
    transform: Affine

    def at(self, lon, lat):
        t = self.transform
        x = np.floor((np.asarray(lon, float) - t.c) / t.a).astype(np.int64)
        y = np.floor((np.asarray(lat, float) - t.f) / t.e).astype(np.int64)
        ok = (x >= 0) & (y >= 0) & (x < self.values.shape[1]) & (y < self.values.shape[0])
        out = np.zeros(ok.shape, np.uint8)
        out[ok] = self.values[y[ok], x[ok]]
        return out


def fill(grid, km):
    """Gives unknown places the nearest known value, up to this distance."""
    v, t = grid.values, grid.transform
    if not v.any() or v.all():
        return grid
    lat = t.f + t.e * v.shape[0] / 2
    step = 111.32 * -t.e, 111.32 * t.a * np.cos(np.radians(lat))
    far, near = distance_transform_edt(v == 0, sampling=step, return_indices=True)
    return Grid(np.where(far <= km, v[tuple(near)], 0).astype(np.uint8), t)


@dataclass
class Biomes:
    climate: Grid
    leaf: Grid

    def at(self, lon, lat):
        """Stands (see plants.stand); the temperate one without a leaf type where nothing is known."""
        return ZONE[self.climate.at(lon, lat)] * 4 + LEAVES[self.leaf.at(lon, lat)]

    def of_pixels(self, x, y, chunk=1_000_000):
        out = np.empty(len(x), np.uint8)
        for i in range(0, len(x), chunk):
            out[i:i + chunk] = self.at(*to_lonlat(x[i:i + chunk], y[i:i + chunk]))
        return out

    def of_polygon(self, p):
        """The prevailing stand of a forest in global pixels."""
        x0, y0, x1, y1 = p.bounds
        step = SAMPLE / metres_per_px(float(to_lonlat(x0, y0)[1]))
        x, y = (a.ravel() for a in np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step)))
        inside = shapely.contains_xy(p, x, y)
        x, y = x[inside], y[inside]
        if not len(x):
            q = p.representative_point()
            x, y = np.array([q.x]), np.array([q.y])
        s = self.of_pixels(x, y).astype(int)
        zone = int(np.bincount(s // 4).argmax())
        n = np.bincount(s % 4, minlength=4)
        n[plants.UNKNOWN] = 0
        leaf = int(n.argmax()) if n.any() else plants.UNKNOWN
        return zone * 4 + (plants.MIXED if n[leaf] < MAJORITY * n.sum() else leaf)


def _part(url, start, end):
    """-> (bytes start..end of the file, size of the file)"""
    req = urllib.request.Request(url, headers={"User-Agent": "worldveg", "Range": f"bytes={start}-{end - 1}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status != 206:
            raise OSError("the server does not send parts of files")
        data = r.read()
        if len(data) != end - start:
            raise OSError("the connection was cut")
        return data, int(r.headers["Content-Range"].split("/")[1])


def _retry(url, start, end, tries=5):
    for i in range(tries):
        try:
            return _part(url, start, end)
        except (OSError, http.client.HTTPException) as ex:             # the second: cut in the middle
            if i + 1 == tries:
                raise RuntimeError(f"The climate map is unavailable: {ex}") from ex
            time.sleep(5 * (i + 1))


class _Remote(RawIOBase):
    """A file on a server, read in parts."""

    def __init__(self, url):
        self.url, self.pos = url, 0
        self.size = _retry(url, 0, 1)[1]

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def readinto(self, buf):
        end = min(self.pos + len(buf), self.size)
        if end <= self.pos:
            return 0
        buf[:end - self.pos] = _retry(self.url, self.pos, end)[0]
        n, self.pos = end - self.pos, end
        return n


def from_zip(url, name):
    """One file of a large archive, without downloading the rest."""
    with zipfile.ZipFile(BufferedReader(_Remote(url), 1 << 16)) as z:
        info = z.getinfo(name)
    head = _retry(url, info.header_offset, info.header_offset + 30)[0]
    start = info.header_offset + 30 + sum(struct.unpack("<HH", head[26:30]))
    data = zlib.decompress(_retry(url, start, start + info.compress_size)[0], -15)
    if zlib.crc32(data) != info.CRC:
        raise RuntimeError("The climate map arrived damaged")
    return data


def _save(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.stem}.{os.getpid()}.tmp{path.suffix}")
    write(tmp)
    os.replace(tmp, path)


def _window(src, lat, lon, margin):
    """The map around a tile, cut at the edges of the map."""
    t = src.transform
    x0, x1 = (int(round((v - t.c) / t.a)) for v in (lon - margin, lon + 1 + margin))
    y0, y1 = (int(round((v - t.f) / t.e)) for v in (lat + 1 + margin, lat - margin))
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, src.width), min(y1, src.height)
    if x0 >= x1 or y0 >= y1:
        return Grid(np.zeros((1, 1), np.uint8), t)
    w = Window(x0, y0, x1 - x0, y1 - y0)
    return Grid(src.read(1, window=w), src.window_transform(w))


def _climate(lat, lon, data_dir):
    path = data_dir / "biome" / "koppen_geiger_1991_2020.tif"
    if not path.exists():
        _save(path, lambda p: p.write_bytes(from_zip(CLIMATE_ZIP, CLIMATE_FILE)))
    with rasterio.open(path) as src:
        return _window(src, lat, lon, 0.1)


def _leaf(lat, lon, data_dir):
    path = data_dir / "biome" / f"leaf_{lat:+03d}{lon:+04d}.npz"
    if not path.exists():
        with rasterio.Env(**GDAL), rasterio.open(LEAF) as src:
            g = _window(src, lat, lon, 0.02)
        _save(path, lambda p: np.savez_compressed(p, values=g.values, transform=g.transform[:6]))
    with np.load(path) as d:
        return Grid(d["values"], Affine(*d["transform"]))


def load(lat, lon, data_dir):
    """Both maps around a tile. Without a connection this fails, so that the tile is built again later."""
    climate, leaf = _climate(lat, lon, Path(data_dir)), _leaf(lat, lon, Path(data_dir))
    known = Grid(np.where(LEAVES[leaf.values] > 0, leaf.values, 0).astype(np.uint8), leaf.transform)
    return Biomes(fill(climate, CLIMATE_GAP), fill(known, LEAF_GAP))
