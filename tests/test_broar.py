"""Broar där vägar korsar vatten (scripts/broar.py och water.build_water), med påhittad data.
Kör: python tests/test_broar.py"""
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from shapely.geometry import LineString, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import broar  # noqa: E402
import build_map as bm  # noqa: E402
import water  # noqa: E402

SIZE = 256


def world():
    return bm.World(NS(size=SIZE, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(tempfile.mkdtemp())))


def scene(w):
    road = LineString([(w.e0 - 100, w.n0), (w.e0 + 100, w.n0)])                 # öst–väst genom mitten
    stream = LineString([(w.e0 + 30, w.n0 - 100), (w.e0 + 30, w.n0 + 100)])     # bäck nord–syd vid x = 30
    lake = box(w.e0 - 60, w.n0 - 50, w.e0 - 40, w.n0 + 50)                     # å som yta, 20 m bred
    return road, stream, lake


def test_korsningar():
    w = world()
    road, stream, lake = scene(w)
    found = broar.crossings([(5.0, road)], [("vattendrag", stream)], [lake])
    assert len(found) == 2, found
    by_x = sorted(found, key=lambda c: c["e"])
    yta, back = by_x
    assert abs(yta["e"] - (w.e0 - 50)) < 0.5 and abs(yta["span"] - 20) < 0.5 and yta["water"] == "vattenyta"
    assert abs(back["e"] - (w.e0 + 30)) < 0.5 and abs(back["angle"]) < 1
    assert 5 < back["span"] < 10                                   # rännans bredd för en bäck
    again = broar.crossings([(5.0, road)], [("vattendrag", stream)], [lake])
    assert [c["id"] for c in again] == [c["id"] for c in found]    # samma id varje gång


def test_installningar():
    w = world()
    road, stream, lake = scene(w)
    found = broar.crossings([(5.0, road)], [("vattendrag", stream)], [lake])
    items = broar.resolve(found, [{"x": 31, "y": 2, "typ": "trumma"},
                                  {"x": -50, "y": 0, "variant": "tra", "langd": 30, "skift": 3}], w)
    by_x = sorted(items, key=lambda b: b["e"])
    assert by_x[1]["typ"] == "trumma"                              # närmaste korsningen får inställningen
    assert by_x[0]["variant"] == "tra" and by_x[0]["langd"] == 30 and abs(by_x[0]["e"] - (w.e0 - 47)) < 0.01
    assert by_x[0]["bredd"] == 6.0                                 # vägens bredd + 1 m
    assert [b["typ"] for b in broar.bridges(found, [{"x": 200, "y": 200, "typ": "trumma"}], w)] == ["bro", "bro"]


def test_vattnet_gar_under_bron():
    w = world()
    road, stream, _ = scene(w)
    n = SIZE // 2 + 1
    at = lambda g, x, y: float(water._sample(g, w, w.e0 + x, w.n0 + y))
    flat = np.full((n, n), 30.0, np.float32)
    culvert = flat.copy()
    meshes = water.build_water(culvert, w, [], [("vattendrag", stream)], [(5.0, road)])
    assert at(culvert, 30, 0) == 30.0                              # trumma: ingen ränna under vägen
    bro = broar.bridges(broar.crossings([(5.0, road)], [("vattendrag", stream)], []), [], w)
    open_ = flat.copy()
    broar.deck_heights(open_, w, bro)
    broar.ramps(open_, w, bro)
    meshes_bro = water.build_water(open_, w, [], [("vattendrag", stream)], [(5.0, road)],
                                   bridges=[broar.opening(b) for b in bro])
    assert at(open_, 30, 0) < 30.0                                 # bro: rännan fortsätter under vägen
    assert len(meshes_bro) < len(meshes)                           # vattnet är en remsa, inte två delar
    assert abs(bro[0]["h"] - (30 + water.WATER_ABOVE_BOTTOM + 0.8 + broar.DECK["betong"])) < 0.01
    assert at(open_, 30 - bro[0]["langd"] / 2 - 2, 0) > 30.5       # rampen upp mot däcket
    assert at(open_, 30 - bro[0]["langd"] / 2 - broar.RAMP - 4, 0) == 30.0   # och ned till terrängen


def test_modellen():
    w = world()
    road, stream, _ = scene(w)
    b = broar.bridges(broar.crossings([(5.0, road)], [("vattendrag", stream)], []), [], w)[0]
    b["h"] = 32.0
    parts = dict((m, (v, nn, uv, t)) for m, v, nn, uv, t in broar.mesh(b, lambda e, n: 30.0))
    assert set(parts) == {"betong", "stal"}
    top = max(p[2] for p in parts["betong"][0])
    assert abs(top - 32.0) < 1e-6                                  # däckets översida i däckshöjd
    assert min(p[2] for p in parts["betong"][0]) < 30.0           # landfästena ned i marken
    for verts, normals, _uv, tris in parts.values():               # trianglarna vänder utåt
        v = np.array(verts)
        for a, bb, c in tris[:12]:
            nrm = np.cross(v[bb] - v[a], v[c] - v[a])
            assert np.dot(nrm, normals[a]) > 0
    b2 = dict(b, racken="sten", variant="sten")
    assert {m for m, *_ in broar.mesh(b2)} == {"sten", "mur"}
    assert broar.mesh(dict(b, variant="modd")) == []
    root = ET.fromstring("<i3D><Files/><Materials><Material materialId='1'/></Materials><Shapes/><Scene/></i3D>")
    ids = iter(range(100, 200))
    broar.add_to_i3d(root, [b], [broar.mesh(b, lambda e, n: 30.0)], w, lambda: str(next(ids)), lambda f: "9")
    shapes = root.findall("Scene/TransformGroup/Shape")
    assert shapes and all(s.get("static") == "true" and s.get("collisionFilterGroup") for s in shapes)
    ed = broar.for_editor([b], [broar.mesh(b)], w)[0]
    assert abs(ed["x"] - 30) < 0.5 and ed["mesh"] and ed["typ"] == "bro"
    pl = broar.placements([dict(b, variant="modd", modell="$moddir$Bro/bro.xml")], w)
    assert pl[0]["position"][1] == 32.0 and pl[0]["filename"] == "$moddir$Bro/bro.xml"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
