import http.client
import io
import zipfile

import numpy as np
import pytest
from affine import Affine
from shapely.geometry import box

from worldveg import biome, build, plants
from worldveg.geo import to_px

TEMPERATE = plants.stand("temperate", plants.UNKNOWN)


def grid(values, west, north, step):
    return biome.Grid(np.array(values, np.uint8), Affine(step, 0, west, 0, -step, north))


def world(leaf, climate, west=23, north=47):
    """Both maps cover one degree."""
    return biome.Biomes(grid(climate, west, north, 1 / len(climate)), grid(leaf, west, north, 1 / len(leaf)))


@pytest.mark.parametrize("code, zone", [(1, "very_hot"), (4, "hot_dry"), (8, "warm_dry"), (9, "temperate"), (15, "temperate"),
                                        (26, "temperate"), (27, "cold"), (29, "cold_low"), (30, "cold_low")])
def test_climate_gives_zone(code, zone):
    assert world([[4]], [[code]]).at([23.5], [46.5]).tolist() == [plants.stand(zone, plants.BROAD)]


@pytest.mark.parametrize("west, north", [(23, 47), (151, -33), (-61, -3), (-180, 65), (179, -16)])
def test_north_is_up_and_west_is_left_everywhere(west, north):
    w = world([[1, 4], [5, 2]], [[15]], west, north)
    lon, lat = np.array([.25, .75, .25, .75]) + west, north - np.array([.25, .25, .75, .75])
    assert (w.at(lon, lat) % 4).tolist() == [plants.CONIFER, plants.BROAD, plants.MIXED, plants.BROAD]


def test_larch_counts_as_conifer():
    assert world([[3]], [[27]]).at([23.5], [46.5]).tolist() == [plants.stand("cold", plants.CONIFER)]


def test_without_data_temperate_stays():
    assert world([[0]], [[0]]).at([23.5], [46.5]).tolist() == [TEMPERATE]
    assert world([[255]], [[99]]).at([23.5, 200, 23.5], [46.5, 46.5, -89]).tolist() == [TEMPERATE] * 3


def test_small_gaps_take_the_nearest_value_and_large_ones_do_not():
    leaf = np.zeros((1000, 1000), np.uint8)
    leaf[:, 0] = 1
    g = biome.fill(grid(leaf, 23, 47, 0.001), 2)
    assert g.at([23.01], [46.5]).tolist() == [1] and g.at([23.5], [46.5]).tolist() == [0]


def test_forest_takes_the_majority_and_an_even_one_is_mixed():
    leaf = np.full((100, 100), 4)
    leaf[:, :50] = 1
    w = world(leaf, [[27]])

    def of(west, east):
        (x0, x1), (y0, y1) = to_px([west, east], [46.51, 46.5])
        return w.of_polygon(box(x0, y0, x1, y1))
    assert of(23.48, 23.505) == plants.stand("cold", plants.CONIFER)
    assert of(23.49, 23.51) == plants.stand("cold", plants.MIXED)
    x, y = to_px(23.2, 46.5)
    assert w.of_polygon(box(x, y, x + 3, y + 3)) == plants.stand("cold", plants.CONIFER)      # smaller than the sampling step


def test_build_uses_models_of_the_biome():
    x, y = to_px(23.5, 46.5)
    forest = box(x, y, x + 200, y + 200)
    trees = np.column_stack([np.full(500, x), np.full(500, y), np.linspace(3, 28, 500)])

    def names(w):
        return {p.name for p in build.to_polygons([forest], trees, trees[:0], 2048, biomes=w)}
    spruce = names(world([[1]], [[27]]))
    assert plants.ROOT + "forests/conifers/cold.for" in spruce
    assert all("conifer" in n for n in spruce)
    jungle = names(world([[2]], [[1]]))
    assert plants.ROOT + "forests/broadleaves/very_hot.for" in jungle and not any("oak" in n or "spruce" in n for n in jungle)
    assert names(None) == names(world([[0]], [[0]]))
    assert plants.FOREST in names(None)


def archive():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("other.tif", np.random.default_rng(0).bytes(3_000_000))
        z.writestr("wanted.tif", b"climate" * 1000)
    return b.getvalue()


def test_one_file_is_taken_from_the_archive_without_the_rest(monkeypatch):
    data, got = archive(), []

    def part(url, start, end):
        got.append(end - start)
        return data[start:end], len(data)
    monkeypatch.setattr(biome, "_part", part)
    assert biome.from_zip("u", "wanted.tif") == b"climate" * 1000
    assert sum(got) < len(data) / 2


def test_lost_connection_leaves_no_broken_file(tmp_path, monkeypatch):
    """The tile fails and the next build tries again, instead of a finished tile with the wrong trees."""
    def lost(*a):
        raise OSError("no connection")
    monkeypatch.setattr(biome, "_part", lost)
    monkeypatch.setattr(biome.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="climate map"):
        biome.load(46, 23, tmp_path)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_connection_cut_in_the_middle_is_tried_again(monkeypatch):
    calls = []

    def part(url, start, end):
        calls.append(url)
        if len(calls) == 1:
            raise http.client.IncompleteRead(b"0123", 6)          # not an OSError
        return b"0123456789", 100
    monkeypatch.setattr(biome, "_part", part)
    monkeypatch.setattr(biome.time, "sleep", lambda s: None)
    assert biome._retry("x", 0, 10) == (b"0123456789", 100)
