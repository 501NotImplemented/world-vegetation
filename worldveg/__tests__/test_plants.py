import re

import numpy as np
import pytest

from worldveg import config, plants


def test_model_fits_height():
    h = np.linspace(3, 28, 400)
    k = plants.choose(h, np.random.default_rng(0).random(400))
    lim = list(plants.TREES.values())
    for hh, i in zip(h, k):
        if i < 0:
            assert hh < 4.5 or hh > 26
        else:
            assert lim[i][0] <= hh <= lim[i][1]


def test_no_giant_becomes_a_shrub():
    assert (plants.choose([27, 28], [0.1, 0.9]) >= 0).all()


def test_all_models_exist_in_xplane():
    root = config.load().xplane
    if not root:
        pytest.skip("X-Plane is not configured")
    text = open(f"{root}/Resources/default scenery/1200 forests/library.txt", encoding="utf-8").read()
    have = set(re.findall(r"lib/vegetation/\S+\.for", text))
    assert {*plants.NAMES, plants.YOUNG, plants.SHRUB, plants.FOREST} <= have
