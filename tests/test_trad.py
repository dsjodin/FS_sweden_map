"""Trädens vridning i bygget (scripts/fs25_objects.add_trees, tree_rotation), med påhittad data.
Kör: python tests/test_trad.py"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fs25_objects as obj  # noqa: E402

WORLD = NS(e0=500000.0, n0=6500000.0, xz=lambda e, n: (e - 500000.0, -(n - 6500000.0)))


def test_given_vridning_och_annars_lagets():
    trees = [(500010.04, 6500020.06, "oak_stage04", "$data/maps/trees/oak/oak_stage04.i3d"),
             (500010.0, 6500020.0, "oak_stage04", "$data/maps/trees/oak/oak_stage04.i3d", 37.5)]
    root = ET.fromstring("<i3D><Files><File fileId='1' filename='x'/></Files><Scene/></i3D>")
    ids = iter(range(10, 100))
    obj.add_trees(root, trees, WORLD, lambda e, n: 30.0, lambda: str(next(ids)))
    nodes = root.findall("Scene/TransformGroup/ReferenceNode")
    assert nodes[0].get("rotation") == f"0 {obj.tree_turn(10.0, 20.1):.1f} 0"      # läget avrundat till 0,1 m
    assert nodes[1].get("rotation") == "0 37.5 0"
    assert obj.tree_rotation(trees[0], WORLD) == obj.tree_turn(10.0, 20.1)


def test_formeln_som_javascript():
    assert obj.tree_turn(0, 0) == 0.0
    import math
    signs = set()
    for x, y in ((-1500.2, 987.1), (12.3, -45.6), (3.1, 4.2), (-7.7, 0.5)):         # fmod behåller tecknet som JS %
        s, v = math.sin(x * 12.9898 + y * 78.233), obj.tree_turn(x, y)
        assert -360 < v < 360 and (v < 0) == (s < 0)
        signs.add(v < 0)
    assert signs == {True, False}


def test_prefab_ersattare_behaller_vridningen():
    t = (1.0, 2.0, "spruce_var01_stage03", "trees/spruce/spruce_var01_stage03.i3d", 12.0)
    out = obj.without_missing_prefabs([t], installed=set())
    assert out[0][4] == 12.0 and out[0][2] != "spruce_var01_stage03"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
