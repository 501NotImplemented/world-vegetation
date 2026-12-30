<img src="worldveg/assets/logo.svg" width="88" alt="World Vegetation logo">

# World Vegetation for X-Plane 12

Builds an X-Plane 12 overlay with forests, single trees and shrubs where they really grow, **for any country**. Plant
positions and heights come from the global canopy height map by Meta and the World Resources Institute; the models come
from the default X-Plane 12 library.

The packages add to simHeaven X-WORLD and do not replace it: where simHeaven already has a forest or trees, no new ones
are placed. The tool also works without simHeaven; the log then says that it is not installed.

**Recommended:** use it together with [XP12 Forest Tweak](https://forums.x-plane.org/files/file/101933-xp12-forest-tweak-denser-forests-custom-tree-hight-including-3d-trees/)
by E11i0t09 (free, also on [GitHub](https://github.com/E11i0t09/xp12-forest-tweak)). World Vegetation decides where the
forests are; Forest Tweak makes them denser, from about 1.5 to 2.8 times as many trees, by changing X-Plane's own forest
files, which World Vegetation uses. Single trees and shrubs keep their mapped positions. The changes can be undone at any
time.

![Khotyn Fortress, without and with World Vegetation](docs/compare/khotyn.jpg)

- **Just want the forests of Ukraine?** [Download the finished package](#finished-package-ukraine).
- **Another country?** [Build it in a window](#build-your-own-country): choose the country and press Build.

![The World Vegetation window](docs/window.png)

## With and without World Vegetation

Each pair was taken from the same point, at the same time of day and with the same weather settings; only the vegetation
package was switched off. simHeaven X-WORLD Pro, Global Forests v2 and XP12 Forest Tweak (about 2.8 times as many trees,
original tree height) are active in both pictures, so the difference is what World Vegetation adds on top of them.

![River valley in Prykarpattia, without and with World Vegetation](docs/compare/valley_prykarpattia.jpg)

![Kremenets, without and with World Vegetation](docs/compare/kremenets.jpg)

<details>
<summary>More pairs: the Carpathians, a town, fields and steppe</summary>

![Yaremche in the Carpathians, without and with World Vegetation](docs/compare/yaremche.jpg)

![Kamianets-Podilskyi, without and with World Vegetation](docs/compare/kamianets.jpg)

![Fields in Podillia, without and with World Vegetation](docs/compare/podillia.jpg)

![Steppe in southern Ukraine, without and with World Vegetation](docs/compare/steppe.jpg)

</details>

## Finished package: Ukraine

The finished package for all of Ukraine (111 tiles, about 990 million trees, 31 million shrubs and 1.1 million hectares of
forest polygons) is in the [releases](https://github.com/501NotImplemented/world-vegetation/releases/tag/v0.2.0) as four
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
Without simHeaven those places stay empty. To fill them, build the package yourself without simHeaven installed.

## How it works

1. **Canopy map.** Each 1°×1° tile is split into cells, and the height map for them is downloaded (about 0.77 m per pixel).
2. **Masks.** Nothing is planted on buildings, roads, railways or water (OpenStreetMap), on airports (`apt.dat` of every
   enabled package), on buildings from `*_VFR` packages, or where simHeaven already has vegetation.
3. **Detection.** Continuous canopy of 2,000 m² or more becomes a forest polygon. Narrower strips and low growth become
   single trees. Plants 1.5–3 m high become shrubs.
4. **Models.** The climate (Köppen-Geiger, about 1 km) and the forest type (Copernicus Land Cover, about 100 m) decide
   between conifers, broadleaves and mixed forest, from cold to tropical. A single tree gets a random species from those
   that fit the place and the height.
5. **Output.** The result is clipped to the border of the country and saved as a DSF without exclusion zones, so that
   simHeaven's forests stay visible.

## Build your own country

You need:

- X-Plane 12 with Global Scenery for the country.
- DSFTool from the [X-Plane Scenery Tools](https://developer.x-plane.com/tools/).
- Python 3 (tested with 3.14 on Windows 11).
- Internet access and free disk space. All of Ukraine takes tens of gigabytes with its downloads and cache.

Get the tool:

```powershell
git clone https://github.com/501NotImplemented/world-vegetation.git
cd world-vegetation
python -m pip install -r requirements.txt
```

Open the window: double-click `WorldVegetation.bat`, or run `python -m worldveg.ui`.

1. Check the folders. X-Plane is found by itself, whether it came from its own installer or from Steam.
2. Choose the country, or type a part of its name.
3. To try it on a small part first, fill in **Area** with regions (`RO-CJ`) or tiles (`+46+023`). Empty means the whole
   country.
4. Press **Build**. The first run downloads the country's OpenStreetMap extract, up to several gigabytes for the largest
   countries. A whole country can take many hours.

The map shows the country and its neighbours. During a build it marks every tile and fills it with trees as it is done;
tiles that failed are red. Drag to move the map, turn the wheel to zoom, double-click to return. **Show log** opens
the full output.

Each tile is built, checked and copied into `Custom Scenery`, unless you turn installing off. You can press **Stop** at any
time: finished tiles are kept, and Build continues from there.

The package is named after the country, for example `Romania_Vegetation`. In `scenery_packs.ini`, put it below the airports
and above orthophotos and meshes.

### Good to know

- **Countries.** The list has the 198 countries and territories for which [Geofabrik](https://download.geofabrik.de/) has
  an OpenStreetMap extract. Ukraine has been built in full; for Romania, one border tile has been built and checked. The
  others use the same data and code but have not been tried.
- **Species** follow the climate and forest type, within what the X-Plane library has: there is no larch or eucalyptus,
  so Siberia gets spruce and fir, and Australia gets other broadleaved trees. Where the maps know nothing, the plants are
  temperate. Shrubs are the same everywhere. The choice is made in [`worldveg/plants.py`](worldveg/plants.py) and
  [`worldveg/biome.py`](worldveg/biome.py).
- **Tiles built before v0.4.0** keep their old trees. To give them the new ones, build them again with
  `python -m worldveg build --tile +46+023 --force`, then copy the tile from the `packages` folder in your data folder.
- **Overseas territories.** A country's border may include them, but its extract may not, and then buildings and roads are
  missing from the masks. For such countries, fill in Area.
- **Regions** work where OpenStreetMap marks them as `admin_level=4` with an ISO 3166-2 code. Elsewhere, use tiles.

## Command line

The window saves its choices in `settings.local.json`, and the commands use the same file. Git ignores it, so your paths
never end up in the repository:

```json
{
  "xplane": "C:/X-Plane 12",
  "dsftool": "C:/xptools/tools/DSFTool.exe",
  "data": "C:/world-vegetation-data",
  "country": "RO"
}
```

| Key | Meaning |
| --- | --- |
| `xplane` | X-Plane 12 folder |
| `dsftool` | path to DSFTool |
| `data` | folder for downloads, cache and finished packages; one folder can serve several countries |
| `country` | ISO 3166-1 code, for example `RO` or `CZ` |
| `package` | package name; made from the country's name by default |
| `workers` | number of worker processes, 4 by default |
| `cpu_mask` | bit mask of CPU cores for the queue (Windows only), 0 = all cores |

Height, area and spacing thresholds can be changed in the same file. The full list is in
[worldveg/config.py](worldveg/config.py).

The queue does the same as the Build button:

```powershell
python -m worldveg.batch
python -m worldveg.batch RO-CJ +46+023 --no-install
```

The log is `<data>/batch_<country>.jsonl`. Single steps:

| Command | What it does |
| --- | --- |
| `python -m worldveg download` | downloads the country's OpenStreetMap extract |
| `python -m worldveg fetch --tile +46+023` | downloads the canopy map in advance; optional, `build` downloads what is missing |
| `python -m worldveg build --tile +46+023` | writes the DSF to `<data>/packages/<package>` |
| `python -m worldveg verify --tile +46+023` | reads the DSF back and looks for trees on buildings, roads, water, airports, over simHeaven or abroad; exit code 1 if there are any |

| Option | What it does |
| --- | --- |
| `--region RO-CJ` | every tile of a region instead of one tile; `build` skips finished ones |
| `--bbox west,south,east,north` | only part of a tile, together with `--tile` |
| `--force` | rebuild the region's finished tiles too |
| `--out folder` | another package folder |
| `--settings file` | another settings file |

## Tests

```powershell
python -m pytest
```

## Data sources

- **Trees and shrubs:** Version 2 High Resolution Canopy Height Maps (CHMv2), Meta and World Resources Institute, 2026.
  Source imagery for CHM © 2016 Vantor. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data was changed:
  forests, single trees and shrubs were extracted from the height map.
- **Buildings, roads, water, borders, the map in the window:** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
- **Plant models:** the default X-Plane 12 library (Laminar Research).
- **Flags in the window:** [Flagpedia](https://flagpedia.net/download), public domain.
- **Climate:** Köppen-Geiger maps 1991–2020, [Beck et al. (2023)](https://doi.org/10.1038/s41597-023-02549-6),
  CC BY 4.0 as stated on [their site](https://www.gloh2o.org/koppen/).
- **Forest types:** Copernicus Global Land Service, [Land Cover 100m, 2019](https://doi.org/10.5281/zenodo.3939050), CC BY 4.0.

Each build puts a `SOURCES.txt` with these credits next to the package. Keep that file if you share the package.
