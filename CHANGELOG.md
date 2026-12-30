# Changelog

Notes for v0.3.0 and earlier are in the [releases](https://github.com/501NotImplemented/world-vegetation/releases).

## v0.4.0 (2026-12-30)

- **Trees that suit the place.** The climate and the forest type now decide the models: spruce and fir in cold mountains,
  pines around the Mediterranean, kapok trees and palms in the tropics. Before, every country got temperate oaks and
  maples. Where the maps know nothing, the temperate set stays.
- **Finished tiles** keep their old trees until they are built again. The README says how.
- The first build downloads about 7 MB of climate map, and a small piece of the forest type map for each tile.

## v0.3.3 (2026-12-26)

- **Trees on buildings between about 33° north and 33° south.** There the margin around buildings was rounded down to one
  pixel of the canopy map, so a few trees could stand on a wall, and the check then refused the whole tile. The margin
  is now always rounded up. Tiles that failed for this are built again at the next Build.
- **Buildings, lakes and airports whose outline crosses itself** were left with holes, where trees could stand. The
  check refused such a tile too.
- **A tile that cannot be installed,** for example because X-Plane is using the file, no longer stops the whole queue. The
  next Build installs it without building it again.
- **A tile whose package was deleted** before it was installed is built again. Before, it stopped the queue.
- **Area** also takes a list with commas: `US-OH, US-PA`.
- **The preparation does not look like a hang.** While there is nothing to count, the bar moves and the window shows how
  long the stage has been going.
- **WorldVegetation.bat** shows why the window cannot open, for example when PySide6 is not installed. Before, it closed
  without a word.

## v0.3.2 (2026-12-26)

- **Regions of large countries no longer wait on borders.** A build of a region such as `US-OH` seemed to hang at
  "Preparing: borders", because the border was looked up in the map data of the whole country. Now only the region's
  own border is downloaded. The old way remains for when the OpenStreetMap servers do not answer, and the window says
  so.
- **South of the equator.** Every tile there failed at once, because a name such as `-33+151` was taken for an option.
- **Tiles with no plants**, such as deserts, no longer fail the check.
- **Tiles without Global Scenery** are checked again at the next Build, in case it has been installed since. The log says
  why a tile is skipped.
- **A new X-Plane** that has never been started, and so has no `scenery_packs.ini`, no longer stops the build.
- **Whole large countries** get their list of tiles much faster.
- **Smaller fixes.** The bar returns to 0% after the map data is downloaded, and more than 61 worker processes no longer
  break the build on Windows.

## v0.3.1 (2026-12-25)

Thanks to **JetSet Designs** for reporting a build that seemed to hang at 0%.

- **Progress from the start.** The window names each stage of the preparation, then counts the cells from the first one.
  Before, it stayed at 0% until 200 cells were done.
- **No endless waits.** A canopy map download that receives nothing for a minute is dropped and tried again. If it keeps
  failing, the tile is marked as failed, and the next Build tries it again.
- **simHeaven X-WORLD** is still optional. If it is not installed, the log says so.
