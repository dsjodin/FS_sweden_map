"""Klimatet (scripts/klimat.py): SMHI:s dygnsvärden blir värden per årstid, och environment.xml får våra
temperaturer, vikter, dimma och latitud, medan resten av filen är som i spelets.

Ingen nätanslutning: SMHI:s filer är påhittade i samma format, och spelets klimatfil är en liten fil i samma
uppbyggnad som spelets i FS25 (season > object > variation, season > fog > groundFog)."""
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import klimat  # noqa: E402

BASE_XML = """<?xml version="1.0" encoding="utf-8" standalone="no" ?>
<environment dayNightCycle="true" startHour="8">
    <latitude>40.6</latitude>
    <map filename="$data/maps/mapEU/data/infoLayer_environment.png" numChannels="2" />
    <weather>
        <season name="spring">
            <object typeName="SUN" class="WeatherObject" weight="18">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="14" maxTemperature="18">
                    <clouds presetId="SUNNY_BLUE_SKY" />
                    <rain presetId="DUST" />
                    <wind speed="4" cirrusSpeedFactor="0.80" />
                </variation>
                <variation weight="1" minHours="6" maxHours="12" minTemperature="12" maxTemperature="17">
                    <clouds presetId="SUNNY_LIGHT_CLOUDS_1" />
                </variation>
            </object>
            <object typeName="CLOUDY" class="WeatherObject" weight="18">
                <variation weight="1" minHours="5" maxHours="10" minTemperature="8" maxTemperature="16">
                    <clouds presetId="CLOUDY" />
                </variation>
            </object>
            <object typeName="RAIN" class="WeatherObject" weight="14">
                <variation weight="1" minHours="1" maxHours="3" minTemperature="6" maxTemperature="15">
                    <clouds presetId="RAIN_1" />
                    <rain presetId="RAIN_LIGHT" />
                </variation>
            </object>
            <object typeName="HAIL" class="WeatherObjectHail" weight="5">
                <variation weight="1" minHours="1" maxHours="3" minTemperature="6" maxTemperature="15">
                    <rain presetId="HAIL" />
                </variation>
            </object>
            <object typeName="TWISTER" class="WeatherObjectTwister" weight="1">
                <variation weight="1" minHours="3" maxHours="6" minTemperature="6" maxTemperature="13">
                    <twister metersPerHour="150" />
                </variation>
            </object>
            <fog>
                <groundFog>
                    <coverageEdge0 min="0.05" max="0.4" />
                    <groundLevelDensity min="0.05" max="0.25" />
                    <weatherTypes />
                </groundFog>
                <heightFog>
                    <groundLevelDensity min="0.05" max="0.2" />
                    <maxHeight min="420" max="600" />
                </heightFog>
            </fog>
        </season>
        <season name="summer">
            <object typeName="SUN" class="WeatherObject" weight="20">
                <variation weight="3" minHours="6" maxHours="12" minTemperature="24" maxTemperature="34" />
            </object>
            <object typeName="CLOUDY" class="WeatherObject" weight="16">
                <variation weight="1" minHours="5" maxHours="10" minTemperature="16" maxTemperature="25" />
            </object>
            <object typeName="RAIN" class="WeatherObject" weight="12">
                <variation weight="1" minHours="1" maxHours="3" minTemperature="13" maxTemperature="24" />
            </object>
            <fog>
                <groundFog>
                    <coverageEdge0 min="0.05" max="0.4" />
                    <groundLevelDensity min="0.01" max="0.05" />
                    <weatherTypes />
                </groundFog>
                <heightFog>
                    <groundLevelDensity min="0.05" max="0.2" />
                    <maxHeight min="420" max="600" />
                </heightFog>
            </fog>
        </season>
        <season name="autumn">
            <object typeName="SUN" class="WeatherObject" weight="8">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="13" maxTemperature="25" />
            </object>
            <object typeName="CLOUDY" class="WeatherObject" weight="10">
                <variation weight="1" minHours="5" maxHours="10" minTemperature="7" maxTemperature="20" />
            </object>
            <object typeName="RAIN" class="WeatherObject" weight="6">
                <variation weight="1" minHours="1" maxHours="3" minTemperature="5" maxTemperature="18">
                    <rain presetId="RAIN" />
                </variation>
            </object>
            <fog>
                <groundFog>
                    <coverageEdge0 min="0.05" max="0.4" />
                    <groundLevelDensity min="0.05" max="0.25" />
                    <weatherTypes />
                </groundFog>
                <heightFog>
                    <groundLevelDensity min="0.05" max="0.2" />
                    <maxHeight min="420" max="600" />
                </heightFog>
            </fog>
        </season>
        <season name="winter">
            <object typeName="SUN" class="WeatherObject" weight="4">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="-6" maxTemperature="10" />
            </object>
            <object typeName="CLOUDY" class="WeatherObject" weight="7">
                <variation weight="1" minHours="5" maxHours="10" minTemperature="-9" maxTemperature="5" />
            </object>
            <object typeName="SNOW" class="WeatherObject" weight="5">
                <variation weight="1" minHours="4" maxHours="8" minTemperature="-8" maxTemperature="5">
                    <rain presetId="SNOW" />
                </variation>
                <variation weight="1" minHours="1" maxHours="3" minTemperature="-11" maxTemperature="2">
                    <rain presetId="SNOW_WINDY" />
                </variation>
            </object>
            <fog>
                <groundFog>
                    <coverageEdge0 min="0.05" max="0.4" />
                    <groundLevelDensity min="0.01" max="0.05" />
                    <weatherTypes />
                </groundFog>
                <heightFog>
                    <groundLevelDensity min="0.05" max="0.2" />
                    <maxHeight min="420" max="600" />
                </heightFog>
            </fog>
        </season>
    </weather>
</environment>
"""
HEAD = """Stationsnamn;Stationsnummer;Stationsnät;Mäthöjd (meter över marken)
Teststation;1;SMHIs stationsnät;2.0

Parameternamn;Beskrivning;Enhet
Lufttemperatur;min, 1 gång per dygn;celsius

Från Datum Tid (UTC);Till Datum Tid (UTC);Representativt dygn;{name};Kvalitet;;Tidsutsnitt:
"""


def csv(name, values):
    """SMHI:s CSV för en dygnsparameter: values är {"ÅÅÅÅ-MM-DD": värde}."""
    return (HEAD.format(name=name) + "".join(f"x;y;{d};{v};G;;\n" for d, v in values.items())).encode("utf-8")


def days(years=range(1991, 2021)):
    for y in years:
        for m in range(1, 13):
            for d in range(1, 29):
                yield f"{y}-{m:02d}-{d:02d}", m, d


def climate():
    """Påhittat klimat: vintern -10..0 °C, sommaren 10..25 °C, vår och höst 0..12 °C. Nederbörd var fjärde
    dag (vintern: snö, kallt), annars torrt."""
    rng = {12: (-10, 0), 1: (-10, 0), 2: (-10, 0), 6: (10, 25), 7: (10, 25), 8: (10, 25)}
    lo, hi, rain = {}, {}, {}
    for date, m, d in days():
        a, b = rng.get(m, (0, 12))
        lo[date], hi[date] = a + (d % 5), b - (d % 5)
        rain[date] = 5.0 if d % 4 == 0 else 0.0
    return lo, hi, rain


def fake_fetch(lo, hi, rain):
    stations = {"station": [{"id": "1", "name": "Teststation", "latitude": 59.2, "longitude": 15.0, "active": True,
                             "from": 0},
                            {"id": "2", "name": "Långt bort", "latitude": 65.0, "longitude": 20.0, "active": True,
                             "from": 0}]}
    files = {"stationer_19.json": json.dumps(stations).encode(), "stationer_20.json": json.dumps(stations).encode(),
             "stationer_5.json": json.dumps(stations).encode(),
             "19_1.csv": csv("Lufttemperatur", lo), "20_1.csv": csv("Lufttemperatur", hi),
             "5_1.csv": csv("Nederbördsmängd", rain)}
    return lambda name, url, max_age=None: files[name]


def test_smhi_csv_och_varden_per_arstid():
    lo, hi, rain = climate()
    assert klimat.parse_daily(csv("Lufttemperatur", {"1995-01-02": -3.5}).decode()) == {"1995-01-02": -3.5}
    n = klimat.normals(lo, hi, rain)
    assert n["ar"] == [1991, 2020]
    w, s = n["arstider"]["vinter"], n["arstider"]["sommar"]
    assert -10 <= w["tmin"] < -8 and -2 < w["tmax"] <= 0, w
    assert 10 <= s["tmin"] < 12 and 23 < s["tmax"] <= 25, s
    assert w["sno"] == 0.25 and w["regn"] == 0 and w["torrt"] == 0.75       # kallt: snö
    assert s["regn"] == 0.25 and s["sno"] == 0


def test_normalperioden_eller_de_senaste_30_aren():
    lo = {d: 0.0 for d, _, _ in days(range(2012, 2026))}
    assert klimat._period(lo) == (2012, 2025)                              # bara 9 år i 1991-2020: alla
    assert klimat._period({d: 0.0 for d, _, _ in days(range(1980, 2026))}) == (1991, 2020)


def test_vikter_delar_torra_dagar_som_baskartan():
    n = {"arstider": {"var": {"torrt": 0.6, "regn": 0.4, "sno": 0.0}}}
    base = {"arstider": {"var": {"vikter": {"SUN": 3, "CLOUDY": 1, "HAIL": 5, "TWISTER": 1}}}}
    # hagel 1 % på våren (inte baskartans andel), inga tromber, resten delas som SMHI:s dagar
    assert klimat.default_weights(n, base)["var"] == {"sol": 45, "moln": 15, "regn": 40, "sno": 0, "hagel": 1, "tromb": 0}
    assert klimat.default_weights(n)["var"]["sol"] == 24                    # utan baskarta: 40 % sol
    four = {"arstider": {k: {"torrt": 1.0, "regn": 0.0, "sno": 0.0} for k in klimat.SEASONS}}
    assert {k: w["hagel"] for k, w in klimat.default_weights(four).items()} == {"var": 1, "sommar": 1, "host": 0, "vinter": 0}


def build(values, latitude=59.27):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "environment.xml"
        f.write_text(BASE_XML, encoding="utf-8")
        text, notes = klimat.build_environment(f, values, latitude)
    root = ET.fromstring(text)
    return {s.get("name"): s for s in root.iter("season")}, root, notes


def objects(season):
    return {o.get("typeName"): o for o in season.findall("object")}


def temps(*objs):
    return [float(v.get(a)) for o in objs for v in o.findall("variation") for a in ("minTemperature", "maxTemperature")]


def test_environment_far_vara_varden_och_resten_ar_kvar():
    W = {"sol": 30, "moln": 40, "regn": 25, "sno": 0, "hagel": 1, "tromb": 0}
    seasons, root, notes = build({"var": {"tmin": -5.0, "tmax": 20.0, **W, "sno": 4, "dimma": 2.0},
                                  "sommar": {"tmin": 8.0, "tmax": 26.0, **W, "dimma": 0},
                                  "vinter": {"tmin": -14.0, "tmax": 6.0, **W, "hagel": 0, "sno": 20}})
    assert root.find("latitude").text == "59.27"
    assert root.find("map").get("filename") == "$data/maps/mapEU/data/infoLayer_environment.png"
    spring = objects(seasons["spring"])
    # temperaturerna: vårens eget spann 6..18 blir -5..20, och ordningen mellan variationerna finns kvar
    own = temps(*(spring[t] for t in ("SUN", "CLOUDY", "RAIN", "HAIL", "TWISTER")))
    assert min(own) == -5 and max(own) == 20
    sun = spring["SUN"].find("variation")
    assert float(sun.get("maxTemperature")) == 20 and float(sun.get("minTemperature")) == round(-5 + 8 * 25 / 12, 1)
    # vikterna: våra procent, hagel 1, tromber 0 (finns kvar men kommer aldrig)
    assert [spring[t].get("weight") for t in ("SUN", "CLOUDY", "RAIN", "HAIL", "TWISTER")] == ["30", "40", "25", "1", "0"]
    # snö på våren finns inte: kopieras från vintern, högst 2 °C, och ändrar inte vårens spann
    snow = temps(spring["SNOW"])
    assert spring["SNOW"].get("weight") == "4" and min(snow) == -5 and max(snow) == 2
    # resten är som i baskartan
    assert sun.find("clouds").get("presetId") == "SUNNY_BLUE_SKY" and sun.find("wind").get("cirrusSpeedFactor") == "0.80"
    assert spring["TWISTER"].find("variation/twister").get("metersPerHour") == "150"
    # regn på vintern finns inte: kopieras, lägst 1 °C, och hagel/tromb med vikt 0 kopieras inte
    winter = objects(seasons["winter"])
    assert set(winter) == {"SUN", "CLOUDY", "SNOW", "RAIN"}
    rain = temps(winter["RAIN"])
    assert winter["RAIN"].get("weight") == "25" and min(rain) == 1 and max(rain) == 6
    own = temps(winter["SUN"], winter["CLOUDY"], winter["SNOW"])
    assert min(own) == -14 and max(own) == 6
    # hösten fick inga värden och är orörd
    assert objects(seasons["autumn"])["SUN"].get("weight") == "8"
    assert not notes, notes


def test_dimman_far_tathet_och_finns_kvar():
    seasons, _, notes = build({"var": {"dimma": 2.0}, "sommar": {"dimma": 0}, "host": {"dimma": 5}})
    dens = lambda k: [(e.get("min"), e.get("max")) for e in seasons[k].findall("fog/*/groundLevelDensity")]
    assert dens("spring") == [("0.1", "0.5"), ("0.1", "0.4")]              # dubbelt
    assert dens("summer") == [("0", "0"), ("0", "0")]                      # ingen dimma, men delarna finns kvar
    assert seasons["summer"].find("fog/groundFog/coverageEdge0").get("max") == "0.4"
    assert dens("autumn") == [("0.25", "1"), ("0.25", "1")]                # högst 1
    assert dens("winter") == [("0.01", "0.05"), ("0.05", "0.2")]           # orörd
    assert not notes
    # hur ofta: markdimmans min som andel av max, höjddimman orörd
    seasons, _, _ = build({"var": {"dimma": 2.0, "dimma_ofta": 0.6}, "vinter": {"dimma_ofta": 0}})
    assert dens("spring") == [("0.3", "0.5"), ("0.1", "0.4")]
    assert dens("winter") == [("0", "0.05"), ("0.05", "0.2")]


def test_tom_klimatfil_ger_smhi_och_bygget_skriver_filen():
    lo, hi, rain = climate()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        game = tmp / "spel"
        (game / "data/maps/mapEU/config").mkdir(parents=True)
        (game / "data/maps/mapEU/config/environment.xml").write_text(BASE_XML, encoding="utf-8")
        project = NS(dir=tmp / "maps" / "x", config={"center": {"lat": 59.2, "lon": 15.0}})
        project.dir.mkdir(parents=True)
        mod, maps = tmp / "mod", tmp / "mod" / "maps"
        maps.mkdir(parents=True)
        (maps / "map.xml").write_text('<map>\n    <environment filename="$data/maps/mapUS/config/environment.xml" />\n</map>\n')
        saved = klimat.GAME
        klimat.GAME = game
        try:
            fetch = fake_fetch(lo, hi, rain)
            r = klimat.resolve(project, fetch)
            assert r["station"]["id"] == 1 and r["bas"] == "mapEU" and r["latitud"] == 59.2
            assert r["varden"]["vinter"]["tmin"] == r["smhi"]["arstider"]["vinter"]["tmin"]
            # en ändring i editorn ligger ovanpå SMHI:s värden, bara för den årstiden
            (project.dir / "klimat.json").write_text(json.dumps({"arstider": {"vinter": {"tmax": 2}}, "latitud": 60}))
            r = klimat.resolve(project, fetch)
            assert r["varden"]["vinter"]["tmax"] == 2 and r["varden"]["sommar"] == {**r["standard"]["sommar"]}
            assert klimat.write(project, mod, maps, fetch) == "maps/config/environment.xml"
        finally:
            klimat.GAME = saved
        assert 'filename="maps/config/environment.xml"' in (maps / "map.xml").read_text()
        env = ET.parse(maps / "config" / "environment.xml").getroot()
        assert env.find("latitude").text == "60"
        winter = [float(v.get("maxTemperature")) for v in env.iter("variation")
                  if v in {x for s in env.iter("season") if s.get("name") == "winter" for x in s.iter("variation")}]
        assert max(winter) == 2


def test_utan_spelets_klimatfil_behaller_kartan_mapUS():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        project = NS(dir=tmp / "maps" / "x", config={"center": {"lat": 59.2, "lon": 15.0}})
        saved = klimat.GAME
        klimat.GAME = tmp / "tomt"
        try:
            assert klimat.write(project, tmp, tmp, fetch=lambda *a: (_ for _ in ()).throw(AssertionError("SMHI"))) is None
        finally:
            klimat.GAME = saved


def test_clean_tar_bort_okant():
    assert klimat.clean({"bas": "mapXX", "station": "1", "arstider": {"var": {"tmin": 1, "x": 2}, "jul": {"tmin": 1}},
                         "latitud": 59}) == {"arstider": {"var": {"tmin": 1.0}}, "latitud": 59.0}


def test_sammanfattning_av_spelets_fil():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "environment.xml"
        f.write_text(BASE_XML, encoding="utf-8")
        s = klimat.summary(f)
        assert s["latitud"] == 40.6
        assert s["arstider"]["var"] == {"vikter": {"SUN": 18, "CLOUDY": 18, "RAIN": 14, "HAIL": 5, "TWISTER": 1},
                                        "tmin": 6, "tmax": 18, "dimma": 0.25,
                                        "dimma_min": 0.05}
        assert s["arstider"]["vinter"]["dimma"] == 0.05
        assert "latitud: <latitude> text = 40.6" in klimat.info(f)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
