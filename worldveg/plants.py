"""X-Plane's default plants: picks models by climate, leaf type and height. Height limits come from X-Plane 12's .for files.

A stand is one number, climate zone and leaf type together: see stand()."""
import numpy as np

ROOT = "lib/vegetation/"
LIB = ROOT + "trees/"
SHRUB = LIB + "deciduous/shrubs_small.for"
YOUNG = LIB + "deciduous/shrubs_medium.for"
YOUNG_PINE = LIB + "coniferous/shrubs_pines.for"
YOUNG_MAX = 4.5                 # m; below this a tree that no model fits is a young one

ZONES = ("cold_low", "cold", "temperate", "warm", "warm_dry", "hot", "hot_dry", "very_hot", "very_hot_dry")     # as in X-Plane
UNKNOWN, CONIFER, BROAD, MIXED = range(4)

# model: (min height, max height, weight, species)
TREES = {
    "deciduous/maple_small": (4.5, 8, 3, "maple"), "deciduous/black_locust_small": (4.5, 7, 3, "locust"),
    "deciduous/oak_medium": (8, 12, 3, "oak"), "deciduous/maple_medium": (8, 12, 3, "maple"),
    "deciduous/birch_medium": (7, 11, 1.5, "birch"), "deciduous/elm_medium": (9, 12, 2, "elm"),
    "deciduous/aspen_medium": (8, 11, 1, "aspen"), "deciduous/black_locust_medium": (8.5, 14, 3, "locust"),
    "deciduous/oak_big": (12, 18, 3, "oak"), "deciduous/maple_big": (11, 18, 3, "maple"),
    "deciduous/birch_big": (9.5, 15, 1.5, "birch"), "deciduous/elm_big": (12, 18, 2, "elm"),
    "deciduous/aspen_big": (14.5, 21, 1.5, "aspen"), "deciduous/black_locust_big": (15, 21, 2, "locust"),
    "deciduous/oak_tall": (17, 26, 3, "oak"), "deciduous/birch_tall": (15, 22, 1.5, "birch"),
    "deciduous/elm_tall": (17.5, 25, 2, "elm"), "deciduous/aspen_tall": (19, 32, 1.5, "aspen"),
    "deciduous/red_oak_medium": (7, 12, 3, "red_oak"), "deciduous/red_oak_big": (11, 19, 3, "red_oak"),
    "deciduous/red_oak_tall": (17, 24, 3, "red_oak"),
    "coniferous/spruce_small": (5, 8, 3, "spruce"), "coniferous/spruce_medium": (10, 15, 3, "spruce"),
    "coniferous/spruce_big": (18, 24, 3, "spruce"), "coniferous/spruce_tall": (21.5, 32, 3, "spruce"),
    "coniferous/fir_small": (5, 8, 3, "fir"), "coniferous/fir_medium": (10, 16, 3, "fir"),
    "coniferous/fir_big": (18, 24, 3, "fir"), "coniferous/fir_tall": (22.5, 32, 3, "fir"),
    "coniferous/pine_medium": (9, 12, 3, "pine"), "coniferous/pine_big": (12, 18, 3, "pine"),
    "coniferous/pine_tall": (20, 28, 3, "pine"),
    "evergreen/cypress1_medium": (5, 7, 3, "cypress"), "evergreen/cypress1_big": (9, 13, 3, "cypress"),
    "evergreen/cypress2_medium": (5, 7, 3, "cypress"), "evergreen/cypress2_big": (8, 11, 3, "cypress"),
    "evergreen/kapok_tree_medium": (8, 12, 3, "kapok"), "evergreen/kapok_tree_thin": (14.5, 24, 3, "kapok"),
    "evergreen/kapok_tree_big": (25, 36, 3, "kapok"),
    "evergreen/brazil_nut_medium": (8, 12, 3, "brazil_nut"), "evergreen/brazil_nut_big": (12.5, 20, 3, "brazil_nut"),
    "evergreen/brazil_nut_thin": (15.5, 24, 1.5, "brazil_nut"), "evergreen/brazil_nut_tall": (19, 32, 3, "brazil_nut"),
    "evergreen/banana_plant": (4.5, 8.5, 1.5, "banana"),
    "palm/coconut_palm_small": (5, 8, 3, "coconut"), "palm/coconut_palm_medium": (10, 15, 3, "coconut"),
    "palm/coconut_palm_big": (21.5, 28, 3, "coconut"),
    "palm/date_palm_medium": (10, 16, 3, "date"), "palm/date_palm_big": (15, 23, 3, "date"),
    "palm/mexican_palm_medium": (6, 9, 3, "fan_palm"), "palm/mexican_palm_big": (12, 16, 3, "fan_palm"),
    "palm/mexican_palm_tall": (24, 29, 3, "fan_palm"),
}
NAMES = [LIB + n + ".for" for n in TREES]
MODELS = [*NAMES, YOUNG, YOUNG_PINE]

# share of each species among single trees; close to what X-Plane's forest of the same zone is made of
_TEMPERATE = dict(maple=1, locust=1, oak=1, birch=1, elm=1, aspen=1)
_BROAD = {
    "cold_low": dict(birch=3, aspen=3, elm=.5, maple=.3), "cold": dict(birch=3, aspen=3, elm=1, oak=.3, maple=.3),
    "temperate": _TEMPERATE,
    "warm": dict(locust=1, elm=1.5, oak=1, red_oak=1, maple=.5), "warm_dry": dict(oak=1.5, maple=.7, elm=.7, locust=.5),
    "hot": dict(kapok=2, brazil_nut=1, fan_palm=.7, date=.3, elm=.7, locust=.7),
    "hot_dry": dict(kapok=1, brazil_nut=.7, fan_palm=.7, date=.8, locust=1),
    "very_hot": dict(kapok=2, brazil_nut=2, coconut=.4, fan_palm=.2, banana=.5, locust=.7),
    "very_hot_dry": dict(kapok=2, brazil_nut=1, coconut=.3, fan_palm=.5, date=.3, locust=1),
}
_CONIFER = {
    "cold_low": dict(spruce=1, fir=1, pine=.3), "cold": dict(spruce=1, fir=1, pine=.4),
    "temperate": dict(spruce=1, fir=.8, pine=1), "warm": dict(pine=1, fir=.1, spruce=.05),
    "warm_dry": dict(pine=1, cypress=.3), "hot": dict(pine=1, cypress=.2), "hot_dry": dict(pine=1, cypress=.3),
    "very_hot": dict(pine=1, cypress=.2), "very_hot_dry": dict(pine=1, cypress=.2),
}
# leaf type to assume where the map does not know it: (forests, single trees)
_ASSUME = {"cold_low": (MIXED, MIXED), "cold": (MIXED, MIXED), "warm_dry": (MIXED, MIXED), "hot": (BROAD, BROAD),
           "hot_dry": (BROAD, BROAD), "very_hot": (BROAD, BROAD), "very_hot_dry": (BROAD, BROAD)}


def stand(zone, leaf):
    return ZONES.index(zone) * 4 + leaf


DEFAULT = stand("temperate", UNKNOWN)


def _leaf(s, single):
    return s % 4 or _ASSUME.get(ZONES[s // 4], (MIXED, BROAD))[single]


def forest(s):
    """The forest model of a stand."""
    zone, leaf = ZONES[s // 4], _leaf(s, False)
    if leaf == CONIFER:                    # X-Plane has no conifer forests of these zones
        zone = {"hot": "warm", "very_hot": "warm", "very_hot_dry": "hot_dry"}.get(zone, zone)
    return f"{ROOT}forests/{('conifers', 'broadleaves', 'mixed')[leaf - 1]}/{zone}.for"


FOREST = forest(DEFAULT)
ALL = {*MODELS, SHRUB, *(forest(s) for s in range(len(ZONES) * 4))}
_LOW, _HIGH, _WEIGHT = np.array([m[:3] for m in TREES.values()], float).T


def _weights(s):
    zone, leaf = ZONES[s // 4], _leaf(s, True)
    share = lambda species: _WEIGHT * [species.get(m[3], 0) for m in TREES.values()]
    broad, conifer = share(_BROAD[zone]), share(_CONIFER[zone])
    if leaf == MIXED:
        return broad / broad.sum() + conifer / conifer.sum()
    return conifer if leaf == CONIFER else broad


def _choose(h, rnd, weights):
    use = np.nonzero(weights)[0]
    off = np.maximum(np.maximum(_LOW[use] - h[:, None], h[:, None] - _HIGH[use]), 0)      # m outside the limits
    best = off.min(axis=1)
    cum = np.cumsum((off == best[:, None]) * weights[use], axis=1)
    pick = (cum <= (rnd * cum[:, -1])[:, None]).sum(axis=1)
    return np.where((best > 0) & (h < YOUNG_MAX), -1, use[np.minimum(pick, len(use) - 1)])


def choose(heights, rnd, stands=None, chunk=200_000):
    """Index in NAMES for each tree; -1 means a young tree. rnd: 0..1. Where no model fits, the closest one."""
    h, rnd = np.asarray(heights, float), np.asarray(rnd, float)
    stands = np.full(len(h), DEFAULT) if stands is None else np.asarray(stands)
    out = np.empty(len(h), np.int64)
    for s in np.unique(stands):
        w, mine = _weights(int(s)), np.nonzero(stands == s)[0]
        for i in range(0, len(mine), chunk):           # a tile can have 20 million trees
            part = mine[i:i + chunk]
            out[part] = _choose(h[part], rnd[part], w)
    return out


def fit(heights, kind):
    """Heights within the limits of the chosen models; young trees keep theirs."""
    h, k = np.asarray(heights, float), np.asarray(kind)
    return np.where(k < 0, h, np.clip(h, _LOW[k], _HIGH[k]))


def young(stands):
    """Index in MODELS of the young tree of each stand."""
    pine = np.array([_leaf(s, True) == CONIFER for s in range(len(ZONES) * 4)])
    return len(NAMES) + pine[stands]
