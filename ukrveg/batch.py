"""Region queue: python -m ukrveg.batch [UA-46 UA-26 ...]

For each tile: build, verify, install into Custom Scenery. Each step runs in its own process so that memory
is released. The log is <data>/batch.jsonl; finished tiles are skipped on the next run."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import config, dsf, region, scenery

# west -> east; Donetsk and Luhansk regions last
ORDER = ("UA-46", "UA-26", "UA-21", "UA-77", "UA-61", "UA-07", "UA-56", "UA-68", "UA-18", "UA-05", "UA-32", "UA-71",
         "UA-35", "UA-51", "UA-48", "UA-65", "UA-43", "UA-74", "UA-59", "UA-53", "UA-12", "UA-23", "UA-63",
         "UA-14", "UA-09")


def pin(mask):
    """Pins the queue to CPU cores (Windows); the build and its workers inherit this."""
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    if not k.SetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.c_size_t(mask)):
        raise ctypes.WinError()


def step(command, tile):
    """-> (success, output)"""
    r = subprocess.run([sys.executable, "-m", "ukrveg", command, "--tile", tile], cwd=config.ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))      # otherwise the child's stderr uses the ANSI code page
    return r.returncode == 0, r.stdout + r.stderr[-1500:]


def install(s, lat, lon):
    src = s.data_dir / "packages" / s.package
    dst = s.custom_scenery / s.package
    rel = dsf.tile_path(lat, lon)
    (dst / rel).parent.mkdir(parents=True, exist_ok=True)
    tmp = (dst / rel).with_suffix(".new")
    shutil.copy2(src / rel, tmp)
    os.replace(tmp, dst / rel)
    shutil.copy2(src / "SOURCES.txt", dst / "SOURCES.txt")


def finished(log):
    if not log.exists():
        return set()
    rows = map(json.loads, log.read_text(encoding="utf-8").splitlines())
    return {r["tile"] for r in rows if r["ok"]}


def run(s, codes):
    log = s.data_dir / "batch.jsonl"
    failed = []
    for code in codes:
        for lat, lon in region.tiles(region.load(code, s.data_dir)):
            tile = dsf.tile_name(lat, lon)
            if tile in finished(log) or tile in failed:
                continue
            if why := scenery.no_land(s, lat, lon):
                row = dict(tile=tile, region=code, ok=True, skipped=why)
                with open(log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(json.dumps(row, ensure_ascii=False), flush=True)
                continue
            t0 = time.time()
            ok, text = step("build", tile)
            stats = json.loads(m[0]) if ok and (m := re.search(r"^\{.*\}$", text, re.M)) else {}
            if ok:
                ok, text = step("verify", tile)
            if ok:
                install(s, lat, lon)
            else:
                failed.append(tile)
            row = dict(tile=tile, region=code, ok=ok, total_s=round(time.time() - t0), **stats)
            if not ok:
                row["output"] = text[-2500:]
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(json.dumps(row, ensure_ascii=False), flush=True)
        print(f"== {code} finished, failed tiles: {failed or 'none'}", flush=True)
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    settings = config.load()
    if settings.cpu_mask:
        pin(settings.cpu_mask)
    sys.exit(bool(run(settings, sys.argv[1:] or ORDER)))
