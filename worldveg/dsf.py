"""Reads and writes DSF through DSFTool's text format."""
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

AREA, LINE, POINT = 0, 1, 2


@dataclass
class Polygon:
    name: str
    param: int
    rings: list

    @property
    def fill(self):
        return min(self.param // 256, 2)


@dataclass
class Dsf:
    properties: list = field(default_factory=list)
    polygons: list = field(default_factory=list)
    objects: list = field(default_factory=list)   # (name, lon, lat, heading)

    @property
    def exclusions(self):
        return [p for p in self.properties if p[0].startswith("sim/exclude")]


def parse(lines) -> Dsf:
    d, pdefs, odefs, cur = Dsf(), [], [], None
    for line in lines:
        p = line.split()
        if not p:
            continue
        k = p[0]
        if k == "POLYGON_POINT":
            if cur is not None:
                cur.rings[-1].append(tuple(map(float, p[1:])))
        elif k == "BEGIN_POLYGON":
            cur = Polygon(pdefs[int(p[1])], int(p[2]), [])
        elif k == "BEGIN_WINDING":
            cur.rings.append([])
        elif k == "END_POLYGON":
            d.polygons.append(cur)
            cur = None
        elif k == "POLYGON_DEF":
            pdefs.append(line.split(None, 1)[1].strip())
        elif k == "OBJECT_DEF":
            odefs.append(line.split(None, 1)[1].strip())
        elif k in ("OBJECT", "OBJECT_MSL", "OBJECT_AGL"):
            d.objects.append((odefs[int(p[1])], float(p[2]), float(p[3]), float(p[-1])))
        elif k == "PROPERTY":
            d.properties.append((p[1], " ".join(p[2:])))
    return d


def _run(dsftool, mode, src, dst):
    r = subprocess.run([dsftool, mode, str(src), str(dst)], capture_output=True, text=True, errors="replace")
    if r.returncode or not Path(dst).exists():
        raise RuntimeError(f"DSFTool {mode} {src}: {r.stdout[-800:]} {r.stderr[-800:]}")


def read(path, dsftool, cache_dir) -> Dsf:
    path = Path(path)
    st = path.stat()
    txt = Path(cache_dir) / "dsf" / f"{path.parents[2].name}_{path.stem}_{st.st_size}_{int(st.st_mtime)}.txt"
    if not txt.exists():
        txt.parent.mkdir(parents=True, exist_ok=True)
        tmp = txt.with_suffix(".tmp")
        _run(dsftool, "--dsf2text", path, tmp)
        tmp.replace(txt)
    with open(txt, encoding="utf-8", errors="replace") as f:
        return parse(f)


def tile_name(lat, lon):
    return f"{lat:+03d}{lon:+04d}"


def tile_path(lat, lon):
    return Path("Earth nav data") / f"{lat // 10 * 10:+03d}{lon // 10 * 10:+04d}" / f"{tile_name(lat, lon)}.dsf"


def text_lines(lat, lon, polygons):
    """An overlay without any sim/exclude_*: otherwise simHeaven's forests would disappear."""
    defs = {n: i for i, n in enumerate(sorted({p.name for p in polygons}))}
    out = ["A", "800", "DSF2TEXT", "",
           "PROPERTY sim/planet earth", "PROPERTY sim/overlay 1", "PROPERTY sim/creation_agent worldveg",
           f"PROPERTY sim/west {lon}", f"PROPERTY sim/east {lon + 1}",
           f"PROPERTY sim/north {lat + 1}", f"PROPERTY sim/south {lat}", ""]
    out += [f"POLYGON_DEF {n}" for n in defs]
    yield from out
    for p in polygons:
        yield (f"BEGIN_POLYGON {defs[p.name]} {p.param} {len(p.rings[0][0])}")
        for ring in p.rings:
            yield "BEGIN_WINDING"
            for pt in (ring.tolist() if hasattr(ring, "tolist") else ring):
                yield (f"POLYGON_POINT {pt[0]:.7f} {pt[1]:.7f}" + "".join(f" {v:g}" for v in pt[2:]))
            yield "END_WINDING"
        yield "END_POLYGON"


def text(lat, lon, polygons) -> str:
    return "\n".join(text_lines(lat, lon, polygons)) + "\n"


def write(path, lat, lon, polygons, dsftool):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    txt, tmp = path.with_suffix(".txt"), path.with_suffix(".new")
    with open(txt, "w", encoding="ascii") as f:
        f.writelines(line + "\n" for line in text_lines(lat, lon, polygons))
    try:
        _run(dsftool, "--text2dsf", txt, tmp)
        tmp.replace(path)
    finally:
        txt.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
