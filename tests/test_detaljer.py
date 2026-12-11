"""Staket och dekorationer (scripts/detaljer.py) och delar ur en modell (modeller.split_part), med en påhittad modd.
Kör: python -m pytest tests/test_detaljer.py"""
import math
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import detaljer  # noqa: E402
import drawings  # noqa: E402
import miljobyggnader  # noqa: E402
import modeller  # noqa: E402

SEKTION = {"fil": "$moddir$FS25_Staket/staket.xml", "nod": "0>1", "matt": [3.0, 1.2, 0.1], "mitt": [1.5, 0.6, 0.0]}
STOLPE = {"fil": "$moddir$FS25_Staket/staket.xml", "nod": "0>0", "matt": [0.15, 1.4, 0.15], "mitt": [0.0, 0.7, 0.0]}
I3D = """<i3D name="staket"><Files><File fileId="1" filename="tex/tra_diffuse.dds"/></Files>
<Materials><Material name="tra" materialId="1"><Texture fileId="1"/></Material></Materials>
<Shapes externalShapesFile="staket.i3d.shapes"/>
<Scene><TransformGroup name="staket" nodeId="1">
  <Shape name="stolpe" shapeId="1" materialIds="1" translation="5 0 0" nodeId="2"/>
  <TransformGroup name="sektion" translation="7 0 0" visibility="false" nodeId="3">
    <Shape name="ribbor" shapeId="2" materialIds="1" translation="0 0.5 0" nodeId="4"/>
  </TransformGroup>
</TransformGroup></Scene>
<UserAttributes><UserAttribute nodeId="1"/><UserAttribute nodeId="4"/></UserAttributes>
<Animation/></i3D>"""


def test_dekoration_star_dar_den_sattes():
    d = {"kind": "dekoration", "modell": {"fil": "$data/placeables/flagga.xml"}, "points": [[10, -4]],
         "vridning": 30, "skala": [1, 2, 1], "lyft": 0.5}
    (it,) = detaljer.layout(d)
    assert it["ref"] == "$data/placeables/flagga.xml" and (it["x"], it["y"], it["rot"]) == (10, -4, 30)
    assert it["skala"] == [1, 2, 1] and it["mitt"] == [0, 0] and it["ends"] is None and it["lyft"] == 0.5


def test_staket_delas_i_sektioner_som_moter_varandra():
    """10 m med 3 m sektioner blir 3 sektioner på 3,33 m, sträckta så att de möts, och stolpar i skarvarna."""
    d = {"kind": "staket", "modell": SEKTION, "stolpe": STOLPE, "points": [[0, 0], [10, 0], [10, 6]]}
    its = detaljer.layout(d)
    sek = [i for i in its if i["ref"].endswith("#0>1")]
    stolpar = [i for i in its if i["ref"].endswith("#0>0")]
    assert len(sek) == 3 + 2
    assert [i["x"] for i in sek[:3]] == [1.667, 5.0, 8.333] and all(i["rot"] == 0 for i in sek[:3])
    assert math.isclose(sek[0]["skala"][0], 10 / 3 / 3.0, rel_tol=1e-3) and sek[0]["mitt"] == [1.5, 0.0]
    assert sek[3]["rot"] == 90 and sek[3]["y"] == 1.5                  # norrut: 6 m blir två sektioner på 3 m
    assert len(stolpar) == 6                                           # 0, 3,3, 6,7, 10 (hörnet en gång), 3, 6
    assert sorted((s["x"], s["y"]) for s in stolpar)[0] == (0, 0)


def test_sektion_langs_z_och_lutning():
    m = dict(SEKTION, matt=[0.1, 1.2, 2.0], mitt=[0, 0, 1.0])
    d = {"kind": "staket", "modell": m, "points": [[0, 0], [0, 4]], "luta": True, "strack": False, "skala": [1, 1, 1.5]}
    its = detaljer.layout(d)
    assert len(its) == 1 and its[0]["alfa"] == 90 and its[0]["skala"] == [1, 1, 1.5]   # 4 m / (2 m × 1,5) ≈ 1
    assert its[0]["ends"] == [[0, 0], [0, 4]] and its[0]["mitt"] == [0, 1.0]


def test_ritningarna_lases_in():
    class W:
        e0, n0 = 500000.0, 6500000.0
    out = drawings.parse([{"kind": "staket", "modell": SEKTION, "points": [[0, 0], [5, 0]]},
                          {"kind": "dekoration", "modell": {"fil": "x.xml"}, "points": [[1, 1]]},
                          {"kind": "staket", "points": [[0, 0], [5, 0]]}], W)          # utan modell: hoppas över
    assert [d["kind"] for d in out] == ["staket", "dekoration"]


def _modd(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    mods.mkdir()
    monkeypatch.setattr(modeller, "MODS", mods)
    with zipfile.ZipFile(mods / "FS25_Staket.zip", "w") as z:
        z.writestr("modDesc.xml", "<modDesc/>")
        z.writestr("staket.xml", "<placeable><base><filename>m/staket.i3d</filename></base></placeable>")
        z.writestr("m/staket.i3d", I3D)
        z.writestr("m/staket.i3d.shapes", b"former")
        z.writestr("m/tex/tra_diffuse.dds", b"dds")


def test_del_blir_egen_i3d_och_hamnar_i_kartan(tmp_path, monkeypatch):
    _modd(tmp_path, monkeypatch)
    maps = tmp_path / "maps"
    d = {"kind": "staket", "modell": SEKTION, "stolpe": STOLPE, "points": [[0, 0], [3, 0]], "luta": True}
    insts = detaljer.instances([d])
    refs = miljobyggnader.install(maps, detaljer.items(insts))
    assert refs == {"$moddir$FS25_Staket/staket.xml": "miljo/FS25_Staket/m/staket.i3d"}
    paths = detaljer.install(maps, insts, refs)
    sek = paths["$moddir$FS25_Staket/staket.xml#0>1"]
    assert sek.startswith("miljo/FS25_Staket/m/staket_d") and sek != paths["$moddir$FS25_Staket/staket.xml#0>0"]
    root = ET.parse(maps / sek).getroot()
    (top,) = root.find("Scene")
    assert top.get("name") == "sektion" and top.get("translation") is None and top.get("visibility") is None
    assert [a.get("nodeId") for a in root.find("UserAttributes")] == ["4"] and root.find("Animation") is None
    assert root.find("Shapes").get("externalShapesFile") == "staket.i3d.shapes"      # samma mapp som kopian

    class W:
        e0, n0, half = 0.0, 0.0, 1000.0

        @staticmethod
        def xz(e, n):
            return e, -n
    scene = ET.fromstring("<i3D><Files><File fileId='1' filename='a.dds'/></Files><Scene/></i3D>")
    ids, files = iter(range(100, 200)), {}

    def add_file(f):
        return files.setdefault(f, str(len(files) + 2))
    n = detaljer.add_to_i3d(scene, insts, paths, W, lambda e, n_: 10.0 + e * 0.5, lambda: str(next(ids)), add_file)
    assert n == 3
    first = scene.find("Scene/TransformGroup/TransformGroup")
    assert first.get("translation") == "1.500 10.750 0.000" and first.get("rotation") == "0 0 0"
    tilt = first.find("TransformGroup")                                  # 1,5 m upp på 3 m
    assert tilt.get("name") == "lutning" and math.isclose(float(tilt.get("rotation").split()[2]), math.degrees(math.atan(0.5)), abs_tol=1e-3)
    ref = tilt.find("ReferenceNode")                                     # skala 1 och ingen alfa: ingen nod för dem
    assert ref.get("translation") == "-1.5 0 0" and files[sek] == ref.get("referenceId")
    assert len(files) == 2


def test_spelets_del_pekar_pa_spelets_filer(tmp_path, monkeypatch):
    monkeypatch.setattr(modeller, "GAME", tmp_path / "spel")
    (tmp_path / "spel/data/placeables/staket").mkdir(parents=True)
    (tmp_path / "spel/data/placeables/staket/staket.i3d").write_text(I3D)
    ref = "$data/placeables/staket/staket.i3d#0>0"
    insts = [detaljer._instance(ref, 0, 0, 0, (1, 1, 1))]
    paths = detaljer.install(tmp_path / "maps", insts, {"$data/placeables/staket/staket.i3d": "$data/placeables/staket/staket.i3d"})
    root = ET.parse(tmp_path / "maps" / paths[ref]).getroot()
    assert root.find("Files/File").get("filename") == "$data/placeables/staket/tex/tra_diffuse.dds"
    assert root.find("Shapes").get("externalShapesFile") == "$data/placeables/staket/staket.i3d.shapes"
    assert root.find("Scene/Shape").get("name") == "stolpe"


def test_modellens_delar_och_matt(tmp_path, monkeypatch):
    """Byggeditorn listar noderna och får delens mått (bbox) i delens egen ram, utan nodens förflyttning."""
    _modd(tmp_path, monkeypatch)
    monkeypatch.setattr(modeller, "OUT", tmp_path / "ut")
    box = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (0, 1) for z in (-0.05, 0.05)], np.float32)
    shape = {"name": "s", "pos": box, "nrm": None, "uv": None, "idx": np.arange(6, dtype=np.uint32), "parts": []}
    monkeypatch.setattr(modeller, "decode_shapes", lambda data: (10, {1: shape, 2: shape}, []))
    parts = modeller.list_parts("$moddir$FS25_Staket/staket.xml")
    assert [(p["nod"], p["namn"], p["former"]) for p in parts] == [("0", "staket", 2), ("0>0", "stolpe", 1),
                                                                   ("0>1", "sektion", 1), ("0>1>0", "ribbor", 1)]
    rep = modeller.ensure("$moddir$FS25_Staket/staket.xml#0>1")
    assert rep["ok"], rep
    assert rep["bbox"] == [[-0.5, 0.5, -0.05], [0.5, 1.5, 0.05]]         # ribborna 0,5 m upp, sektionen i origo
    hel = modeller.ensure("$moddir$FS25_Staket/staket.xml")
    assert hel["bbox"][0][0] == 4.5 and hel["fil"] != rep["fil"]
