import json

import pytest

from worldveg import __main__, batch, config, countries, osm

KNOWN = {"UA": ("Ukraine", "ukraine", "u"), "RO": ("Romania", "romania", "u"), "CZ": ("Czech Republic", "czech-republic", "u")}


@pytest.fixture(autouse=True)
def index(monkeypatch):
    monkeypatch.setattr(countries, "load", lambda: KNOWN)


def settings(tmp_path, **kw):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(dict(data=str(tmp_path), **kw)))
    return config.load(path)


def test_each_country_gets_its_own_package_and_log(tmp_path):
    s = settings(tmp_path, country="cz")
    assert (s.extract, s.package_name, s.batch_log.name) == ("czech-republic", "Czech_Republic_Vegetation", "batch_CZ.jsonl")
    assert settings(tmp_path, country="CZ", package="Mine").package_name == "Mine"


def test_unknown_or_missing_country_is_refused(tmp_path, capsys):
    with pytest.raises(ValueError, match="XX"):
        settings(tmp_path, country="XX").extract
    settings(tmp_path)
    for main, args in ((__main__.main, ["build", "--tile", "+49+024"]), (batch.main, [])):
        with pytest.raises(SystemExit):
            main([*args, "--settings", str(tmp_path / "s.json")])
        assert 'set "country"' in capsys.readouterr().err


def test_region_of_another_country_is_refused(tmp_path, capsys):
    settings(tmp_path, country="RO")
    for main, args in ((__main__.main, ["build", "--region", "UA-46"]), (batch.main, ["UA-46"])):
        with pytest.raises(SystemExit):
            main([*args, "--settings", str(tmp_path / "s.json")])
        assert "UA-46" in capsys.readouterr().err


def test_newest_extract_of_the_right_country_is_used(tmp_path):
    for name in ("ukraine-261218", "ukraine-261220", "romania-261218", "romania-latest", "romania-north-latest"):
        (tmp_path / f"{name}.osm.pbf").touch()
    assert osm.source(tmp_path, "romania").name == "romania-latest.osm.pbf"
    assert osm.source(tmp_path, "ukraine").name == "ukraine-261220.osm.pbf"
    with pytest.raises(FileNotFoundError, match="poland"):
        osm.source(tmp_path, "poland")


def test_index_gives_one_extract_per_country():
    entry = lambda i, codes, **u: {"properties": {"id": i, "name": i.title(), "iso3166-1:alpha2": codes, "urls": u}}
    d = countries.parse({"features": [entry("malaysia-singapore-brunei", ["MY", "SG"], pbf="m"), entry("polynesie-francaise", ["PF"], pbf="p"),
                                      entry("ile-de-clipperton", ["PF"], pbf="c"), {"properties": {"id": "alps", "urls": {}}}]})
    assert d["MY"] == d["SG"] == ("Malaysia-Singapore-Brunei", "malaysia-singapore-brunei", "m") and d["PF"][2] == "p" and len(d) == 3


def test_tiles_built_without_installing_are_installed_later(tmp_path, monkeypatch):
    s = settings(tmp_path, country="RO", xplane=str(tmp_path / "xp"))
    src = tmp_path / "packages/Romania_Vegetation" / batch.dsf.tile_path(-46, 23)
    src.parent.mkdir(parents=True)
    src.touch()
    (tmp_path / "packages/Romania_Vegetation/SOURCES.txt").touch()
    calls = []
    monkeypatch.setattr(batch, "step", lambda c, t, f=None: (calls.append(c) or True, ""))
    monkeypatch.setattr(batch.scenery, "no_land", lambda *a: None)
    target = s.custom_scenery / "Romania_Vegetation" / batch.dsf.tile_path(-46, 23)
    batch.run(s, ["-46+023"], installing=False)
    assert calls == ["build", "verify"] and not target.exists()
    batch.run(s, ["-46+023"], installing=False)
    batch.run(s, ["-46+023"])
    assert len(calls) == 2 and target.exists()
