"""Buildings, roads, railways and water from OpenStreetMap. Needed only for the mask: where trees cannot be.

The data comes from the Geofabrik extract (<data>/<country>-*.osm.pbf), converted once to FlatGeobuf with a spatial
index. Overpass is used only for the border of the area."""
import gzip
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pyogrio
import shapely
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union

from . import countries

SERVERS = ("https://overpass-api.de/api/interpreter",
           "https://overpass.private.coffee/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter")
RAILS = ("rail", "tram", "light_rail")
LAYERS = {
    "polygons": ("multipolygons", "MultiPolygon",
                 "(building IS NOT NULL AND building <> 'no') OR \"natural\" = 'water'"),
    "lines": ("lines", "LineString",
              f"highway IS NOT NULL OR railway IN {RAILS}"),
}

# half the carriageway width, m
ROAD_HALF_WIDTH = {"motorway": 8, "trunk": 8, "primary": 6, "secondary": 5, "tertiary": 4.5,
                   "unclassified": 3.5, "residential": 3.5, "living_street": 3, "service": 2.5,
                   "track": 2, "footway": 1, "path": 1, "cycleway": 1.5, "pedestrian": 2, "steps": 1}
SKIP_ROADS = {"proposed", "construction", "abandoned", "razed"}
RAIL_HALF_WIDTH = 3.5


def _post(url, query):
    req = urllib.request.Request(url, urllib.parse.urlencode({"data": query}).encode(),
                                 {"User-Agent": "worldveg", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=200) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        d = json.loads(raw)
    if "remark" in d and "error" in d["remark"].lower():
        raise RuntimeError(d["remark"])
    return d["elements"]


def fetch(query, rounds=6):
    errors = []
    for i in range(rounds):
        for url in SERVERS:
            try:
                return _post(url, query)
            except Exception as ex:
                errors.append(f"{urllib.parse.urlsplit(url).hostname}: {str(ex)[:100]}")
        if i + 1 < rounds:
            time.sleep(10 * (i + 1))
    raise RuntimeError("OSM is unavailable: " + "; ".join(errors[-3:]))


def read_part(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def write_part(path, els):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=5) as f:
        json.dump(els, f, ensure_ascii=False)
    os.replace(tmp, path)


def source(data_dir, extract):
    if path := countries.local(extract, data_dir):
        return path
    raise FileNotFoundError(f"No OSM extract {extract}-*.osm.pbf in {data_dir}: run python -m worldveg download")


def prepare(data_dir, extract):
    """PBF extract -> two FlatGeobuf files; not repeated. -> {layer: path}"""
    pbf = source(data_dir, extract)
    folder = Path(data_dir) / "osm"
    folder.mkdir(parents=True, exist_ok=True)
    out = {k: folder / f"{pbf.name.split('.')[0]}_{k}.fgb" for k in LAYERS}
    pyogrio.set_gdal_config_options({"OSM_CONFIG_FILE": str(Path(__file__).with_name("osmconf.ini")),
                                     "CPL_TMPDIR": str(folder), "OSM_MAX_TMPFILE_SIZE": "4000"})
    for k, (layer, geometry, where) in LAYERS.items():
        if out[k].exists():
            continue
        print(f"Preparing: OpenStreetMap {k} of the whole country (only once, can take long)", flush=True)
        t0 = time.time()
        tmp = folder / f"tmp_{k}.fgb"
        tmp.unlink(missing_ok=True)
        with pyogrio.open_arrow(pbf, layer=layer, where=where, use_pyarrow=False) as (meta, stream):
            pyogrio.write_arrow(stream, tmp, driver="FlatGeobuf", geometry_type=geometry, crs=meta["crs"],
                                geometry_name=meta["geometry_name"] or "wkb_geometry")
        os.replace(tmp, out[k])
        print(f"OSM {k}: {out[k].stat().st_size / 1e6:.0f} MB in {time.time() - t0:.0f} s", flush=True)
    return out


def _read(path, bbox, columns):
    meta, _, geom, fields = pyogrio.raw.read(path, bbox=tuple(bbox), columns=columns)
    values = dict(zip(meta["fields"], fields))
    geoms = shapely.from_wkb(geom, on_invalid="ignore")       # OSM has some "buildings" made of two points
    ok = ~shapely.is_missing(geoms)
    return geoms[ok], [values[c][ok] for c in columns]


def road_half_width(highway, railway, tunnel):
    """Half the line's width, m; None if it does not get in the way of trees."""
    if tunnel in ("yes", "building_passage") or highway in SKIP_ROADS:
        return None
    if highway:
        return ROAD_HALF_WIDTH.get(highway.replace("_link", ""), 1.5)
    return RAIL_HALF_WIDTH if railway in RAILS else None


def load(bbox, data_dir, extract):
    """-> (polygons [(kind, rings)], lines [(points, half width)])"""
    files = prepare(data_dir, extract)
    polys, lines = [], []
    geoms, (building,) = _read(files["polygons"], bbox, ["building"])
    for g, b in zip(geoms, building):
        for p in getattr(g, "geoms", [g]):
            polys.append(("building" if b else "water", [shapely.get_coordinates(r) for r in (p.exterior, *p.interiors)]))
    geoms, tags = _read(files["lines"], bbox, ["highway", "railway", "tunnel"])
    for g, hw, rail, tunnel in zip(geoms, *tags):
        w = road_half_width(hw, rail, tunnel)
        if w:
            lines.append((shapely.get_coordinates(g), w))
    return polys, lines


def _line(geom):
    return [(p["lon"], p["lat"]) for p in geom or [] if p]


def relation_polygons(el):
    roles = {"outer": [], "inner": []}
    for m in el.get("members", []):
        pts = _line(m.get("geometry"))
        if m["type"] == "way" and len(pts) > 1:
            roles["inner" if m.get("role") == "inner" else "outer"].append(LineString(pts))
    outer = unary_union(list(polygonize(unary_union(roles["outer"])))) if roles["outer"] else Polygon()
    if roles["inner"]:
        outer = outer.difference(unary_union(list(polygonize(unary_union(roles["inner"])))))
    return [g for g in getattr(outer, "geoms", [outer]) if not g.is_empty]
