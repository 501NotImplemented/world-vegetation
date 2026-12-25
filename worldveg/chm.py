"""Meta/WRI canopy height map v2 (CC BY 4.0): reads windows from AWS, with a disk cache."""
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from .geo import ZOOM, Cell, quadkey

BASE = ("/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/"
        "forests/v2/global/dinov3_global_chm_v2_ml3/chm/")
FILE_ZOOM = 10
FILE_PX = 256 * 2 ** (ZOOM - FILE_ZOOM)
GDAL = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2",
            GDAL_HTTP_CONNECTTIMEOUT="30", GDAL_HTTP_LOW_SPEED_LIMIT="1", GDAL_HTTP_LOW_SPEED_TIME="60",   # no endless waits
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif")


def _read_remote(cell: Cell):
    out = np.zeros((cell.full, cell.full), np.uint8)
    bx0, by0, bx1, by1 = cell.bounds
    with rasterio.Env(**GDAL):
        for ty in range(by0 // FILE_PX, (by1 - 1) // FILE_PX + 1):
            for tx in range(bx0 // FILE_PX, (bx1 - 1) // FILE_PX + 1):
                fx, fy = tx * FILE_PX, ty * FILE_PX
                x0, y0 = max(bx0, fx), max(by0, fy)
                x1, y1 = min(bx1, fx + FILE_PX), min(by1, fy + FILE_PX)
                name = quadkey(tx, ty, FILE_ZOOM)
                try:
                    src = rasterio.open(f"{BASE}{name}.tif")
                except rasterio.RasterioIOError as ex:
                    if "404" not in str(ex):
                        raise
                    print(f"Warning: the canopy map has no file {name}", flush=True)     # sea; on land this is a gap
                    continue
                with src:
                    if src.width != FILE_PX or src.height != FILE_PX:
                        raise ValueError(f"Unexpected map file size: {src.width}x{src.height}")
                    part = src.read(1, window=Window(x0 - fx, y0 - fy, x1 - x0, y1 - y0))
                    if src.nodata is not None:
                        part = np.where(part == src.nodata, 0, part)
                out[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0] = part
    return out


def cache_path(cell: Cell, data_dir: Path):
    return Path(data_dir) / "chm" / f"{cell.cx}_{cell.cy}_{cell.size}_{cell.margin}.npz"


def read(cell: Cell, data_dir: Path):
    path = cache_path(cell, data_dir)
    if path.exists():
        return np.load(path)["h"]
    h = _read_remote(cell)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp.npz")
    np.savez_compressed(tmp, h=h)
    os.replace(tmp, path)
    return h


def prefetch(cells, data_dir, threads=12):
    """Downloads missing cells into the cache. -> [(cell, error)]"""
    todo = [c for c in cells if not cache_path(c, data_dir).exists()]
    print(f"Canopy map: {len(cells)} cells, to download: {len(todo)}", flush=True)
    failed, t0 = [], time.time()
    with ThreadPoolExecutor(threads) as ex:
        jobs = {ex.submit(read, c, data_dir): c for c in todo}
        for i, j in enumerate(as_completed(jobs), 1):
            if j.exception():
                failed.append((jobs[j], str(j.exception())[:200]))
            if i % 200 == 0 or i == len(todo):
                print(f"  canopy {i}/{len(todo)}  {time.time() - t0:.0f} s, errors: {len(failed)}", flush=True)
    return failed
