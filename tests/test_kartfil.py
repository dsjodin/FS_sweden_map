"""Nedladdningen av kartan i byggeditorn (scripts/kartfil.py), med påhittade filer.
Kör: python tests/test_kartfil.py"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kartfil  # noqa: E402


def test_namn():
    assert kartfil.mod_name(NS(config={}, name="tysslinge")) == "FS25_Tysslinge"
    assert kartfil.mod_name(NS(config={"mod_name": "FS25_X"}, name="y")) == "FS25_X"


def test_ingen_karta():
    with tempfile.TemporaryDirectory() as d:
        info = kartfil.info(d, "FS25_X", Path(d) / "mods")
        assert info == {"finns": False, "namn": "FS25_X", "storlek": 0, "tid": None, "beroenden": []}


def test_karta_och_beroenden():
    with tempfile.TemporaryDirectory() as d:
        build, mods = Path(d) / "build", Path(d) / "mods"
        (build / "FS25_X").mkdir(parents=True)
        mods.mkdir()
        (build / "FS25_X.zip").write_bytes(b"PK" + b"0" * 98)
        (build / "FS25_X" / "modDesc.xml").write_text(
            "<modDesc><dependencies>\n<dependency>FS25_Silo</dependency>\n<dependency>FS25_Saknas</dependency>\n"
            "</dependencies></modDesc>", encoding="utf-8")
        (mods / "fs25_silo.zip").write_bytes(b"PK")             # annat skiftläge, som modeller._zip
        (mods / "FS25_Annan.zip").write_bytes(b"PK")
        info = kartfil.info(build, "FS25_X", mods)
        assert info["finns"] and info["storlek"] == 100 and info["tid"]
        assert info["beroenden"] == [{"namn": "FS25_Silo", "finns": True}, {"namn": "FS25_Saknas", "finns": False}]
        assert kartfil.dependency_zip(build, "FS25_X", "FS25_Silo", mods) == mods / "fs25_silo.zip"
        assert kartfil.dependency_zip(build, "FS25_X", "FS25_Saknas", mods) is None
        assert kartfil.dependency_zip(build, "FS25_X", "FS25_Annan", mods) is None      # inte ett beroende
        assert kartfil.dependency_zip(build, "FS25_X", "../FS25_X", mods) is None


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
