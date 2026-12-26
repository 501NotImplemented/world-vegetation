"""Queue: python -m worldveg.batch [RO | RO-CJ | +46+023 ...] [--no-install] [--settings file]

Without arguments, the whole country from the settings. For each tile: build, verify, install into Custom Scenery.
Each step runs in its own process so that memory is released. The log is <data>/batch_<country>.jsonl; finished tiles
are skipped on the next run."""
import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import config, countries, dsf, region, scenery

TILE = re.compile(r"([+-]\d{2})([+-]\d{3})")


def pin(mask):
    """Pins the queue to CPU cores (Windows); the build and its workers inherit this."""
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    if not k.SetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.c_size_t(mask)):
        raise ctypes.WinError()


def step(command, tile, settings_file=None):
    """Runs one command and shows its output as it comes. -> (success, output)"""
    args = [sys.executable, "-m", "worldveg", command, f"--tile={tile}"]             # with "=": -33+151 looks like an option
    args += ["--settings", str(settings_file)] if settings_file else []
    lines = []
    with subprocess.Popen(args, cwd=config.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8")) as p:
        for line in p.stdout:
            lines.append(line)
            print("   ", line.rstrip(), flush=True)
    return p.returncode == 0, "".join(lines)


def install(s, lat, lon):
    src = s.data_dir / "packages" / s.package_name
    dst = s.custom_scenery / s.package_name
    rel = dsf.tile_path(lat, lon)
    (dst / rel).parent.mkdir(parents=True, exist_ok=True)
    tmp = (dst / rel).with_suffix(".new")
    shutil.copy2(src / rel, tmp)
    os.replace(tmp, dst / rel)
    shutil.copy2(src / "SOURCES.txt", dst / "SOURCES.txt")


def try_install(s, lat, lon):
    """A file in use must not stop the queue; the next run installs the tile without building it."""
    try:
        install(s, lat, lon)
        return True
    except OSError as ex:
        print(f"    could not install the tile (is X-Plane running?): {ex}", flush=True)
        return False


def finished(log, installed=False):
    """Tiles that need no more work; installed=True leaves out those built with --no-install."""
    if not log.exists():
        return set()
    rows = {r["tile"]: r for r in map(json.loads, log.read_text(encoding="utf-8").splitlines())}         # the last one of each tile
    rows = {t: r for t, r in rows.items() if r["ok"] and "skipped" not in r}      # Global Scenery may be installed later
    return {t for t, r in rows.items() if not installed or r.get("installed", True)}


def tiles(s, areas):
    """Tiles of all the areas in order, without repeats. -> [(area, lat, lon)]"""
    out = {}
    for area in areas:
        if m := TILE.fullmatch(area):
            found = [(int(m[1]), int(m[2]))]
        else:
            found = region.tiles(region.load(area, s.data_dir, s.extract if "-" in area else None))
        for t in found:
            out.setdefault(t, area)
    return [(area, *t) for t, area in out.items()]


def run(s, areas, installing=True, settings_file=None):
    log = s.batch_log
    failed = []
    print("Preparing: borders", flush=True)
    todo = tiles(s, areas)
    done, built = finished(log, installing), finished(log)
    print("Tiles:", *(dsf.tile_name(lat, lon) for _, lat, lon in todo), flush=True)
    for i, (area, lat, lon) in enumerate(todo, 1):
        tile = dsf.tile_name(lat, lon)
        print(f"[{i}/{len(todo)}] {tile}", flush=True)
        if tile in done:
            print("    already finished", flush=True)
            continue
        t0 = time.time()
        if why := scenery.no_land(s, lat, lon):
            print("    skipped:", why, flush=True)
            row = dict(tile=tile, region=area, ok=True, skipped=why)
        elif tile in built and (s.data_dir / "packages" / s.package_name / dsf.tile_path(lat, lon)).exists():
            row = dict(tile=tile, region=area, ok=True, installed=try_install(s, lat, lon))       # built, but not installed
        else:
            ok, text = step("build", tile, settings_file)
            stats = json.loads(m[0]) if ok and (m := re.search(r"^\{.*\}$", text, re.M)) else {}
            if ok:
                ok, text = step("verify", tile, settings_file)
            installed = ok and installing and try_install(s, lat, lon)
            row = dict(tile=tile, region=area, ok=ok, installed=installed, total_s=round(time.time() - t0), **stats)
            if not ok:
                row["output"] = text[-2500:]
        if not row["ok"] or installing and not row.get("installed", True):
            failed.append(tile)
            print("    failed", flush=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Finished: {len(todo)} tiles, failed: {', '.join(failed) or 'none'}", flush=True)
    return failed


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="worldveg.batch")
    ap.add_argument("areas", nargs="*", help="country, regions or tiles; the whole country if left out")
    ap.add_argument("--no-install", action="store_true", help="do not copy tiles into Custom Scenery")
    ap.add_argument("--settings")
    argv = sys.argv[1:] if argv is None else argv
    minus = [a for a in argv if TILE.fullmatch(a)]       # argparse takes a tile like -33+151 for an option
    a = ap.parse_args([x for x in argv if x not in minus])
    areas = a.areas + minus
    s = config.load(a.settings)
    if not s.country:
        ap.error('set "country" in the settings, for example "RO"')
    if wrong := [x for x in areas if not TILE.fullmatch(x) and x.split("-")[0] != s.country]:
        ap.error(f"not in {s.country}, the country in the settings: {', '.join(wrong)}")
    if s.cpu_mask:
        pin(s.cpu_mask)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    countries.download(s.country, s.data_dir)
    return bool(run(s, areas or [s.country], not a.no_install, a.settings))


if __name__ == "__main__":
    sys.exit(main())
