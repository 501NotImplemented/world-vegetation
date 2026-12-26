from types import SimpleNamespace

import pytest

from worldveg import dsf, plants, verify


@pytest.mark.parametrize("points", [[], [(24.1, 49.1, 5.0)]])
def test_tile_with_hardly_any_plants_passes(tmp_path, monkeypatch, points):
    """A desert or a sliver of land at the border may have none."""
    made = dsf.Dsf(polygons=[dsf.Polygon(plants.SHRUB, 767, [points])] if points else [])
    monkeypatch.setattr(verify.dsf, "read", lambda *a: made)
    monkeypatch.setattr(verify.scenery, "simheaven", lambda *a: ([], [], [(24.5, 49.5)]))
    monkeypatch.setattr(verify.scenery, "vfr_buildings", lambda *a: ([], []))
    monkeypatch.setattr(verify.osm, "load", lambda *a: ([], []))
    monkeypatch.setattr(verify.aptdat, "airport_rings", lambda *a: [])
    s = SimpleNamespace(dsftool="", data_dir=tmp_path, extract="x", xplane="")
    assert verify.verify(s, 49, 24, (24, 49, 25, 50), tmp_path) == 0
