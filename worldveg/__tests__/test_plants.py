import re

import numpy as np
import pytest

from worldveg import config, plants

STANDS = [plants.stand(z, leaf) for z in plants.ZONES for leaf in range(4)]
LIMITS = list(plants.TREES.values())


def test_model_fits_height():
    h = np.linspace(3, 28, 400)
    k = plants.choose(h, np.random.default_rng(0).random(400))
    for hh, i in zip(h, k):
        if i < 0:
            assert hh < 4.5 or hh > 26
        else:
            assert LIMITS[i][0] <= hh <= LIMITS[i][1]


def test_no_giant_becomes_a_shrub():
    assert (plants.choose([27, 28], [0.1, 0.9]) >= 0).all()


@pytest.mark.parametrize("stand", STANDS)
def test_every_stand_has_a_model_close_to_any_height(stand):
    h = np.linspace(3, 28, 400)
    k = plants.choose(h, np.random.default_rng(0).random(400), np.full(400, stand))
    assert (h[k < 0] < plants.YOUNG_MAX).all()
    lim = np.array([m[:2] for m in LIMITS])[k[k >= 0]]
    assert np.abs(np.clip(h[k >= 0], *lim.T) - h[k >= 0]).max() <= 2.5
    assert np.allclose(plants.fit(h, k)[k >= 0], np.clip(h[k >= 0], *lim.T))


def test_default_stand_is_the_temperate_one_without_leaf_type():
    h, rnd = np.linspace(3, 28, 400), np.random.default_rng(0).random(400)
    same = plants.choose(h, rnd, np.full(400, plants.stand("temperate", plants.UNKNOWN)))
    assert (plants.choose(h, rnd) == same).all()
    assert {plants.NAMES[i].split("/")[3] for i in same if i >= 0} == {"deciduous"}
    assert plants.forest(plants.stand("temperate", plants.UNKNOWN)) == plants.FOREST


def test_stands_do_not_disturb_each_other():
    h, rnd = np.full(9000, 20.0), np.random.default_rng(0).random(9000)
    s = np.resize([plants.stand("cold", plants.CONIFER), plants.stand("very_hot", plants.BROAD)], 9000)
    k = plants.choose(h, rnd, s)
    assert all(("coniferous" in plants.NAMES[i]) == (j % 2 == 0) for j, i in enumerate(k))


def _library():
    root = config.load().xplane
    if not root:
        pytest.skip("X-Plane is not configured")
    base = f"{root}/Resources/default scenery/1200 forests/"
    text = open(base + "library.txt", encoding="utf-8").read()
    return base, dict(re.findall(r"(lib/vegetation/\S+\.for)\s+(\S+)", text))


def test_all_models_exist_in_xplane():
    assert plants.ALL <= set(_library()[1])
    assert {plants.forest(s) for s in STANDS} <= plants.ALL


def test_height_limits_are_within_those_of_xplane():
    base, files = _library()
    for name, (low, high, *_) in zip(plants.NAMES, LIMITS):
        rows = [r.split() for r in open(base + files[name], encoding="utf-8", errors="replace") if re.match(r"\s*TREE2?\s", r)]
        assert low >= min(float(r[7]) for r in rows) - 0.6, name
        assert high <= max(float(r[8]) for r in rows) + 0.6, name
