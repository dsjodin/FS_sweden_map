"""Klimatet (scripts/klimat.py): SMHI:s dygnsvärden blir värden per årstid, och environment.xml får våra
temperaturer, vikter, dimma och latitud, medan resten av filen är som i spelets.

Ingen nätanslutning: SMHI:s filer är påhittade i samma format, och spelets klimatfil är en liten fil i samma
uppbyggnad som spelets (season > object > variation)."""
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
<environment>
    <latitude>40.5</latitude>
    <weather>
        <season name="spring">
            <object typeName="SUN" class="WeatherObject" weight="4">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="8" maxTemperature="18">
                    <clouds presetId="SUNNY_BLUE_SKY" />
                    <wind angle="194" speed="8" cirrusSpeedFactor="0.80" />
                </variation>
            </object>
            <object typeName="CLOUDY" class="WeatherObject" weight="6">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="6" maxTemperature="14">
                    <clouds presetId="CLOUDY" />
                </variation>
            </object>
            <object typeName="RAIN" class="WeatherObjectRain" weight="5">
                <rain filename="$data/sky/rain.i3d" />
                <variation weight="1" minHours="3" maxHours="6" minTemperature="5" maxTemperature="12">
                    <clouds presetId="RAIN_1" />
                    <rain dropScale="1" />
                </variation>
            </object>
            <object typeName="TWISTER" class="WeatherObject" weight="5">
                <variation weight="1" minHours="1" maxHours="2" minTemperature="10" maxTemperature="16" />
            </object>
            <fog weight="2" minDensity="0.2" maxDensity="0.5" />
        </season>
        <season name="summer">
            <object typeName="SUN" class="WeatherObject" weight="8">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="18" maxTemperature="32" />
            </object>
            <object typeName="RAIN" class="WeatherObjectRain" weight="2">
                <variation weight="1" minHours="3" maxHours="6" minTemperature="15" maxTemperature="24" />
            </object>
        </season>
        <season name="autumn">
            <object typeName="CLOUDY" class="WeatherObject" weight="5">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="4" maxTemperature="15" />
            </object>
        </season>
        <season name="winter">
            <object typeName="SNOW" class="WeatherObjectRain" weight="5">
                <rain filename="$data/sky/snow.i3d" />
                <variation weight="1" minHours="6" maxHours="12" minTemperature="-6" maxTemperature="1" />
            </object>
            <object typeName="CLOUDY" class="WeatherObject" weight="5">
                <variation weight="1" minHours="6" maxHours="12" minTemperature="-4" maxTemperature="4" />
            </object>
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
    base = {"arstider": {"var": {"vikter": {"SUN": 3, "CLOUDY": 1, "HAIL": 0}}}}
    assert klimat.default_weights(n, base)["var"] == {"sol": 45, "moln": 15, "regn": 40, "sno": 0, "hagel": 0}
    assert klimat.default_weights(n)["var"]["sol"] == 24                    # utan baskarta: 40 % sol


def test_environment_far_vara_varden_och_resten_ar_kvar():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "environment.xml"
        f.write_text(BASE_XML, encoding="utf-8")
        values = {"var": {"tmin": -5.0, "tmax": 20.0, "sol": 30, "moln": 40, "regn": 30, "sno": 0, "hagel": 0, "dimma": 2.0},
                  "sommar": {"tmin": 8.0, "tmax": 26.0, "sol": 60, "moln": 10, "regn": 30, "sno": 0, "hagel": 0, "dimma": 0},
                  "vinter": {"tmin": -14.0, "tmax": 6.0, "sol": 20, "moln": 40, "regn": 20, "sno": 20, "hagel": 0}}
        text, notes = klimat.build_environment(f, values, 59.27)
    root = ET.fromstring(text)
    assert root.find("latitude").text == "59.27"
    seasons = {s.get("name"): s for s in root.iter("season")}
    spring = {o.get("typeName"): o for o in seasons["spring"].findall("object")}
    # temperaturerna: hela spannet 5..18 blir -5..20, och ordningen mellan variationerna finns kvar
    temps = [float(v.get(a)) for o in spring.values() for v in o.findall("variation") for a in ("minTemperature", "maxTemperature")]
    assert min(temps) == -5 and max(temps) == 20
    sun = spring["SUN"].find("variation")
    assert float(sun.get("maxTemperature")) == 20 and float(sun.get("minTemperature")) == round(-5 + 3 * 25 / 13, 1)
    # vikterna: TWISTER hade 5 av 20 (25 %) och behåller det, våra typer delar på resten
    assert spring["TWISTER"].get("weight") == "25"
    assert [spring[t].get("weight") for t in ("SUN", "CLOUDY", "RAIN")] == ["22", "30", "22"]
    # dimman: dubbelt i våren, borta på sommaren
    fog = seasons["spring"].find("fog")
    assert fog.get("weight") == "4" and fog.get("minDensity") == "0.4" and fog.get("maxDensity") == "1"
    # resten är som i baskartan
    assert sun.find("clouds").get("presetId") == "SUNNY_BLUE_SKY" and sun.find("wind").get("cirrusSpeedFactor") == "0.80"
    assert spring["RAIN"].find("rain").get("filename") == "$data/sky/rain.i3d"
    # regn på vintern finns inte i filen: kopieras från våren, med vinterns temperaturer
    winter = {o.get("typeName"): o for o in seasons["winter"].findall("object")}
    assert winter["RAIN"].get("weight") == "20" and winter["RAIN"].find("rain").get("filename") == "$data/sky/rain.i3d"
    assert all(-14 <= float(v.get(a)) <= 6 for o in winter.values() for v in o.iter("variation")
               for a in ("minTemperature", "maxTemperature"))
    # hösten fick inga värden och är orörd
    assert seasons["autumn"].find("object").get("weight") == "5"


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
        assert s["latitud"] == 40.5
        assert s["arstider"]["var"] == {"vikter": {"SUN": 4, "CLOUDY": 6, "RAIN": 5, "TWISTER": 5}, "tmin": 5, "tmax": 18,
                                        "dimma": 1}
        assert "latitud: <latitude> text = 40.5" in klimat.info(f)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
