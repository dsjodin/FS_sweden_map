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
