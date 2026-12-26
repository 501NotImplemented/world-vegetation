"""Independent check of a finished DSF: reads the file back and compares it with vector data, without raster masks."""
from collections import Counter

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon
from shapely.strtree import STRtree

from . import aptdat, dsf, osm, plants, scenery
from .geo import metres_per_px, to_px


def _polys(items):
    out = []
    for rings in items:
        if len(rings[0]) < 3:
            continue
        p = Polygon(rings[0], [r for r in rings[1:] if len(r) > 2])
        out.append(p if p.is_valid else p.buffer(0))
    return [p for p in out if not p.is_empty]


def outside(points, area):
    """Points more than ~1 m away from the area (allows for coordinate rounding in the DSF)."""
    grown = area.buffer(1.5e-5)
    shapely.prepare(grown)
    return int((~shapely.contains_xy(grown, points[:, 0], points[:, 1])).sum())


def inside(points, polys):
    if not polys or not len(points):
        return 0
    # query from the polygons: GEOS prepares those, otherwise reservoirs with tens of thousands of vertices take minutes
    hit = STRtree(shapely.points(points)).query(polys, predicate="contains")
    return len(np.unique(hit[1]))


def verify(s, lat, lon, bbox, out_dir, area=None):
    d = dsf.read(out_dir / dsf.tile_path(lat, lon), s.dsftool, s.data_dir)
    pts = np.array([q for p in d.polygons if p.fill == dsf.POINT for r in p.rings for q in r], float).reshape(-1, 3)
    forests = _polys([[q[:2] for q in r] for r in p.rings] for p in d.polygons if p.fill == dsf.AREA)
    areas, _, sh_points = scenery.simheaven(s, lat, lon)
    polys, roads = osm.load(bbox, s.data_dir, s.extract)
    vfr, _ = scenery.vfr_buildings(s, lat, lon)
    sh = _polys(areas)
    fi, si = STRtree(sh).query(forests, predicate="intersects") if sh and forests else ([], [])
    common = sum(forests[a].intersection(sh[b]).area for a, b in zip(fi, si))      # overlapping polygons count twice: an upper estimate
    overlap = common / max(sum(f.area for f in forests), 1e-12)
    mpp = metres_per_px((bbox[1] + bbox[3]) / 2)
    xy = np.column_stack(to_px(pts[:, 0], pts[:, 1])) * mpp
    gap = lambda other: cKDTree(np.column_stack(to_px(*np.array(other, float)[:, :2].T)) * mpp).query(xy)[0].min()
    centre = STRtree([LineString(l) for l, w in roads if w >= 2.5])
    on_road = len(np.unique(centre.query(shapely.points(pts[:, :2]), predicate="dwithin", distance=1.0 / 111320)[0]))
    slack = 1e-6
    checks = {
        "exclusion zones": len(d.exclusions),
        "trees inside simHeaven polygons": inside(pts[:, :2], sh),
        "share of forests over simHeaven, %": round(100 * overlap, 2),
        "trees on OSM buildings": inside(pts[:, :2], _polys(r for k, r in polys if k == "building")),
        "trees on VFR buildings": inside(pts[:, :2], _polys([r] for r in vfr)),
        "trees in water": inside(pts[:, :2], _polys(r for k, r in polys if k == "water")),
        "trees on airports": inside(pts[:, :2], _polys([r] for r in aptdat.airport_rings(s.xplane, bbox, s.data_dir))),
        "trees on road centre lines": on_road,
        "points outside the bbox": int(((pts[:, 0] < bbox[0] - slack) | (pts[:, 0] > bbox[2] + slack)
                                    | (pts[:, 1] < bbox[1] - slack) | (pts[:, 1] > bbox[3] + slack)).sum()),
        "trees outside the area": 0 if area is None else outside(pts[:, :2], area),
        "unknown models": len({p.name for p in d.polygons} - {*plants.NAMES, plants.YOUNG, plants.SHRUB, plants.FOREST}),
    }
    print(f"points: {len(pts)}, forest polygons: {len(forests)}")
    if len(pts):
        dist = cKDTree(xy).query(xy, k=2)[0][:, 1]
        print(f"smallest distance between points {dist.min():.1f} m, to simHeaven trees "
              f"{gap(sh_points) if sh_points else float('nan'):.1f} m")
        print("heights, percentiles 5/50/95:", np.percentile(pts[:, 2], [5, 50, 95]))
    print("models:", dict(Counter({n: sum(len(r) for p in d.polygons if p.name == n for r in p.rings)
                                  for n in {p.name.split('/')[-1] and p.name for p in d.polygons}}).most_common()))
    bad = 0
    for k, v in checks.items():
        ok = v <= (0.1 if "%" in k else 0)
        bad += not ok
        print(("OK   " if ok else "ERROR ") + f"{k}: {v}")
    return 1 if bad else 0
