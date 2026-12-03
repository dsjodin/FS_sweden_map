"""Fastighetsgränser ur kommunernas MyCarta-kartor (scripts/fetch_fastigheter.py), utan nätet."""
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

import pytest
from shapely.geometry import box, shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import area  # noqa: E402
import fetch_fastigheter as ff  # noqa: E402

PAGE = '<html><script src="js/ipos.js"></script><script src="https://cdn.example/jq.js"></script></html>'
JS = "ipos.mycartaUrl = 'https://karta.test.se/mycartaserver/'; ipos.instanceId = 'externkarta2';"
CAPS = ("<Layer><Name>50</Name><Title>Fastigheter</Title></Layer><Layer><Name>233</Name><Title>Adresser</Title></Layer>"
        "<Layer queryable=\"1\"><Name>5000000</Name><Title>Fastigheter</Title></Layer>")


def square(e, n, d=100):
    return {"type": "Polygon", "coordinates": [[[e - d, n - d], [e + d, n - d], [e + d, n + d], [e - d, n + d], [e - d, n - d]]]}


def feature(title, kind, e, n):
    return {"type": "Feature", "properties": {"FNR_FDS": "1", "TITEL": title, "BESKRIVNING": kind}, "geometry": square(e, n)}


@pytest.fixture
def web(monkeypatch):
    """Kommunkartan på karta.test.se, och en som inte svarar."""
    e, n = area.to_sweref(15.0, 59.25)
    layers = {"50": [], "5000000": [feature("BY 1:2", "Fastighetsområde", e, n), feature("BY S:1", "Samfällighetsområde", e, n),
                                    feature("LÅNGTBORT 1:1", "Fastighetsområde", e + 20_000, n)]}
    seen = []

    def get(url, timeout=120):
        seen.append(url)
        if "nere.se" in url:
            raise urllib.error.URLError("Connection reset by peer")
        if url == "https://karta.test.se/":
            return PAGE.encode()
        if url == "https://karta.test.se/js/ipos.js":
            return JS.encode()
        if "GetCapabilities" in url:
            return CAPS.encode()
        if "request=getfeatures" in url:
            return json.dumps({"type": "FeatureCollection", "features": layers[url.rsplit("=", 1)[1]]}).encode()
        if url.startswith("https://wfs.test.se/"):
            return wfs(url)
        raise AssertionError(url)

    def wfs(url):
        """GeoServer: fastighetsytorna i bbox (öst, norr), med Lantmäteriets fält."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        assert q["version"] == ["1.0.0"] and q["srsName"] == ["EPSG:3006"] and q["typeName"] == ["ws:registerenhetsomradesyta"]
        e0, n0, e1, n1 = (float(v) for v in q["bbox"][0].split(",")[:4])
        out = []
        for i, (title, kind, de, dn) in enumerate([("Lanna 1:2", "fastighetsområde", 0, 0), ("Lanna 1:2", "fastighetsområde", 900, 0),
                                                   ("Lanna s:1", "samfällighetsområde", 0, 400), ("Bort 1:1", "fastighetsområde", 30_000, 0)]):
            g = square(e + de, n + dn)
            if shape(g).intersects(box(e0, n0, e1, n1)):
                out.append({"type": "Feature", "id": f"registerenhetsomradesyta.{i}", "geometry": g,
                            "properties": {"kommunnamn": "Lekeberg", "fastighet": title, "objekttyp": kind}})
        return json.dumps({"type": "FeatureCollection", "features": out}).encode()
    monkeypatch.setattr(ff, "get", get)
    monkeypatch.setattr(ff, "KOMMUNKARTOR", {
        "test": {"namn": "Test", "mycarta": "https://karta.test.se/"},
        "wfs": {"namn": "Wfs", "wfs": "https://wfs.test.se/geoserver/ws/wfs", "lager": "ws:registerenhetsomradesyta"},
        "nere": {"namn": "Nere", "mycarta": "https://karta.nere.se/"}})
    return seen


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "maps" / "byn").mkdir(parents=True)
    (tmp_path / "maps" / "byn" / "area.json").write_text(json.dumps({"name": "byn", "center": {"lat": 59.25, "lon": 15.0}, "size_m": 2048}))
    monkeypatch.setattr(area, "MAPS", tmp_path / "maps")
    real = area.open_map
    monkeypatch.setattr(ff, "open_map", lambda name: area.MapProject(name, real(name).config, tmp_path))
    return tmp_path


def test_hittar_mycarta_och_lagret(web):
    assert ff.discover("https://karta.test.se/") == ("https://karta.test.se/mycartaserver/", "externkarta2")
    assert not any("cdn.example" in u for u in web)                     # bara skript från samma server
    feats = ff.fetch_source("https://karta.test.se/", log=lambda t: None)
    assert [f["properties"]["TITEL"] for f in feats] == ["BY 1:2", "BY S:1", "LÅNGTBORT 1:1"]   # lager 50 var tomt


def test_skriver_fastigheterna_inom_kartan(web, project, capsys):
    assert ff.main(["--map", "byn"]) == 0
    data = json.loads((project / "data" / "byn" / "fastigheter.geojson").read_text(encoding="utf-8"))
    assert sorted(f["properties"]["TITEL"] for f in data["features"]) == \
        ["BY 1:2", "BY S:1", "LEKEBERG LANNA 1:2", "LEKEBERG LANNA 1:2", "LEKEBERG LANNA S:1"]   # inte de långt bort
    assert data["features"][2]["properties"]["BESKRIVNING"] == "Fastighetsområde"
    out = capsys.readouterr().out
    assert "Nere" in out and "svarar inte" in out and "2 fastigheter (5 ytor). Nere saknas." in out
    assert "Objekttyp: fastighetsområde (2), samfällighetsområde (1)" in out


def test_wfs_i_rutor_utan_dubbletter(web, monkeypatch):
    e, n = area.to_sweref(15.0, 59.25)
    bbox = (e - 1500, n - 1500, e + 1500, n + 1500)
    assert len(list(ff.tiles(bbox))) == 9
    feats = ff.fetch_wfs("https://wfs.test.se/geoserver/ws/wfs", "ws:registerenhetsomradesyta", bbox, log=lambda t: None)
    assert len(feats) == 3                                              # ytan på rutgränsen kommer med en gång
    monkeypatch.setattr(ff, "SPLIT_AT", 2)                              # serverns gräns nådd: rutan delas
    calls = len(web)
    ff.wfs_features("https://wfs.test.se/geoserver/ws/wfs", "ws:registerenhetsomradesyta", bbox)
    assert len(web) - calls > 1
    assert ff.as_parcel({"properties": {"KOMMUNNAMN": "Lekeberg", "TRAKT": "Lanna", "BLOCK": "1", "ENHET": "3",
                                        "OBJEKTTYP": "Fastighetsområde"}})["properties"] == \
        {"TITEL": "LEKEBERG LANNA 1:3", "BESKRIVNING": "Fastighetsområde"}
    assert ff.as_parcel({"properties": {"fastighet": "Lanna 1:4", "objekttyp": "outrett fastighetsområde"}})["properties"] == \
        {"TITEL": "LANNA 1:4", "BESKRIVNING": "Fastighetsområde, outrett"}         # kommer med i bygget


def test_ingen_fil_utan_fastigheter(web, project, capsys):
    assert ff.main(["--map", "byn", "--kalla", "nere"]) == 1
    assert not (project / "data" / "byn" / "fastigheter.geojson").exists()
    assert "Hittade inga fastigheter inom kartan (Nere svarade inte som väntat)" in capsys.readouterr().out


def test_sida_utan_mycarta(monkeypatch):
    monkeypatch.setattr(ff, "get", lambda url, timeout=120: b"<html>Origo</html>")
    with pytest.raises(ff.SourceError, match="MyCarta"):
        ff.discover("https://karta.annan.se/")


def test_mellancertifikatets_adress():
    url = b"http://crt.example.se/Mellan-CA.crt"
    der = b"\x30\x82\x01\x00" + ff.CA_ISSUERS + b"\x86" + bytes([len(url)]) + url + b"\x30\x00"
    assert ff.issuer_url(der) == url.decode()
    long_url = b"http://crt.example.se/" + b"a" * 200 + b".crt"
    der = ff.CA_ISSUERS + b"\x86\x81" + bytes([len(long_url)]) + long_url
    assert ff.issuer_url(der) == long_url.decode()
    assert ff.issuer_url(b"\x30\x00inget") is None


def test_kompletterar_kedjan_nar_servern_inte_skickar_den(monkeypatch):
    import io
    import ssl
    calls = []

    def urlopen(req, timeout=None, context=None):
        calls.append(context)
        if context is None:
            raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "unable to get local issuer certificate"))
        return io.BytesIO(b"ok")
    monkeypatch.setattr(ff.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(ff, "_contexts", {})
    monkeypatch.setattr(ff, "complete_chain", lambda host: f"ctx för {host}")
    assert ff.get("https://karta.kedja.se/") == b"ok"
    assert ff.get("https://karta.kedja.se/js/a.js") == b"ok"          # samma värd: kedjan hämtas en gång
    assert calls == [None, "ctx för karta.kedja.se", "ctx för karta.kedja.se"]

    def broken(host):
        raise OSError("Connection refused")
    monkeypatch.setattr(ff, "complete_chain", broken)
    with pytest.raises(urllib.error.URLError, match="mellancertifikatet gick inte att hämta"):
        ff.get("https://karta.annan.se/")
