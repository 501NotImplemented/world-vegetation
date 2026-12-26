# Changelog

Notes for v0.3.0 and earlier are in the [releases](https://github.com/501NotImplemented/world-vegetation/releases).

## v0.3.2 (2026-12-26)

- **Regions of large countries no longer wait on borders.** A build of a region such as `US-OH` seemed to hang at
  "Preparing: borders", because the border was looked up in the map data of the whole country. Now only the region's
  own border is downloaded. The old way remains for when the OpenStreetMap servers do not answer, and the window says
  so.

## v0.3.1 (2026-12-25)

Thanks to **JetSet Designs** for reporting a build that seemed to hang at 0%.

- **Progress from the start.** The window names each stage of the preparation, then counts the cells from the first one.
  Before, it stayed at 0% until 200 cells were done.
- **No endless waits.** A canopy map download that receives nothing for a minute is dropped and tried again. If it keeps
  failing, the tile is marked as failed, and the next Build tries it again.
- **simHeaven X-WORLD** is still optional. If it is not installed, the log says so.
