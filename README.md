# ukraine vegetation: vegetation of Ukraine for X-Plane 12

A tool that builds an X-Plane 12 overlay with forests, single trees and shrubs where they really grow. Plant positions
and heights come from the canopy height map by Meta and the World Resources Institute; the models come from the default
X-Plane 12 library.

The resulting package, `Ukraine_Vegetation`, adds to simHeaven X-WORLD Pro Europe and does not replace it: where simHeaven
already has a forest or trees, no new ones are placed. The tool also works without simHeaven.

## Download the finished forests

The finished package for all of Ukraine (111 tiles, about 990 million trees, 31 million shrubs and 1.1 million hectares of
forest polygons) is in the [releases](https://github.com/501NotImplemented/ukraine-vegetation/releases/latest) as four
archives. They take 4.3 GB together, 5.8 GB unpacked. They are not in git itself, because GitHub does not accept files
over 100 MB there.

| Archive | Longitude |
| --- | --- |
| `Ukraine_Vegetation_1_E022-E027.zip` | 22°–27° E |
| `Ukraine_Vegetation_2_E027-E031.zip` | 27°–31° E |
| `Ukraine_Vegetation_3_E031-E034.zip` | 31°–34° E |
| `Ukraine_Vegetation_4_E034-E041.zip` | 34°–41° E |

1. Download all the parts or only the ones you need: each works on its own.
2. Unpack them into `X-Plane 12/Custom Scenery`. All parts go into one folder, `Ukraine_Vegetation`.
3. In `scenery_packs.ini`, put it below the airports and above orthophotos and meshes.

The package was built with simHeaven X-WORLD Pro Europe installed, so it has no forests where simHeaven has its own.
Without simHeaven those places stay empty. To fill them, build the package yourself as described below.

## How it works

1. **Canopy map.** Each 1°×1° tile is split into cells, and the height map for them is downloaded (about 0.77 m per pixel).
2. **Masks.** Nothing is planted on buildings, roads, railways or water (OpenStreetMap), on airports (`apt.dat` of every
   enabled package), on buildings from `*_VFR` packages, or where simHeaven already has vegetation.
3. **Detection.** Continuous canopy of 2,000 m² or more becomes a forest polygon. Narrower strips and low growth become
   single trees. Plants 1.5–3 m high become shrubs.
4. **Models.** The species is picked at random from those that fit the height.
5. **Output.** The result is clipped to the border of Ukraine and saved as a DSF without exclusion zones, so that
   simHeaven's forests stay visible.

## What you need to build it yourself

- X-Plane 12 with Global Scenery for the tiles you want.
- DSFTool from the [X-Plane Scenery Tools](https://developer.x-plane.com/tools/).
- Python 3 (tested with 3.14 on Windows 11).
- An OpenStreetMap extract: [ukraine-latest.osm.pbf](https://download.geofabrik.de/europe/ukraine-latest.osm.pbf).
- Internet access for the canopy map and the border of Ukraine. Downloads are cached.

The tool's messages are in Ukrainian.

## Installing the tool

```powershell
git clone https://github.com/501NotImplemented/ukraine-vegetation.git
cd ukraine-vegetation
python -m pip install -r requirements.txt
```

Create `settings.local.json` in the repository root. Git ignores it, so your paths never end up in the repository:

```json
{
  "xplane": "C:/X-Plane 12",
  "dsftool": "C:/xptools/tools/DSFTool.exe",
  "data": "C:/ukraine-vegetation-data"
}
```

| Key | Meaning |
| --- | --- |
| `xplane` | X-Plane 12 folder |
| `dsftool` | path to DSFTool |
| `data` | folder for downloads, cache and finished packages; put the `ukraine-*.osm.pbf` extract here too |
| `package` | package name, `Ukraine_Vegetation` by default |
| `workers` | number of worker processes, 4 by default |
| `cpu_mask` | bit mask of CPU cores for the batch queue (Windows only), 0 = all cores |

Height, area and spacing thresholds can be changed in the same file. The full list is in
[ukrveg/config.py](ukrveg/config.py).

## Usage

One tile:

```powershell
python -m ukrveg fetch --tile +49+024
python -m ukrveg build --tile +49+024
python -m ukrveg verify --tile +49+024
```

- `fetch` downloads the canopy map in advance. This step is optional: `build` downloads whatever is missing.
- `build` writes the DSF to `<data>/packages/Ukraine_Vegetation`.
- `verify` reads the finished DSF back and compares it with the vector data: no trees on buildings, roads, water or
  airports, on top of simHeaven, or outside Ukraine. The exit code is 1 if something is wrong.

| Option | What it does |
| --- | --- |
| `--tile +49+024` | one tile |
| `--region UA-46` | every tile of a region, by ISO 3166-2 code; `build` skips finished ones |
| `--bbox west,south,east,north` | only part of a tile, together with `--tile` |
| `--force` | rebuild the region's finished tiles too |
| `--out folder` | another package folder |
| `--settings file` | another settings file |

Several regions in a row, or all of Ukraine if you name none:

```powershell
python -m ukrveg.batch UA-46 UA-26
```

The queue builds and verifies each tile, then **copies it straight into `Custom Scenery`**. The log is
`<data>/batch.jsonl`; when you run the queue again, finished tiles are skipped.

`build` and `verify` install nothing: copy the package folder into `Custom Scenery` yourself.

## Tests

```powershell
python -m pytest
```

## Data sources

- **Trees and shrubs:** Version 2 High Resolution Canopy Height Maps (CHMv2), Meta and World Resources Institute, 2026.
  Source imagery for CHM © 2016 Vantor. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data was changed:
  forests, single trees and shrubs were extracted from the height map.
- **Buildings, roads, water, borders:** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
- **Plant models:** the default X-Plane 12 library (Laminar Research).

Each build puts a `SOURCES.txt` with these credits next to the package. Keep that file if you share the package.
