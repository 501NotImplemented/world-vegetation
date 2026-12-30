"""Builds the package for one tile or part of it."""
import concurrent.futures as cf
import ctypes
import os
import time

import cv2
import numpy as np
import shapely
from shapely.affinity import translate
from shapely.geometry import box
from shapely.geometry.polygon import orient

from . import aptdat, biome, chm, dsf, osm, plants, region, scenery
from .detect import detect, thin
from .geo import cells_for, metres_per_px, to_lonlat, to_px
from .masks import Layer, World, solid

MAX_POINTS = 30000
SOURCES = """Trees and shrubs: Version 2 High Resolution Canopy Height Maps (CHMv2), Meta and World Resources Institute, 2026.
Source imagery for CHM (c) 2016 Vantor. CC BY 4.0, https://creativecommons.org/licenses/by/4.0/
The data was changed: forests, single trees and shrubs were extracted from the height map.
Buildings, roads and water for the masks: (c) OpenStreetMap contributors, ODbL, https://www.openstreetmap.org/copyright
Climate: Koppen-Geiger maps, Beck et al. (2023), https://doi.org/10.1038/s41597-023-02549-6,
CC BY 4.0 as stated at https://www.gloh2o.org/koppen/
Forest types: Copernicus Global Land Service, Land Cover 100m, 2019, https://doi.org/10.5281/zenodo.3939050, CC BY 4.0
Plant models: the default X-Plane 12 library (Laminar Research).
The package adds to simHeaven X-WORLD and does not replace it.
"""
_W = _S = None


def load_world(s, lat, lon, bbox):
    if scenery.simheaven_packs(s):
        print("Preparing: simHeaven vegetation", flush=True)
    else:
        print("simHeaven X-WORLD is not installed: building without it", flush=True)
    areas, lines, points = scenery.simheaven(s, lat, lon)
    print("Preparing: buildings from VFR packages", flush=True)
    vfr, missing = scenery.vfr_buildings(s, lat, lon)
    if missing:
        print(f"Warning: {len(missing)} VFR models not found: {', '.join(missing[:5])}")
    print("Preparing: OpenStreetMap buildings, roads and water", flush=True)
    polys, roads = osm.load(bbox, s.data_dir, s.extract)
    print("Preparing: airports", flush=True)
    airports = aptdat.airport_rings(s.xplane, bbox, s.data_dir)
    print(f"simHeaven: {len(areas)} polygons, {len(points)} trees; OSM: {len(polys)} polygons, {len(roads)} lines; "
          f"VFR: {len(vfr)} buildings; airports: {len(airports)} outlines", flush=True)
    print("Preparing: masks", flush=True)
    filled = lambda shapes: Layer.build((r, None) for rings in shapes for r in solid(rings))
    return World(filled(areas),
                 Layer.build(([l], s.existing_buffer) for l in lines),
                 filled([r for k, r in polys if k == "building"] + [[r] for r in vfr]),
                 Layer.build(([l], w) for l, w in roads),
                 filled([r for k, r in polys if k == "water"] + [[r] for r in airports]),
                 np.column_stack(to_px(*np.array(points, float).reshape(-1, 2).T)))


def low_priority():
    if os.name == "nt":
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)      # BELOW_NORMAL


def _init(world, settings):
    global _W, _S
    _W, _S = world, settings
    low_priority()
    cv2.setNumThreads(1)          # processes provide the parallelism


def process(cell):
    h = chm.read(cell, _S.data_dir)
    existing, forbidden, near = _W.masks(cell, _S)
    f = detect(h, existing, forbidden, near, cell.mpp, _S, seed=(cell.cx, cell.cy))
    m, n = cell.margin, cell.size
    core = box(m, m, m + n, m + n)
    forests = []
    for p in f.forests:
        q = p.intersection(core)
        forests += [translate(g, cell.x0, cell.y0) for g in getattr(q, "geoms", [q])
                    if g.geom_type == "Polygon" and g.area * cell.mpp ** 2 > 100]

    def glob(a):
        a = a[((a[:, :2] >= m) & (a[:, :2] < m + n)).all(1)]
        return a + (cell.x0, cell.y0, 0)
    c = cell.core
    canopy = h[c, c] >= _S.tree_min_h
    stats = dict(canopy=int(canopy.sum()), had=int((canopy & existing[c, c]).sum()),
                 blocked=int((canopy & forbidden[c, c] & ~existing[c, c]).sum()))
    return cell, forests, glob(f.trees), glob(f.shrubs), stats


def _rings(poly):
    poly = orient(poly, 1.0)
    out = []
    for r in (poly.exterior, *poly.interiors):
        lon, lat = to_lonlat(*np.array(r.coords)[:-1].T)
        out.append(list(zip(lon.tolist(), lat.tolist())))
    # the pixel y axis points down, so the winding is reversed after converting to degrees
    return [r[::-1] for r in out]


def _clusters(pts, names, kind, size):
    """Points of one model within a cell form one DSF polygon."""
    if not len(pts):
        return
    lon, lat = to_lonlat(pts[:, 0], pts[:, 1])
    rows = np.column_stack([lon, lat, np.maximum(1, np.round(pts[:, 2]))])
    key = np.column_stack([kind, pts[:, 0] // size, pts[:, 1] // size]).astype(np.int64)
    order = np.lexsort(key.T)                         # cell by cell, then by model
    key, rows = key[order], rows[order]
    starts = np.r_[0, np.nonzero((np.diff(key, axis=0) != 0).any(1))[0] + 1, len(rows)]
    for a, b in zip(starts[:-1], starts[1:]):
        for i in range(a, b, MAX_POINTS):
            yield dsf.Polygon(names[key[a, 0]], 512 + 255, [rows[i:min(i + MAX_POINTS, b)]])


def to_polygons(forests, trees, shrubs, size, seed=1, biomes=None):
    """biomes: climate and leaf types; without them everything is temperate."""
    out = []
    for p in forests:
        model = plants.forest(biomes.of_polygon(p) if biomes else plants.DEFAULT)
        parts = [p]
        while parts:                                  # a DSF polygon holds at most 255 rings
            q = parts.pop()
            if len(q.interiors) > 200:
                x0, y0, x1, y1 = q.bounds
                mid = (x0 + x1) / 2 if x1 - x0 > y1 - y0 else (y0 + y1) / 2
                a, b = ((box(x0, y0, mid, y1), box(mid, y0, x1, y1)) if x1 - x0 > y1 - y0
                        else (box(x0, y0, x1, mid), box(x0, mid, x1, y1)))
                for half in (q.intersection(a), q.intersection(b)):
                    parts += [g for g in getattr(half, "geoms", [half]) if g.geom_type == "Polygon"]
            else:
                out.append(dsf.Polygon(model, 255, _rings(q)))
    rng = np.random.default_rng(seed)
    stands = biomes.of_pixels(trees[:, 0], trees[:, 1]) if biomes else np.full(len(trees), plants.DEFAULT)
    kind = plants.choose(trees[:, 2], rng.random(len(trees)), stands)
    trees = np.column_stack([trees[:, :2], plants.fit(trees[:, 2], kind)])
    out += _clusters(trees, plants.MODELS, np.where(kind < 0, plants.young(stands), kind), size)
    out += _clusters(shrubs, [plants.SHRUB], np.zeros(len(shrubs)), size)
    return out


def keep_inside(result, px):
    """Clips a cell's result to the area's border (a polygon in pixels)."""
    cell, forests, trees, shrubs, stats = result
    n = cell.size
    core = box(cell.cx * n, cell.cy * n, (cell.cx + 1) * n, (cell.cy + 1) * n)
    if px.contains(core):
        return result
    local = px.intersection(core)
    shapely.prepare(local)
    forests = [g for p in forests for q in [p.intersection(local)]
               for g in getattr(q, "geoms", [q]) if g.geom_type == "Polygon"]
    inside = lambda a: a[shapely.contains_xy(local, a[:, 0], a[:, 1])]
    return cell, forests, inside(trees), inside(shrubs), stats


def build(s, lat, lon, bbox, out_dir, area=None):
    """area: the area's polygon in degrees, or None"""
    t0 = time.time()
    print("Preparing: climate and forest types", flush=True)
    biomes = biome.load(lat, lon, s.data_dir)
    world = load_world(s, lat, lon, bbox)
    if area is None:
        cells = cells_for(bbox, s.cell_px, s.margin_px)
    else:
        cells = region.cells(bbox, area, s.cell_px, s.margin_px)
        px = region.to_pixels(area)
        shapely.prepare(px)
    print(f"{len(cells)} cells, masks ready in {time.time() - t0:.0f} s", flush=True)
    res = []
    every = max(1, len(cells) // 100)
    # Windows allows at most 61 processes in a pool
    with cf.ProcessPoolExecutor(min(s.workers, 61), initializer=_init, initargs=(world, s)) as ex:
        for i, r in enumerate(ex.map(process, cells), 1):
            res.append(r if area is None else keep_inside(r, px))
            if i == 1 or i % every == 0 or i == len(cells):
                print(f"  {i}/{len(cells)}  {time.time() - t0:.0f} s", flush=True)
    print("Saving the tile", flush=True)
    x0, y0 = to_px(bbox[0], bbox[3])
    x1, y1 = to_px(bbox[2], bbox[1])
    frame = box(float(x0), float(y0), float(x1), float(y1))

    def clip(a):
        return a[(a[:, 0] >= x0) & (a[:, 0] < x1) & (a[:, 1] >= y0) & (a[:, 1] < y1)]
    mpp = metres_per_px((bbox[1] + bbox[3]) / 2)
    trees = thin(clip(np.vstack([r[2] for r in res])), 2 / mpp)
    shrubs = thin(clip(np.vstack([r[3] for r in res])), 2 / mpp)
    forests = []
    for r in res:
        for p in r[1]:
            q = p if frame.contains(p) else p.intersection(frame)
            forests += [g for g in getattr(q, "geoms", [q]) if g.geom_type == "Polygon" and g.area > 100]
    polys = to_polygons(forests, trees, shrubs, s.cell_px, biomes=biomes)
    path = out_dir / dsf.tile_path(lat, lon)
    dsf.write(path, lat, lon, polys, s.dsftool)
    (out_dir / "SOURCES.txt").write_text(SOURCES, encoding="utf-8")
    ha = lambda k: sum(r[4][k] for r in res) * mpp ** 2 / 1e4
    stats = dict(trees=len(trees), shrubs=len(shrubs), forests=len(forests),
                 forest_ha=round(sum(p.area for p in forests) * mpp ** 2 / 1e4, 1),
                 canopy_ha=round(ha("canopy")), already_ha=round(ha("had")), blocked_ha=round(ha("blocked")),
                 dsf_mb=round(path.stat().st_size / 1e6, 2), seconds=round(time.time() - t0))
    return path, stats
