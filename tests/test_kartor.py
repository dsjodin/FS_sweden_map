"""Startsidan och guiden för en ny karta (kartor.py): area.json som new_map.py skriver den, området från
områdesväljaren, faserna och inaktuell data, stegen med och utan Lantmäteriets konto, borttagningen och att
kontots lösenord aldrig syns."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import area  # noqa: E402
import kartor  # noqa: E402
import new_map  # noqa: E402

ORE = (59.26756, 15.01856)                          # Tysslinge, Örebro län


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Ett tomt repo i tmp_path. Nominatim svarar Örebro län utan nätet."""
    monkeypatch.setattr(area, "ROOT", tmp_path)
    monkeypatch.setattr(area, "MAPS", tmp_path / "maps")
    (tmp_path / "maps").mkdir()
    monkeypatch.setattr(new_map, "_nominatim", lambda path, params: {"address": {"ISO3166-2-lvl4": "SE-T"}})
    return tmp_path


def touch(p, age=0):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x")
    if age:
        t = time.time() - age
        os.utime(p, (t, t))


def test_ny_karta_som_new_map(repo):
    p = kartor.create("vreta_kloster", *ORE, 4096, "Vreta kloster", "Runt klostret")
    cfg = json.loads((repo / "maps" / "vreta_kloster" / "area.json").read_text(encoding="utf-8"))
    assert cfg == new_map.make_config("vreta_kloster", *ORE, 4096, "Vreta kloster", None, "Runt klostret", "18")
    assert cfg["lan"] == "18" and p.config["size_m"] == 4096
    st = kartor.status(p)
    assert st["fas"] == "ny" and st["lan_namn"] == "Örebro län" and not st["topografi_finns"]


def test_ny_karta_vagras(repo):
    kartor.create("a", *ORE)
    for args, text in [(("a", *ORE), "finns redan"), (("Vreta", *ORE), "små bokstäver"), (("../x", *ORE), "små bokstäver"),
                       (("b", 52.5, 13.4), "Sverige"), (("c", *ORE, 3000), "Storleken")]:
        with pytest.raises(kartor.MapError, match=text):
            kartor.create(*args)
    assert sorted(p.name for p in (repo / "maps").iterdir()) == ["a"]


def test_utan_nat_blir_lanet_tomt(repo, monkeypatch):
    def offline(path, params):
        raise OSError("inget nät")
    monkeypatch.setattr(new_map, "_nominatim", offline)
    p = kartor.create("a", *ORE)
    assert "lan" not in p.config and kartor.status(p)["lan"] is None


def test_faserna(repo):
    p = kartor.create("a", *ORE)
    assert kartor.phase(p) == "ny"
    touch(p.dir / "omradesval.html")
    assert kartor.phase(p) == "omrade"
    touch(p.lm / "hojd" / "dtm_area.tif")
    assert kartor.phase(p) == "data"
    touch(p.build / "FS25_A.zip")
    assert kartor.phase(p) == "byggd"
    assert [m["namn"] for m in kartor.overview()] == ["a"]


def test_topografi_for_lanet(repo):
    p = kartor.create("a", *ORE)
    touch(repo / "data" / "topografi10" / "ln03" / "byggnadsverk_ln03.gpkg")
    assert kartor.status(p)["topografi"] == ["03"] and not kartor.status(p)["topografi_finns"]
    touch(repo / "data" / "topografi10" / "ln18" / "byggnadsverk_ln18.gpkg")
    assert kartor.status(p)["topografi_finns"]


def test_omradet_sparas_och_datan_blir_inaktuell(repo):
    p = kartor.create("a", *ORE, 2048)
    p.config["center_sweref99tm"] = {"n": 0, "e": 0}          # finns i äldre kartor, uppdateras då också
    new_map.write_config(p.config, repo / "maps", force=True)
    touch(p.lm / "hojd" / "dtm_area.tif", age=600)
    touch(p.raw / "jbv_skiften.geojson", age=600)
    os.utime(p.dir / "area.json", (time.time() - 900, time.time() - 900))
    assert kartor.status(p)["inaktuell"] == []
    bbox = dict(p.config["osm_bbox"])
    assert kartor.set_area(p, ORE[0] + 0.001, ORE[1], 2048) is False       # samma storlek: utdraget räcker
    assert p.config["osm_bbox"] == bbox and p.config["center"]["lat"] == round(ORE[0] + 0.001, 5)
    saved = json.loads((p.dir / "area.json").read_text(encoding="utf-8"))
    assert saved == p.config
    e, n = area.to_sweref(ORE[1], ORE[0] + 0.001)
    assert saved["center_sweref99tm"] == {"n": round(n), "e": round(e)}
    assert sorted(kartor.status(p)["inaktuell"]) == ["falt", "hojd"]
    assert kartor.set_area(p, *ORE, 16384) is True                          # större: OSM hämtas om
    assert p.config["osm_bbox"] == new_map.osm_bbox(*ORE, 16384)
    with pytest.raises(kartor.MapError):
        kartor.set_area(p, *ORE, 5000)


def names(todo):
    return [t for t, _ in todo]


def test_stegen_utan_lantmateriet(repo):
    p = kartor.create("a", *ORE)
    todo, skipped = kartor.steps(p, kartor.DATA_STEPS, lm_ok=False)
    assert names(todo) == [kartor.TITLES["falt"]]
    assert dict(skipped) == {kartor.TITLES["hojd"]: "Lantmäteriets konto saknas",
                             kartor.TITLES["marktacke"]: "Lantmäteriets konto saknas",
                             kartor.TITLES["trad"]: "Lantmäteriets konto saknas",
                             kartor.TITLES["karta"]: "höjdmodellen saknas",
                             kartor.TITLES["kontroll"]: "höjdmodellen saknas"}
    touch(p.lm / "hojd" / "dtm_area.tif")                  # redan hämtad: kartan kan byggas utan kontot
    todo, _ = kartor.steps(p, kartor.DATA_STEPS, lm_ok=False)
    assert names(todo) == [kartor.TITLES[k] for k in ("falt", "karta", "kontroll")]


def test_stegen_med_lantmateriet_och_ortofoto(repo):
    p = kartor.create("a", *ORE)
    todo, skipped = kartor.steps(p, kartor.DATA_STEPS, lm_ok=True, orthophoto=True, refetch=True)
    assert names(todo) == [kartor.TITLES[k] for k in kartor.DATA_STEPS] and not skipped
    argv = dict(todo)
    assert all(a[a.index("--map") + 1] == "a" for a in argv.values())
    assert "--hamta-om" in argv[kartor.TITLES["trad"]] and "--hamta-om" not in argv[kartor.TITLES["hojd"]]
    todo, _ = kartor.steps(p, kartor.DATA_STEPS, lm_ok=True)
    assert kartor.TITLES["ortofoto"] not in names(todo)
    todo, _ = kartor.steps(p, kartor.AREA_STEPS, lm_ok=False)
    assert names(todo) == [kartor.TITLES[k] for k in kartor.AREA_STEPS]


def test_ta_bort(repo):
    p = kartor.create("a", *ORE)
    keep = kartor.create("b", *ORE)
    for d in (p.raw, p.build, repo / "data" / "mods", repo / "data" / "b"):
        d.mkdir(parents=True, exist_ok=True)
    assert kartor.remove("a") == ["maps/a", "data/a", "build/a"]
    assert not (repo / "maps" / "a").exists() and not (repo / "data" / "a").exists() and not p.build.exists()
    assert (repo / "data" / "mods").is_dir() and (repo / "data" / "b").is_dir() and keep.dir.is_dir()
    for bad in ("..", "../b", "a/../b", "", "B", None):
        with pytest.raises(kartor.MapError):
            kartor.remove(bad)
    new_map.write_config({"name": "mods"}, repo / "maps")      # en karta som heter som en gemensam mapp
    with pytest.raises(kartor.MapError, match="gemensam"):
        kartor.remove("mods")
    assert (repo / "data" / "mods").is_dir()


def test_lm_kontot_syns_aldrig():
    lm = kartor.LmKonto({})
    assert lm.status() == {"finns": False, "kalla": None, "anvandare": None} and not lm.ok()
    lm.set(" anna ", "hemligt")
    assert lm.status() == {"finns": True, "kalla": "formular", "anvandare": "anna"}
    assert "hemligt" not in json.dumps(lm.status())
    env = lm.env()
    assert env["LM_USER"] == "anna" and env["LM_PASSWORD"] == "hemligt"
    lm.set("", "")
    assert not lm.ok()
    env_lm = kartor.LmKonto({"LM_USER": "server", "LM_PASSWORD": "x"})
    env_lm.set("anna", "hemligt")                            # serverns miljö gäller först
    assert env_lm.status()["kalla"] == "miljo" and env_lm.credentials() == ("server", "x")


def test_namnforslag():
    assert kartor.suggest_name("Vreta kloster") == "vreta_kloster"
    assert kartor.suggest_name("Åsbro – Östra Ål") == "asbro_ostra_al"
