from shapely.geometry import Point, Polygon

from worldveg import aptdat

BBOX = (24.0, 49.0, 25.0, 50.0)
LINES = """1 100 0 0 XTST Test
100 30 2 0 0 0 0 0 09 49.50000 24.500000 0 0 0 0 0 0 27 49.50000 24.510000 0 0 0 0 0 0
130 Boundary
111 49.49 24.49
111 49.49 24.52
112 49.51 24.52 49.512 24.53
113 49.51 24.49
110 1 0.25 0 Taxi
111 49.1 24.1
111 49.1 24.2
113 49.2 24.2
102 H1 49.700000 24.700000 0 20 20 1 0 0 0
102 H2 10.0 10.0 0 20 20 1 0 0 0
""".splitlines()


def test_boundary_runway_and_pad():
    rings = aptdat.parse(LINES, BBOX)
    assert len(rings) == 3                       # the taxiway and the far helipad do not count
    strip, border, pad = (Polygon(r) for r in rings)
    assert strip.contains(Point(24.505, 49.5003)) and not strip.contains(Point(24.505, 49.5005))
    assert border.contains(Point(24.5, 49.5))
    assert pad.contains(Point(24.7, 49.7))


def test_disabled_packs_are_skipped(tmp_path):
    cs = tmp_path / "Custom Scenery"
    cs.mkdir()
    (cs / "scenery_packs.ini").write_text("SCENERY\n\nSCENERY_PACK Custom Scenery/A B/\n"
                                          "SCENERY_PACK_DISABLED Custom Scenery/C/\nSCENERY_PACK *GLOBAL_AIRPORTS*\n")
    assert aptdat.enabled_packs(cs) == [cs / "A B"]


def test_x_plane_that_was_never_started_has_no_pack_list(tmp_path):
    (tmp_path / "Some Airport").mkdir()
    assert aptdat.enabled_packs(tmp_path) == [tmp_path / "Some Airport"]
