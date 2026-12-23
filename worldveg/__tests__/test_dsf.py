import shutil

import pytest

from worldveg import config, dsf

TREES = dsf.Polygon("lib/a.for", 767, [[(24.1, 49.2, 12), (24.2, 49.3, 7)]])
WOOD = dsf.Polygon("lib/b.for", 255, [[(24.1, 49.1), (24.2, 49.1), (24.2, 49.2)],
                                     [(24.15, 49.12), (24.18, 49.15), (24.18, 49.12)]])


def test_text_parses_back():
    d = dsf.parse(dsf.text(49, 24, [TREES, WOOD]).splitlines())
    assert [(p.name, p.param, p.fill, p.rings) for p in d.polygons] == [
        ("lib/a.for", 767, dsf.POINT, TREES.rings), ("lib/b.for", 255, dsf.AREA, WOOD.rings)]


def test_never_writes_exclusions():
    assert "exclude" not in dsf.text(49, 24, [TREES])


@pytest.mark.parametrize("lat,lon,path", [(49, 24, "+40+020/+49+024.dsf"), (50, 30, "+50+030/+50+030.dsf"),
                                          (-1, -1, "-10-010/-01-001.dsf")])
def test_tile_path(lat, lon, path):
    assert dsf.tile_path(lat, lon).as_posix() == "Earth nav data/" + path


def test_objects_use_last_column_as_heading():
    d = dsf.parse(["OBJECT_DEF objects/a b.obj", "OBJECT 0 24.1 49.1 90", "OBJECT_AGL 0 24.1 49.1 5 45"])
    assert d.objects == [("objects/a b.obj", 24.1, 49.1, 90), ("objects/a b.obj", 24.1, 49.1, 45)]


def test_dsftool_roundtrip_keeps_heights(tmp_path):
    tool = config.load().dsftool
    if not tool or not shutil.which(tool):
        pytest.skip("DSFTool is not configured")
    p = tmp_path / "pack" / dsf.tile_path(49, 24)
    dsf.write(p, 49, 24, [TREES, WOOD], tool)
    d = dsf.read(p, tool, tmp_path)
    assert not d.exclusions
    by = {q.name: q for q in d.polygons}
    assert [pt[2] for pt in by["lib/a.for"].rings[0]] == [12, 7]
    assert by["lib/a.for"].param == 767 and len(by["lib/b.for"].rings) == 2
