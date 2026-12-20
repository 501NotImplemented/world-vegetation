"""Що вже стоїть у симуляторі: рослинність simHeaven і будівлі з *_VFR."""
import json
import math
from pathlib import Path

from . import dsf

SIMHEAVEN = ("simHeaven_X-WORLD-Pro_Europe-06-extras1", "simHeaven_X-WORLD-Pro_Europe-07-extras2",
             "simHeaven_X-WORLD-Pro_Europe-10-forests")
HEDGES = ("hedge_",)
GLOBAL = Path("Global Scenery") / "X-Plane 12 Global Scenery"


def no_land(settings, lat, lon):
    """-> причина пропуску тайла або None. Тайла, що цілком у морі, X-Plane не має навіть у Global Scenery;
    межа області з OSM захоплює такі тайли через територіальні води."""
    if (Path(settings.xplane) / GLOBAL / dsf.tile_path(lat, lon)).exists():
        return None
    return f"суші немає: у Global Scenery X-Plane немає DSF {dsf.tile_name(lat, lon)}"


def simheaven(settings, lat, lon):
    """-> (полігони [кільця], лінії [точки], точкові дерева [(lon, lat)]).
    Тайла немає в пакеті simHeaven: отже, simHeaven нічого там не садить."""
    areas, lines, points = [], [], []
    for pack in SIMHEAVEN:
        path = settings.custom_scenery / pack / dsf.tile_path(lat, lon)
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
    """Повернутий прямокутник моделі. В OBJ x дивиться на схід, z на південь."""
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
    """-> (кільця, назви моделей, яких не вдалося знайти)"""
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
