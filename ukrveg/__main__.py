"""python -m ukrveg fetch|build|verify (--tile +49+024 | --region UA-46) [--bbox захід,південь,схід,північ] [--out тека]

--region опрацьовує всі тайли, яких торкається область. Тайл завжди збираємо цілим у межах кордону України,
тож сусідня область уже готових тайлів не перебудовує (build пропускає їх, якщо немає --force)."""
import argparse
import json
import re
import sys
from pathlib import Path

from . import chm, config, dsf, region, scenery
from .build import build, low_priority


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="ukrveg")
    ap.add_argument("command", choices=["fetch", "build", "verify"])
    ap.add_argument("--tile")
    ap.add_argument("--region", help="код ISO 3166-2, наприклад UA-46")
    ap.add_argument("--bbox")
    ap.add_argument("--force", action="store_true", help="перебудувати готові тайли")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--settings")
    a = ap.parse_args(argv)
    if not (a.tile or a.region):
        ap.error("потрібен --tile або --region")
    if a.bbox and not a.tile:
        ap.error("--bbox працює лише разом із --tile")
    s = config.load(a.settings)
    area = region.load("UA", s.data_dir)
    if a.tile:
        m = re.fullmatch(r"([+-]\d{2})([+-]\d{3})", a.tile)
        if not m:
            ap.error("тайл має вигляд +49+024")
        tiles = [(int(m[1]), int(m[2]))]
    else:
        tiles = region.tiles(region.load(a.region, s.data_dir))
    out = a.out or s.data_dir / "packages" / s.package
    low_priority()
    code = 0
    for lat, lon in tiles:
        bbox = tuple(map(float, a.bbox.split(","))) if a.bbox else (lon, lat, lon + 1, lat + 1)
        if not (lon <= bbox[0] < bbox[2] <= lon + 1 and lat <= bbox[1] < bbox[3] <= lat + 1):
            ap.error("bbox виходить за межі тайла")
        print(f"== {dsf.tile_name(lat, lon)}", flush=True)
        if why := scenery.no_land(s, lat, lon):
            print("пропущено,", why)
            continue
        if a.command == "fetch":
            failed = chm.prefetch(region.cells(bbox, area, s.cell_px, s.margin_px), s.data_dir)
            for cell, why in failed:
                print("ПОМИЛКА", cell, why)
            code |= bool(failed)
        elif a.command == "build":
            if a.region and not a.force and (out / dsf.tile_path(lat, lon)).exists():
                print("уже готовий")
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
