# Changelog

Notes for v0.3.0 and earlier are in the [releases](https://github.com/501NotImplemented/world-vegetation/releases).

## Unreleased

- **Trees on buildings between about 33° north and 33° south.** There the margin around buildings was rounded down to one
  pixel of the canopy map, so a few trees could stand on a wall, and the check then refused the whole tile. The margin
  is now always rounded up. Tiles that failed for this are built again at the next Build.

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
