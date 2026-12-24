"""Countries and their OpenStreetMap extracts, from Geofabrik's index."""
import json
import os
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = "https://download.geofabrik.de/index-v1-nogeom.json"
OUTLINES = "https://download.geofabrik.de/index-v1.json"
AGENT = {"User-Agent": "worldveg"}


def _download(url, path, progress=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r, open(tmp, "wb") as f:
        total, done = int(r.headers.get("Content-Length") or 0), 0
        while block := r.read(1 << 20):
            f.write(block)
            done += len(block)
            if progress:
                progress(done, total)
    if total and done != total:
        raise OSError(f"{url}: got {done} of {total} bytes")
    os.replace(tmp, path)


def parse(index):
    """-> {code: (name, extract name, address)}"""
    out = {}
    for p in (f["properties"] for f in index["features"]):
        for code in p.get("iso3166-1:alpha2", []):
            if "pbf" in p["urls"] and p["id"] != "ile-de-clipperton":        # an empty islet that shares a code with Polynesia
                out[code] = (p["name"], p["id"].rsplit("/", 1)[-1], p["urls"]["pbf"])
    return out


def load():
    path = ROOT / ".cache" / "geofabrik.json"
    if not path.exists():
        _download(INDEX, path)
    return parse(json.loads(path.read_text(encoding="utf-8")))


def parse_bounds(index):
    """-> {code: (west, south, east, north)} of the largest part: a country across the 180th meridian has several"""
    out = {}
    for f in index["features"]:
        shape = f["geometry"]
        boxes = []
        for part in shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]:
            xs, ys = [p[0] for p in part[0]], [p[1] for p in part[0]]
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
        for code in f["properties"].get("iso3166-1:alpha2", []):
            if f["properties"]["id"] != "ile-de-clipperton":
                out[code] = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    return out


def bounds():
    path = ROOT / ".cache" / "geofabrik-outlines.json"
    if not path.exists():
        _download(OUTLINES, path)
    return parse_bounds(json.loads(path.read_text(encoding="utf-8")))


def find(code):
    known = load()
    if code not in known:
        raise ValueError(f"Geofabrik has no extract for country {code!r}")
    return known[code]


def local(name, data_dir):
    """The newest extract already in the data folder, or None. 'latest' sorts after any date."""
    found = [p for p in Path(data_dir).glob(f"{name}-*.osm.pbf")
             if re.fullmatch(r"-(\d+|latest)\.osm\.pbf", p.name[len(name):])]
    return max(found, key=lambda p: p.name, default=None)


def download(code, data_dir):
    """Downloads the country's extract unless there is one. -> path"""
    _, name, url = find(code)
    if path := local(name, data_dir):
        return path
    path, shown = Path(data_dir) / f"{name}-latest.osm.pbf", -1
    print(f"Downloading {url}", flush=True)

    def progress(done, total):
        nonlocal shown
        if total and (pct := done * 100 // total) >= shown + 5:
            shown = pct
            print(f"  {pct}% of {total / 1e6:.0f} MB", flush=True)
    _download(url, path, progress)
    return path
