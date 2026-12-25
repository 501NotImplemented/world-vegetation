"""What the simulator already has: simHeaven vegetation and buildings from *_VFR."""
import json
import math
from pathlib import Path

from . import dsf

SIMHEAVEN = ("extras1", "extras2", "forests")      # layers with vegetation, whatever the continent
HEDGES = ("hedge_",)
GLOBAL = Path("Global Scenery") / "X-Plane 12 Global Scenery"


def no_land(settings, lat, lon):
    """-> the reason to skip the tile, or None. X-Plane has no tile that is all sea, not even in Global Scenery;
    region borders in OSM include such tiles because of territorial waters."""
    if (Path(settings.xplane) / GLOBAL / dsf.tile_path(lat, lon)).exists():
        return None
    return f"no land: X-Plane's Global Scenery has no DSF {dsf.tile_name(lat, lon)}"


def simheaven_packs(settings):
    return [p for layer in SIMHEAVEN for p in sorted(settings.custom_scenery.glob(f"simHeaven_X-WORLD*-{layer}"))]


def simheaven(settings, lat, lon):
    """-> (polygons [rings], lines [points], single trees [(lon, lat)]).
    If a simHeaven package lacks the tile, simHeaven plants nothing there."""
    areas, lines, points = [], [], []
    for pack in simheaven_packs(settings):
        path = pack / dsf.tile_path(lat, lon)
        if not path.exists():
            continue
        for p in dsf.read(path, settings.dsftool, settings.data_dir).polygons:
            name = p.name.lower()
            rings = [[q[:2] for q in r] for r in p.rings]
            if name.endswith(".for"):
                if p.fill == dsf.AREA:
                    areas.append(rings)
                elif p.fill == dsf.LINE:
                    lines += rings
                else:
                    points += [q for r in rings for q in r]
            elif any(h in name for h in HEDGES):
                lines += rings
    return areas, lines, points


def _library(pack: Path):
    out = {}
    lib = pack / "library.txt"
    if lib.exists():
        for line in lib.read_text(encoding="utf-8", errors="replace").splitlines():
            p = line.split(None, 2)
            if len(p) == 3 and p[0].startswith("EXPORT"):
                out.setdefault(p[1], pack / p[2].strip())
    return out


def obj_bounds(path):
    xs, zs = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("VT") and line[2:3].isspace():
                p = line.split()
                xs.append(float(p[1]))
                zs.append(float(p[3]))
    return (min(xs), min(zs), max(xs), max(zs)) if xs else None


def footprint(lon, lat, heading, bounds):
    """The model's rotated rectangle. In OBJ, x points east and z points south."""
    x0, z0, x1, z1 = bounds
    a = math.radians(heading)
    k = math.cos(math.radians(lat)) * 111320
    ring = []
    for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1)):
        e = x * math.cos(a) - z * math.sin(a)
        n = -x * math.sin(a) - z * math.cos(a)
        ring.append((lon + e / k, lat + n / 111320))
    return ring


def vfr_buildings(settings, lat, lon):
    """-> (rings, names of models that were not found)"""
    rings, missing, bounds = [], set(), {}
    cache = settings.data_dir / "obj_bounds.json"
    known = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}

    def size_of(f):
        st = f.stat()
        key = f"{f}|{st.st_size}|{int(st.st_mtime)}"
        if key not in known:
            known[key] = obj_bounds(f)
        return known[key]

    for pack in sorted(settings.custom_scenery.glob("*_VFR")):
        path = pack / dsf.tile_path(lat, lon)
        if not path.exists():
            continue
        lib = _library(pack)
        d = dsf.read(path, settings.dsftool, settings.data_dir)
        for obj, olon, olat, hdg in d.objects:
            name = (pack.name, obj)
            if name not in bounds:
                f = pack / obj if (pack / obj).exists() else lib.get(obj)
                bounds[name] = size_of(f) if f and f.exists() else None
            if bounds[name]:
                rings.append(footprint(olon, olat, hdg, bounds[name]))
            else:
                missing.add(obj)
        rings += [[q[:2] for q in p.rings[0]] for p in d.polygons if p.name.endswith(".fac")]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    return rings, sorted(missing)
