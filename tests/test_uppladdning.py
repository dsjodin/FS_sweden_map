"""Uppladdningen genom byggeditorn (uppladdning.py): vad en fil känns igen som, var den hamnar, att en avbruten
uppladdning inte ersätter något, skripten som körs efteråt och att bara moddfiler i data/mods kan tas bort."""
import io
import json
import sys
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import uppladdning as up  # noqa: E402


def zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


@pytest.fixture
def server(tmp_path, monkeypatch):
    """Ett påhittat repo i tmp_path: data/mods, exporterna och en karta."""
    data = tmp_path / "data"
    monkeypatch.setattr(up, "ROOT", tmp_path)
    monkeypatch.setattr(up, "MODS", data / "mods")
    monkeypatch.setattr(up, "GAME_BUILDINGS", data / "byggnader")
    monkeypatch.setattr(up, "GAME_VEHICLES", data / "fordon")
    monkeypatch.setattr(up, "TEXTURES_ZIP", data / "FS25_speltexturer.zip")
    monkeypatch.setattr(up, "STAGING", data / "uppladdning")
    (tmp_path / "maps" / "test").mkdir(parents=True)
    return SimpleNamespace(root=tmp_path, project=SimpleNamespace(name="test", root=tmp_path, dir=tmp_path / "maps" / "test"))


def send(server, name, data):
    return up.receive(io.BytesIO(data), len(data), name, server.project)


MOD = {"modDesc.xml": "<modDesc/>", "lada.xml": "<placeable/>"}


def test_namn_utan_webblasarens_dubblettillagg():
    assert up.clean_name("FS25_Lada (1).zip") == "FS25_Lada.zip"
    assert up.clean_name("C:\\Users\\x\\Downloads\\FS25_Lada (12).zip") == "FS25_Lada.zip"
    assert up.clean_name("../../etc/FS25_Lada.zip") == "FS25_Lada.zip"
    with pytest.raises(up.UploadError):
        up.clean_name("../")


def test_sorterna_kanns_igen(server):
    cases = {
        "modd": ("FS25_Lada.zip", MOD),
        "byggnader": ("FS25_byggnader_data.zip", {"data\\placeables\\silo\\silo.xml": "<x/>",
                                                  "data\\maps\\mapEU\\config\\storeItems.xml": "<x/>"}),
        "fordon": ("FS25_fordon_data.zip", {"data/vehicles/fendt/vario.xml": "<vehicle/>"}),
        "speltexturer": ("FS25_speltexturer.zip", {"grass01_diffuse.dds": "x", "data/maps/trees/oak/oak.i3d": "x",
                                                   "data/placeables/silo/silo.i3d": "x"}),
        "sparfil": ("savegame1.zip", {"savegame1/careerSavegame.xml": "x", "savegame1/placeables.xml": "<placeables/>",
                                      "savegame1/vehicles.xml": "<vehicles/>"}),
    }
    for sort, (name, files) in cases.items():
        f = server.root / name
        f.write_bytes(zip_bytes(files))
        assert up.classify(f, name) == sort, name
    assert up.classify(server.root / "x", "placeables.xml") == "sparfil"
    f = server.root / "FS25_sprucepack_prefab.zip"                # prefab-paketet saknar modDesc.xml
    f.write_bytes(zip_bytes({"sprucepack.i3d": "x"}))
    assert up.classify(f, f.name) == "modd"


def test_okant_innehall_och_fel_vagras(server):
    bad = {"readme.txt": ("readme.txt", None),
           "trasig": ("FS25_Trasig.zip", b"inte en zip"),
           "mapp i zip": ("FS25_Lada.zip", zip_bytes({"FS25_Lada/modDesc.xml": "<modDesc/>"})),
           "okänd zip": ("bilder.zip", zip_bytes({"bild.png": "x"}))}
    for what, (name, data) in bad.items():
        with pytest.raises(up.UploadError):
            send(server, name, data if data is not None else b"x")
    with pytest.raises(up.UploadError, match="bokstäver, siffror och understreck"):
        send(server, "FS25 Lada.zip", zip_bytes(MOD))
    mods = server.root / "data" / "mods"
    assert not mods.exists() or not any(mods.iterdir())


def test_modden_hamnar_i_data_mods_och_ersatter_den_forra(server):
    r = send(server, "FS25_Lada (1).zip", zip_bytes(MOD))
    assert r == {"sort": "modd", "fil": "data/mods/FS25_Lada.zip", "ersatte": False}
    r = send(server, "FS25_Lada.zip", zip_bytes({**MOD, "ny.xml": "<x/>"}))
    assert r["ersatte"]
    with zipfile.ZipFile(server.root / "data" / "mods" / "FS25_Lada.zip") as z:
        assert "ny.xml" in z.namelist()
    send(server, "fs25_lada.zip", zip_bytes(MOD))                # samma modd, annat skiftläge: bara en kvar
    assert [p.name for p in (server.root / "data" / "mods").glob("*.zip")] == ["fs25_lada.zip"]
    assert not list((server.root / "data" / "uppladdning").iterdir())


def test_exporterna_och_sparfilen_hamnar_dar_skripten_letar(server):
    send(server, "FS25_fordon_data.zip", zip_bytes({"data/vehicles/a.xml": "<vehicle/>"}))
    send(server, "FS25_byggnader_data.zip", zip_bytes({"data/placeables/a.xml": "<x/>"}))
    send(server, "FS25_speltexturer (2).zip", zip_bytes({"grass01_diffuse.dds": "x"}))
    send(server, "Placeables.xml", b"<placeables/>")
    d = server.root / "data"
    assert (d / "fordon" / "FS25_fordon_data.zip").is_file()
    assert (d / "byggnader" / "FS25_byggnader_data.zip").is_file()
    assert (d / "FS25_speltexturer.zip").is_file()
    assert (d / "test" / "savegame_uppladdad" / "placeables.xml").read_bytes() == b"<placeables/>"
    r = send(server, "savegame3.zip", zip_bytes({"savegame3/careerSavegame.xml": "x", "savegame3/vehicles.xml": "<v/>"}))
    assert r["sort"] == "sparfil" and (d / "test" / "savegame_uppladdad" / "vehicles.xml").read_bytes() == b"<v/>"


def test_avbruten_uppladdning_ersatter_inget(server):
    send(server, "FS25_Lada.zip", zip_bytes(MOD))
    whole = (server.root / "data" / "mods" / "FS25_Lada.zip").read_bytes()
    data = zip_bytes({**MOD, "ny.xml": "<x/>"})
    with pytest.raises(up.UploadError, match="avbröts"):
        up.receive(io.BytesIO(data[:100]), len(data), "FS25_Lada.zip", server.project)
    assert (server.root / "data" / "mods" / "FS25_Lada.zip").read_bytes() == whole
    assert not list((server.root / "data" / "uppladdning").iterdir())


def test_skripten_efterat(server):
    names = lambda sorts, sg=None: [t for t, _ in up.steps(sorts, server.project, sg)]
    assert names(["modd", "modd", "byggnader"]) == ["Moddkatalogen (byggnader)", "Maskinkatalogen"]
    assert names(["fordon"]) == ["Maskinkatalogen"]
    assert names(["speltexturer"]) == ["Spelets texturer och modeller"]
    assert names(["sparfil"]) == ["Byggnader ur sparfilen"]
    steps = up.steps(["sparfil"], server.project, {"byggnader": True, "fordon": True, "ersatt": True})
    assert [t for t, _ in steps] == ["Byggnader ur sparfilen", "Maskiner ur sparfilen"]
    assert "--ersatt" in steps[0][1] and "--fordon" in steps[1][1] and "--map" in steps[0][1]
    assert names([]) == []


def test_kon_kor_ett_skript_i_taget_och_laser_om_efterat():
    ran, after, gate = [], [], threading.Event()

    def runner(argv, write):
        gate.wait(5)
        ran.append(argv[0])
        write(f"körde {argv[0]}\n")
        return 1 if argv[0] == "fel" else 0
    jobs = up.Jobs(after=lambda sorts: after.append(sorted(sorts)), runner=runner)
    jobs.add([("A", ["a"]), ("B", ["b"])], ["modd"])
    jobs.add([("B", ["b"]), ("C", ["c"])], ["fordon"])          # B ligger redan i kön
    gate.set()
    for _ in range(100):
        if not jobs.running:
            break
        time.sleep(0.02)
    st = jobs.status()
    assert ran == ["a", "b", "c"] and after == [["fordon", "modd"]]
    assert not st["arbetar"] and st["omgang"] == 1 and not st["fel"] and st["logg"].rstrip().endswith("Klart.")
    jobs.add([("Fel", ["fel"])])
    for _ in range(100):
        if not jobs.running:
            break
        time.sleep(0.02)
    st = jobs.status()
    assert st["fel"] and st["omgang"] == 2 and "körde a" not in st["logg"]      # ny logg för den nya omgången


def test_bara_moddfiler_i_data_mods_kan_tas_bort(server):
    send(server, "FS25_Lada.zip", zip_bytes(MOD))
    (server.root / "data" / "annat.zip").write_bytes(b"x")
    for fil in ("../annat.zip", "/etc/passwd", "FS25_Finns_inte.zip", ""):
        with pytest.raises(up.UploadError):
            up.remove_mod(fil)
    assert (server.root / "data" / "annat.zip").exists()
    assert up.remove_mod("FS25_Lada.zip") == "FS25_Lada"
    assert not (server.root / "data" / "mods" / "FS25_Lada.zip").exists()


def test_listan_visar_vilka_moddar_kartan_anvander(server):
    send(server, "FS25_Lada.zip", zip_bytes(MOD))
    send(server, "FS25_Hus.zip", zip_bytes(MOD))
    send(server, "FS25_Traktor.zip", zip_bytes(MOD))
    (server.project.dir / "byggnader.json").write_text(json.dumps([{"mod": "FS25_Lada"}, {"mod": None}]))
    (server.project.dir / "fordon.xml").write_text('<vehicles><vehicle filename="$moddir$FS25_Traktor/t.xml"/></vehicles>')
    inv = up.inventory(server.project, dependencies=["FS25_Hus"])
    assert {m["namn"]: m["anvands"] for m in inv["moddar"]} == {"FS25_Hus": True, "FS25_Lada": True, "FS25_Traktor": True}
    (server.project.dir / "byggnader.json").write_text("[]")
    inv = up.inventory(server.project)
    assert {m["namn"]: m["anvands"] for m in inv["moddar"]}["FS25_Lada"] is False
    assert inv["spel"] == {"byggnader": [], "fordon": [], "speltexturer": []} and inv["sparfil"] == []


def test_topografi10_packas_upp_per_lan(server, monkeypatch):
    topo = server.root / "data" / "topografi10"
    monkeypatch.setattr(up, "TOPO", topo)
    data = zip_bytes({"Topografi10/GPKG/byggnadsverk_ln18.gpkg": b"gpkg", "Topografi10/GPKG/Mark_LN18.gpkg": b"mark",
                      "Topografi10/las_mig.txt": b"x"})
    res = send(server, "topografi10_ln18 (1).zip", data)
    assert res["sort"] == "topografi10" and not res["ersatte"]
    assert (topo / "ln18" / "byggnadsverk_ln18.gpkg").read_bytes() == b"gpkg"
    assert (topo / "ln18" / "mark_ln18.gpkg").read_bytes() == b"mark"
    assert sorted(p.name for p in topo.rglob("*") if p.is_file()) == ["byggnadsverk_ln18.gpkg", "mark_ln18.gpkg"]
    res = send(server, "vagar_ln3.gpkg", b"vag")                 # en enskild fil, länet med två siffror
    assert res["sort"] == "topografi10" and (topo / "ln03" / "vagar_ln3.gpkg").read_bytes() == b"vag"
    assert send(server, "byggnadsverk_ln18.gpkg", b"ny")["ersatte"]
    assert up.steps(["topografi10"], server.project) == []


def test_topografi10_med_en_zip_per_tema_och_lan(server, monkeypatch):
    topo = server.root / "data" / "topografi10"
    monkeypatch.setattr(up, "TOPO", topo)
    data = zip_bytes({"mark_ln05.zip": zip_bytes({"mark_ln05.gpkg": b"m05"}),
                      "mark_ln18.zip": zip_bytes({"mark/mark_ln18.gpkg": b"m18"}),
                      "hydro_ln18.zip": zip_bytes({"hydro_ln18.gpkg": b"h18", "las_mig.txt": b"x"}),
                      "text_ln18.zip": zip_bytes({"text_ln18.gpkg": b"t18"}),          # används inte: packas inte upp
                      "uttag_ln18.json": b"{}"})
    res = send(server, "topografi10.zip", data)
    assert res["sort"] == "topografi10" and not res["ersatte"]
    assert sorted(p.relative_to(topo).as_posix() for p in topo.rglob("*") if p.is_file()) == \
        ["ln05/mark_ln05.gpkg", "ln18/hydro_ln18.gpkg", "ln18/mark_ln18.gpkg"]
    assert (topo / "ln18" / "mark_ln18.gpkg").read_bytes() == b"m18"
    assert not [p for p in up.STAGING.iterdir() if p.is_file()]          # inga uppackade inre zip-filer kvar
    assert send(server, "mark_ln18.zip", zip_bytes({"mark_ln18.gpkg": b"ny"}))["ersatte"]   # en inre zip för sig


def test_fastighetsgranser_till_kartan(server):
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"TITEL": "Tysslinge 1:2"},
         "geometry": {"type": "Polygon", "coordinates": [[[15, 59], [15.01, 59], [15.01, 59.01], [15, 59]]]}}]}
    res = send(server, "fastigheter.geojson", json.dumps(fc).encode())
    dst = server.root / "data" / "test" / "fastigheter.geojson"
    assert res["sort"] == "fastigheter" and json.loads(dst.read_text()) == fc
    points = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [15, 59]}}]}
    for body in (json.dumps(points).encode(), b"inte json", b"[]"):
        with pytest.raises(up.UploadError):
            send(server, "fel.geojson", body)
    assert json.loads(dst.read_text()) == fc                      # den förra filen finns kvar
    with pytest.raises(up.UploadError, match="kartans"):       # utan karta (startsidan, exportskripten)
        up.receive(io.BytesIO(json.dumps(fc).encode()), len(json.dumps(fc)), "f.geojson", None)
    with pytest.raises(up.UploadError, match="kartans"):
        up.receive(io.BytesIO(b"<x/>"), 4, "placeables.xml", None)


def test_utan_karta(server):
    send(server, "FS25_Lada.zip", zip_bytes(MOD))
    info = up.inventory(None)
    assert [m["namn"] for m in info["moddar"]] == ["FS25_Lada"] and info["sparfil"] == []
    assert up.steps(["sparfil", "modd"], None) == up.steps(["modd"], None)      # sparfilen kräver en karta


def test_kon_stoppar_vid_fel_och_visar_stegen():
    ran = []

    def runner(argv, write):
        ran.append(argv[0])
        write(f"kör {argv[0]}\n")
        if argv[0] == "b":
            write("Hittade ingen ledig plats.\n\n")      # sista icke-tomma raden blir orsaken
            return 1
        return 0
    done = threading.Event()
    jobs = up.Jobs(lambda sorts: done.set(), runner, stop_on_error=True)
    jobs.add([("A", ["a"]), ("B", ["b"]), ("C", ["c"])], skipped=[("X", "konto saknas")])
    assert done.wait(5)
    for _ in range(50):
        if not jobs.running:
            break
        time.sleep(0.02)
    st = jobs.status()
    assert ran == ["a", "b"] and st["fel"] and not st["arbetar"]
    assert [(s["titel"], s["status"]) for s in st["steg"]] == [("X", "hoppad"), ("A", "klar"), ("B", "fel"), ("C", "avbruten")]
    assert st["steg"][0]["orsak"] == "konto saknas"
    assert st["steg"][2]["orsak"] == "Hittade ingen ledig plats." and "orsak" not in st["steg"][1]


def test_kon_far_miljon(monkeypatch):
    seen = {}

    class Proc:
        stdout = iter(["ok\n"])

        def wait(self):
            return 0

    def popen(argv, **kw):
        seen.update(kw)
        return Proc()
    monkeypatch.setattr(up.subprocess, "Popen", popen)
    jobs = up.Jobs(env=lambda: {"LM_USER": "anna"})
    assert jobs._run(["x"], lambda t: None) == 0 and seen["env"] == {"LM_USER": "anna"}
    up.Jobs()._run(["x"], lambda t: None)
    assert seen["env"] is None


def test_kon_visar_stegen_i_ordning():
    jobs = up.Jobs(runner=lambda argv, write: 0)
    jobs.add([("A", ["a"]), ("C", ["c"])], skipped=[("B", "saknas")], order=["A", "B", "C"])
    assert [s["titel"] for s in jobs.status()["steg"]] == ["A", "B", "C"]


def test_topografi10_packas_upp_fran_sin_mapp(tmp_path):
    topo = tmp_path / "topografi10"
    log = []
    assert up.unpack_topo_folder(topo, log.append) == 1 and "ingen zip-fil" in log[-1]
    topo.mkdir()
    big = topo / "Topografi10_uttag.zip"
    big.write_bytes(zip_bytes({"mark_ln19.zip": zip_bytes({"mark_ln19.gpkg": b"m19"}),
                               "naturvard_ln19.zip": zip_bytes({"naturvard_ln19.gpkg": b"n"}), "uttag_ln19.json": b"{}"}))
    assert up.topo_zips(topo) == [{"fil": big.name, "storlek": big.stat().st_size, "uppackad": False}]
    assert up.unpack_topo_folder(topo, log.append) == 0
    assert (topo / "ln19" / "mark_ln19.gpkg").read_bytes() == b"m19" and not (topo / "ln19" / "naturvard_ln19.gpkg").exists()
    assert big.exists() and up.topo_zips(topo)[0]["uppackad"] and "län 19" in log[-1]
    import kartor
    assert kartor.topo_counties(topo) == ["19"]
    (topo / "trasig.zip").write_bytes(b"inte en zip")
    assert up.unpack_topo_folder(topo, log.append) == 1 and "ingen hel zip-fil" in log[-1]
    assert [z["uppackad"] for z in up.topo_zips(topo)] == [True, False]


def test_topografi10_hittas_var_den_ligger(tmp_path):
    import kartor
    import landcover
    for rel in ("ln18/mark_ln18.gpkg", "ln18/Hydro_LN18.gpkg", "ln05/mark/mark_ln05.gpkg", "gamla/mark_ln18.gpkg",
                "ln18/marktacke_ln18.gpkg"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert [f.relative_to(tmp_path).as_posix() for f in landcover.topo_files("mark", tmp_path)] == \
        ["ln05/mark/mark_ln05.gpkg", "ln18/mark_ln18.gpkg"]          # samma fil två gånger läses en gång
    assert [f.name for f in landcover.topo_files("hydro", tmp_path)] == ["Hydro_LN18.gpkg"]
    assert kartor.topo_counties(tmp_path) == ["05", "18"]


def test_egen_modell_markeras_och_visas(server):
    send(server, "FS25_Lada.zip", zip_bytes(MOD))
    send(server, "FS25_Hus.zip", zip_bytes(MOD))
    assert up.set_own("fs25_lada", True) == "FS25_Lada"          # skiftlägesokänsligt, sparas med filens namn
    inv = up.inventory(server.project)
    assert {m["namn"]: m["egen"] for m in inv["moddar"]} == {"FS25_Hus": False, "FS25_Lada": True}
    up.set_own("FS25_Lada", False)
    assert not any(m["egen"] for m in up.inventory(server.project)["moddar"])
    with pytest.raises(up.UploadError):
        up.set_own("FS25_Finns_inte", True)
