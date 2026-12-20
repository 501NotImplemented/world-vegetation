"""Незалежна перевірка готового DSF: читає файл назад і звіряє з векторними даними, без растрових масок."""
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
    """Точки далі ніж ~1 м від області (запас на округлення координат у DSF)."""
    grown = area.buffer(1.5e-5)
    shapely.prepare(grown)
    return int((~shapely.contains_xy(grown, points[:, 0], points[:, 1])).sum())


def inside(points, polys):
    if not polys or not len(points):
        return 0
    # запит іде від полігонів: GEOS готує саме їх, інакше водосховища на десятки тисяч вершин перевіряються хвилинами
    hit = STRtree(shapely.points(points)).query(polys, predicate="contains")
    return len(np.unique(hit[1]))


def verify(s, lat, lon, bbox, out_dir, area=None):
    d = dsf.read(out_dir / dsf.tile_path(lat, lon), s.dsftool, s.data_dir)
    pts = np.array([q for p in d.polygons if p.fill == dsf.POINT for r in p.rings for q in r], float).reshape(-1, 3)
    forests = _polys([[q[:2] for q in r] for r in p.rings] for p in d.polygons if p.fill == dsf.AREA)
    areas, _, sh_points = scenery.simheaven(s, lat, lon)
    polys, roads = osm.load(bbox, s.data_dir)
    vfr, _ = scenery.vfr_buildings(s, lat, lon)
    sh = _polys(areas)
    fi, si = STRtree(sh).query(forests, predicate="intersects") if sh and forests else ([], [])
    common = sum(forests[a].intersection(sh[b]).area for a, b in zip(fi, si))      # накладені полігони рахуємо двічі: оцінка згори
    overlap = common / max(sum(f.area for f in forests), 1e-12)
    mpp = metres_per_px((bbox[1] + bbox[3]) / 2)
    xy = np.column_stack(to_px(pts[:, 0], pts[:, 1])) * mpp
    gap = lambda other: cKDTree(np.column_stack(to_px(*np.array(other, float)[:, :2].T)) * mpp).query(xy)[0].min()
    centre = STRtree([LineString(l) for l, w in roads if w >= 2.5])
    on_road = len(np.unique(centre.query(shapely.points(pts[:, :2]), predicate="dwithin", distance=1.0 / 111320)[0]))
    slack = 1e-6
    checks = {
        "зон виключення": len(d.exclusions),
        "дерев усередині полігонів simHeaven": inside(pts[:, :2], sh),
        "частка лісів поверх simHeaven, %": round(100 * overlap, 2),
        "дерев на будівлях OSM": inside(pts[:, :2], _polys(r for k, r in polys if k == "building")),
        "дерев на будівлях VFR": inside(pts[:, :2], _polys([r] for r in vfr)),
        "дерев у воді": inside(pts[:, :2], _polys(r for k, r in polys if k == "water")),
        "дерев на аеродромах": inside(pts[:, :2], _polys([r] for r in aptdat.airport_rings(s.xplane, bbox, s.data_dir))),
        "дерев на осі доріг": on_road,
        "точок поза ділянкою": int(((pts[:, 0] < bbox[0] - slack) | (pts[:, 0] > bbox[2] + slack)
                                    | (pts[:, 1] < bbox[1] - slack) | (pts[:, 1] > bbox[3] + slack)).sum()),
        "дерев поза областю": 0 if area is None else outside(pts[:, :2], area),
        "невідомих моделей": len({p.name for p in d.polygons} - {*plants.NAMES, plants.YOUNG, plants.SHRUB, plants.FOREST}),
    }
    dist = cKDTree(xy).query(xy, k=2)[0][:, 1]
    print(f"точок {len(pts)}, полігонів лісу {len(forests)}")
    print(f"найменша відстань між точками {dist.min():.1f} м, до дерев simHeaven "
          f"{gap(sh_points) if sh_points else float('nan'):.1f} м")
    print("висоти, перцентилі 5/50/95:", np.percentile(pts[:, 2], [5, 50, 95]))
    print("моделі:", dict(Counter({n: sum(len(r) for p in d.polygons if p.name == n for r in p.rings)
                                  for n in {p.name.split('/')[-1] and p.name for p in d.polygons}}).most_common()))
    bad = 0
    for k, v in checks.items():
        ok = v <= (0.1 if "%" in k else 0)
        bad += not ok
        print(("OK   " if ok else "ПОМИЛКА ") + f"{k}: {v}")
    return 1 if bad else 0
