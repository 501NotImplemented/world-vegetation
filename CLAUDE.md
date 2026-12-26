# World Vegetation

## Before every release

Always do this before a new version is released, and again if the code changes afterwards. Do not release, or hand over
a release link, until it is done.

1. **Tests:** `python -m pytest -q`. On a machine without a screen, set `QT_QPA_PLATFORM=offscreen`.
2. **Static analysis:** `ruff check --select F,E9,B,PLE --ignore B905 worldveg`, `mypy --ignore-missing-imports worldveg`
   and `vulture worldveg`. Look at every new message; Qt's event methods in `ui.py` are not dead code.
3. **Read the code for bugs,** all of `worldveg`, not only the latest changes: the linters missed every serious bug in
   v0.3.1. Think of the southern and western hemispheres, very large countries, tiles with no plants or no land, a
   missing simHeaven or `scenery_packs.ini`, lost connections, Windows limits, and a second run over earlier results.
4. **Reproduce each suspicion** before fixing it, and add a test that fails without the fix.
5. **Real run,** with the network not mocked:
   - the border of a region of a large country, in an empty data folder, takes seconds, not hours:
     `python -c "import tempfile; from worldveg import region; print(region.tiles(region.load('US-OH', tempfile.mkdtemp(), 'us')))"`
   - one tile is built and verified through the queue: `python -m worldveg.batch +46+023 --no-install`
     (country `RO`; needs X-Plane and DSFTool).
6. **Report** to the maintainer what was found, what was fixed, and which steps could not be run and why. A step that was
   not run is never reported as passed; ask the maintainer to run it before publishing.

Serious bugs are fixed before the release. `CHANGELOG.md` gets a section for the version.
