"""python -m worldveg download|fetch|build|verify [--tile +49+024 | --region RO-CJ] [--bbox west,south,east,north]

The country comes from the settings; download gets its OpenStreetMap extract.
--region processes every tile the region touches. A tile is always built whole, within the border of the country,
so a neighbouring region does not rebuild finished tiles (build skips them unless --force is given)."""
import argparse
import json
import re
import sys
from pathlib import Path

from . import chm, config, countries, dsf, region, scenery
from .build import build, low_priority


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="worldveg")
    ap.add_argument("command", choices=["download", "fetch", "build", "verify"])
    ap.add_argument("--tile")
    ap.add_argument("--region", help="ISO 3166-2 code, for example RO-CJ, or the country code for all its tiles")
    ap.add_argument("--bbox")
    ap.add_argument("--force", action="store_true", help="rebuild finished tiles")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--settings")
    argv = sys.argv[1:] if argv is None else list(argv)
    for name in ("--tile", "--bbox"):                    # argparse takes a value like -33+151 for an option
        if name in argv[:-1]:
            i = argv.index(name)
            argv[i:i + 2] = [f"{name}={argv[i + 1]}"]
    a = ap.parse_args(argv)
    if a.command != "download" and not (a.tile or a.region):
        ap.error("--tile or --region is required")
    if a.bbox and not a.tile:
        ap.error("--bbox only works together with --tile")
    s = config.load(a.settings)
    if not s.country:
        ap.error('set "country" in the settings, for example "RO"')
    if a.command == "download":
        print(countries.download(s.country, s.data_dir))
        return 0
    if a.region and a.region.split("-")[0] != s.country:
        ap.error(f"--region {a.region} is not in {s.country}, the country in the settings")
    area = region.load(s.country, s.data_dir)
    if a.tile:
        m = re.fullmatch(r"([+-]\d{2})([+-]\d{3})", a.tile)
        if not m:
            ap.error("a tile looks like +49+024")
        tiles = [(int(m[1]), int(m[2]))]
    else:
        tiles = region.tiles(region.load(a.region, s.data_dir, s.extract))
    out = a.out or s.data_dir / "packages" / s.package_name
    low_priority()
    code = 0
    for lat, lon in tiles:
        bbox = tuple(map(float, a.bbox.split(","))) if a.bbox else (lon, lat, lon + 1, lat + 1)
        if not (lon <= bbox[0] < bbox[2] <= lon + 1 and lat <= bbox[1] < bbox[3] <= lat + 1):
            ap.error("bbox goes beyond the tile")
        print(f"== {dsf.tile_name(lat, lon)}", flush=True)
        if why := scenery.no_land(s, lat, lon):
            print("skipped:", why)
            continue
        if a.command == "fetch":
            failed = chm.prefetch(region.cells(bbox, area, s.cell_px, s.margin_px), s.data_dir)
            for cell, why in failed:
                print("ERROR", cell, why)
            code |= bool(failed)
        elif a.command == "build":
            if a.region and not a.force and (out / dsf.tile_path(lat, lon)).exists():
                print("already built")
                continue
            path, stats = build(s, lat, lon, bbox, out, area)
            print(path)
            print(json.dumps(stats, ensure_ascii=False), flush=True)
        else:
            from .verify import verify
            code |= verify(s, lat, lon, bbox, out, area)
    return code


if __name__ == "__main__":
    sys.exit(main())
