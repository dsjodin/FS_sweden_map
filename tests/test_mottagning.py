"""Byggnaderna vid spannmålsmottagningen (scripts/fs25_objects.mill_buildings), med påhittad data.
Kör: python tests/test_mottagning.py"""
import json
import math
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_map as bm  # noqa: E402
import fs25_objects as obj  # noqa: E402


class World:                    # SWEREF = spelets x, och spelets z = -norr (som build_map.World med mitten i 0, 0)
    e0 = n0 = 0.0

    def xz(self, e, n):
        return e, -n


def mill(rot):
    m = obj.Site("spannmålsmottagning", 100.0, 200.0, 60, 40, rot)
    m.height = 35.5
    return m


def test_utan_vridning():
    out = obj.mill_buildings(mill(0), [{"file": "$data/silo.xml", "mod": None, "dx": 10, "dy": 5, "rot": 90}], World())
    assert out == [{"filename": "$data/silo.xml", "position": [110.0, 35.5, -205.0], "rotation": [0.0, 90.0, 0.0], "mod": None}]


def test_vriden_mottagning():
    out = obj.mill_buildings(mill(30), [{"file": "$moddir$Silo/silo.xml", "mod": "Silo", "dx": 10, "dy": 0, "rot": 170}], World())
    x, y, z = out[0]["position"]
    assert abs(x - (100 + 10 * math.cos(math.radians(30)))) < 1e-3 and abs(-z - (200 + 10 * math.sin(math.radians(30)))) < 1e-3
    assert y == 35.5 and out[0]["rotation"][1] == -160.0 and out[0]["mod"] == "Silo"


def test_ingen_mottagning_och_tomma():
    assert obj.mill_buildings(None, [{"file": "$data/silo.xml"}], World()) == []
    assert obj.mill_buildings(mill(0), [{"dx": 1}], World()) == []


def test_load_start():
    with tempfile.TemporaryDirectory() as d:
        proj, world = NS(dir=Path(d)), NS(e0=0, n0=0)
        assert bm.load_start(proj, world)["mottagning_byggnader"] == []
        items = [{"file": "$data/silo.xml", "dx": 1, "dy": 2, "rot": 0}]
        (Path(d) / "start.json").write_text(json.dumps({"mottagning_byggnader": items}))
        assert bm.load_start(proj, world)["mottagning_byggnader"] == items


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
