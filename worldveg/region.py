"""Borders of the country and its regions from OpenStreetMap; the tiles a region covers."""
import math
from pathlib import Path

import numpy as np
import pyogrio
import shapely
from shapely import box

from . import osm
from .geo import cells_for, to_px

QUERY = '[out:json][timeout:170];relation["ISO3166-1"="{code}"][boundary=administrative];out geom;'
REGION_QUERY = ('[out:json][timeout:170];relation["ISO3166-2"="{code}"][boundary=administrative][admin_level=4];'
                'out geom;')


def _path(code, data_dir):
    return Path(data_dir) / "regions" / f"{code}.json.gz"


def extract_borders(data_dir, extract):
    """Borders of all regions from the OSM extract; cached in the same form as an Overpass reply. -> codes"""
    pyogrio.set_gdal_config_options({"OSM_CONFIG_FILE": str(Path(__file__).with_name("osmconf_regions.ini")),
                                     "CPL_TMPDIR": str(data_dir), "OSM_MAX_TMPFILE_SIZE": "4000"})
    meta, _, geoms, fields = pyogrio.raw.read(osm.source(data_dir, extract), layer="multipolygons",
                                              where="admin_level = '4' AND \"ISO3166-2\" IS NOT NULL")
    codes = dict(zip(meta["fields"], fields))["ISO3166-2"]
    for code, geom in zip(codes, shapely.from_wkb(geoms)):
        line = lambda r: [{"lon": x, "lat": y} for x, y in r.coords]
        members = [dict(type="way", role=role, geometry=line(r)) for p in geom.geoms
                   for role, rings in (("outer", [p.exterior]), ("inner", p.interiors)) for r in rings]
        osm.write_part(_path(code, data_dir), [dict(type="relation", members=members)])
    return sorted(codes)


def _fetch(code, data_dir, extract):
    """The border from Overpass. For a region, the extract is the fallback: GDAL has to read all of it, and for
    a country like the US that is very slow."""
    path = _path(code, data_dir)
    is_region = "-" in code
    try:
        els = osm.fetch((REGION_QUERY if is_region else QUERY).format(code=code), rounds=1 if is_region else 6)
    except RuntimeError as ex:
        if not is_region:
            raise
        print(ex, flush=True)
        print("Preparing: borders from the map data of the whole country (only once, can take long)", flush=True)
        extract_borders(data_dir, extract)
    else:
        if els:
            osm.write_part(path, els)


def load(code, data_dir, extract=None):
    """code: a country (RO) or its region (RO-CJ), which also needs the name of the extract. -> polygon in degrees"""
    path = _path(code, data_dir)
    if not path.exists():
        _fetch(code, data_dir, extract)
    parts = [p for el in (osm.read_part(path) if path.exists() else []) if el["type"] == "relation"
             for p in osm.relation_polygons(el)]
    if not parts:
        raise ValueError(f"OSM has no border for {code}")
    return shapely.union_all(parts)


def to_pixels(geom):
    return shapely.transform(geom, lambda a: np.column_stack(to_px(a[:, 0], a[:, 1])))


def tiles(geom):
    """-> [(latitude, longitude)] of the tiles the region touches"""
    w, s, e, n = geom.bounds
    out = []
    for lat in range(math.floor(s), math.ceil(n)):
        row = geom.intersection(box(w, lat, e, lat + 1))     # a long border is slow to cut for every tile
        out += [(lat, lon) for lon in range(math.floor(w), math.ceil(e))
                if row.intersection(box(lon, lat, lon + 1, lat + 1)).area > 1e-7]
    return out


def cells(bbox, geom, size, margin):
    """Cells of the bbox whose core touches the region."""
    px = to_pixels(geom)
    shapely.prepare(px)
    return [c for c in cells_for(bbox, size, margin)
            if px.intersects(box(c.cx * size, c.cy * size, (c.cx + 1) * size, (c.cy + 1) * size))]
