from shapely.geometry import Point

from worldveg import osm

XML = """<?xml version="1.0"?><osm version="0.6">
<node id="1" lat="49.0" lon="24.0" version="1"/><node id="2" lat="49.0" lon="24.9" version="1"/>
<node id="3" lat="49.9" lon="24.9" version="1"/><node id="4" lat="49.9" lon="24.0" version="1"/>
<node id="5" lat="49.3" lon="24.3" version="1"/><node id="6" lat="49.3" lon="24.6" version="1"/>
<node id="7" lat="49.6" lon="24.6" version="1"/><node id="8" lat="49.6" lon="24.3" version="1"/>
<way id="10" version="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/></way>
<way id="11" version="1"><nd ref="3"/><nd ref="4"/><nd ref="1"/></way>
<way id="12" version="1"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="8"/><nd ref="5"/></way>
<way id="20" version="1"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="5"/><tag k="building" v="yes"/></way>
<way id="21" version="1"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="5"/><tag k="building" v="no"/></way>
<way id="22" version="1"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="5"/><tag k="natural" v="wood"/></way>
<way id="30" version="1"><nd ref="1"/><nd ref="3"/><tag k="highway" v="primary_link"/></way>
<way id="31" version="1"><nd ref="1"/><nd ref="3"/><tag k="highway" v="primary"/><tag k="tunnel" v="yes"/></way>
<way id="32" version="1"><nd ref="1"/><nd ref="3"/><tag k="railway" v="rail"/></way>
<way id="33" version="1"><nd ref="1"/><nd ref="3"/><tag k="railway" v="abandoned"/></way>
<way id="34" version="1"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="5"/><tag k="highway" v="service"/></way>
<relation id="40" version="1"><member type="way" ref="10" role="outer"/><member type="way" ref="11" role="outer"/>
<member type="way" ref="12" role="inner"/><tag k="type" v="multipolygon"/><tag k="natural" v="water"/></relation>
</osm>"""


def test_extract_keeps_only_what_blocks_trees(tmp_path, monkeypatch):
    (tmp_path / "ukraine-1.osm.pbf").write_text(XML, encoding="utf-8")      # the driver detects the format from the content
    polys, lines = osm.load((24, 49, 25, 50), tmp_path, "ukraine")
    assert sorted(k for k, _ in polys) == ["building", "water"]
    assert sorted(w for _, w in lines) == [2.5, 3.5, 6]
    rings = next(r for k, r in polys if k == "water")
    from shapely.geometry import Polygon
    lake = Polygon(rings[0], rings[1:])
    assert lake.contains(Point(24.1, 49.1)) and not lake.contains(Point(24.45, 49.45))
    assert osm.load((10, 10, 11, 11), tmp_path, "ukraine") == ([], [])


def test_broken_geometry_is_skipped(monkeypatch):
    import numpy as np
    import shapely
    good = shapely.to_wkb(Point(1, 1).buffer(1))
    bad = bytes.fromhex("01030000000100000002000000") + bytes(32)
    wkb = np.array([bad, good], object)
    monkeypatch.setattr(osm.pyogrio.raw, "read",
                        lambda *a, **k: ({"fields": ["building"]}, None, wkb, [np.array(["a", "b"], object)]))
    geoms, (names,) = osm._read("x", (0, 0, 1, 1), ["building"])
    assert len(geoms) == 1 and names.tolist() == ["b"]
