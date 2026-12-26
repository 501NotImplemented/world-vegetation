"""Airport boundaries, runways and helipads from the apt.dat of every enabled package."""
import json
import math
from pathlib import Path

RUNWAY_SIDE = 25.0    # m beside the runway, in case the package has no boundary
PAD_RADIUS = 25.0


def enabled_packs(custom_scenery: Path):
    """Folders from scenery_packs.ini in priority order, without the disabled ones."""
    packs = []
    listing = custom_scenery / "scenery_packs.ini"
    if not listing.exists():                             # X-Plane writes it at the first start, with every package enabled
        return sorted(p for p in custom_scenery.glob("*") if p.is_dir())
    for line in listing.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("SCENERY_PACK ") and "*GLOBAL_AIRPORTS*" not in line:
            p = line.split(" ", 1)[1].strip().rstrip("/\\")
            packs.append(Path(p) if Path(p).is_absolute() else custom_scenery.parent / p)
    return packs


def _strip(lat1, lon1, lat2, lon2, half):
    k = math.cos(math.radians(lat1))
    dx, dy = (lon2 - lon1) * k, lat2 - lat1
    n = math.hypot(dx, dy) or 1e-9
    half += RUNWAY_SIDE
    ux, uy = dx / n * half / 111320, dy / n * half / 111320
    ring = [(lon1 + (-ux - uy) / k, lat1 - uy + ux), (lon2 + (ux - uy) / k, lat2 + uy + ux),
            (lon2 + (ux + uy) / k, lat2 + uy - ux), (lon1 + (-ux + uy) / k, lat1 - uy - ux)]
    return ring


def _circle(lat, lon, r):
    k = math.cos(math.radians(lat))
    return [(lon + r / 111320 / k * math.cos(a), lat + r / 111320 * math.sin(a))
            for a in (i * math.pi / 8 for i in range(16))]


def parse(lines, bbox):
    """-> list of rings [(lon, lat), ...] that may touch the bbox."""
    west, south, east, north = bbox
    pad = 0.05
    rings, ring, inside = [], [], False

    def keep(r):
        return (min(p[0] for p in r) < east and max(p[0] for p in r) > west
                and min(p[1] for p in r) < north and max(p[1] for p in r) > south)

    def near(lat, lon):
        return south - pad < lat < north + pad and west - pad < lon < east + pad

    for line in lines:
        c = line[:4].split(None, 1)[0] if line[:4].strip() else ""
        if inside and c in ("111", "112", "113", "114"):
            p = line.split()
            ring.append((float(p[2]), float(p[1])))
            if c in ("113", "114"):
                if len(ring) > 2 and keep(ring):
                    rings.append(ring)
                ring = []
            continue
        if c == "130":
            inside, ring = True, []
        elif c:
            inside = False
            if c == "100":
                p = line.split()
                la1, lo1, la2, lo2 = float(p[9]), float(p[10]), float(p[18]), float(p[19])
                if near(la1, lo1):
                    rings.append(_strip(la1, lo1, la2, lo2, float(p[1]) / 2))
            elif c == "102":
                p = line.split()
                if near(float(p[2]), float(p[3])):
                    rings.append(_circle(float(p[2]), float(p[3]), PAD_RADIUS))
    return rings


def airport_rings(xplane: Path, bbox, data_dir: Path):
    xplane = Path(xplane)
    files = [p / "Earth nav data" / "apt.dat" for p in enabled_packs(xplane / "Custom Scenery")]
    files.append(xplane / "Global Scenery" / "Global Airports" / "Earth nav data" / "apt.dat")
    files = [f for f in files if f.exists()]
    sig = [[str(f), f.stat().st_size, int(f.stat().st_mtime)] for f in files]
    cache = Path(data_dir) / "airports" / ("_".join(f"{v:.3f}" for v in bbox) + ".json")
    if cache.exists():
        d = json.loads(cache.read_text(encoding="utf-8"))
        if d["sig"] == sig:
            return d["rings"]
    rings = []
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as h:
            rings += parse(h, bbox)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"sig": sig, "rings": rings}), encoding="utf-8")
    return rings
